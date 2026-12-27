"""Remote-GPU (seit 1.12.0; Nutzer 25.12.2026: „unter modellen und im ram menü soll ich einen remote gpu anmelden können“).

Auf einem gemieteten Linux-Rechner mit NVIDIA-Karte rechnet nur ComfyUI. Projekte, Verlauf, Aufträge und alles nach dem
Rechnen (Ton, Schnitt, Export) bleiben auf diesem PC; auf den Server gehen je Auftrag nur Prompt, Eingaben und Modelle.

Verbindung per SSH (asyncssh), sonst kein offener Anschluss: ComfyUI lauscht dort nur auf 127.0.0.1, NVAI-open erreicht es
durch den Tunnel. Beim Anmelden tippt der Nutzer das Passwort des Anbieters ein. NVAI-open trägt damit den eigenen
öffentlichen Schlüssel ein und merkt sich das Passwort nicht. Der private Schlüssel liegt verschlüsselt im Datenordner
(Windows: DPAPI, nur für dieses Windows-Konto lesbar), der Schlüssel des Servers wird beim ersten Mal gemerkt und danach
verlangt. Auf dem Server liegt alles unter ~/nvai-remote.
"""
from __future__ import annotations

import asyncio
import base64
import contextlib
import ipaddress
import json
import logging
import os
import re
import secrets
import socket
import sys
import time
import uuid
from contextvars import ContextVar
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator

from . import config, memo
from .i18n import t

log = logging.getLogger("nvai.remote")
# asyncssh schreibt sonst je Befehl acht Zeilen ins Protokoll, samt Adresse und Benutzer des Servers
logging.getLogger("asyncssh").setLevel(logging.WARNING)

FILE = config.DATA_DIR / "remote.json"
KEY_FILE = config.DATA_DIR / "remote" / "nvai_key.json"
KEY_COMMENT = "nvai-open"
FOLDER = "nvai-remote"  # im Heimatordner des Servers
# PyTorch mit CUDA 13.0 (dieselbe Fassung wie auf diesem PC) braucht unter Linux mindestens diesen Treiber
MIN_DRIVER = 580
MIN_VRAM_GB = 10
MIN_DISK_GB = 60

# Bekannte Anbieter: Kennung → (Name, Teil der Adresse, Seite zum Anhalten). Beschreibung und Hinweise stehen in der
# Oberfläche (RemoteGpu.tsx) und in docs/REMOTE_GPU.md.
PROVIDERS: dict[str, tuple[str, str, str]] = {
    "trooper": ("Trooper.AI", ".trooper.ai", "https://www.trooper.ai/manage"),
    "verda": ("Verda", ".verda.com", "https://console.verda.com/"),
    "hetzner": ("Hetzner", ".your-server.de", "https://robot.hetzner.com/"),
    "runpod": ("RunPod", ".runpod.io", "https://console.runpod.io/pods"),
    "vast": ("Vast.ai", ".vast.ai", "https://cloud.vast.ai/instances/"),
}


class RemoteError(RuntimeError):
    """Meldung für den Nutzer; code für die Oberfläche: input, unreachable, auth, host_key, no_gpu, no_linux, driver."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


# ------------------------------------------------------------ Schlüssel

def _dpapi(data: bytes, protect: bool) -> bytes:
    """Windows-Datenschutz (DPAPI): verschlüsselt für das angemeldete Windows-Konto."""
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    buf = ctypes.create_string_buffer(data, len(data))
    src, dst = Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), Blob()
    crypt, kernel = ctypes.windll.crypt32, ctypes.windll.kernel32
    fn = crypt.CryptProtectData if protect else crypt.CryptUnprotectData
    fn.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                   wintypes.DWORD, ctypes.POINTER(Blob)]
    fn.restype = wintypes.BOOL
    if not fn(ctypes.byref(src), None, None, None, None, 1, ctypes.byref(dst)):  # 1: nie ein Fenster zeigen
        raise OSError(ctypes.GetLastError(), "DPAPI")
    try:
        return ctypes.string_at(dst.pbData, dst.cbData)
    finally:
        kernel.LocalFree.argtypes = [ctypes.c_void_p]
        kernel.LocalFree(ctypes.cast(dst.pbData, ctypes.c_void_p))


def seal(raw: bytes) -> dict[str, Any]:
    """Für dieses Windows-Konto verschlüsselt ablegen (Windows: DPAPI); wo es das nicht gibt, schützen die Dateirechte."""
    sealed = False
    if sys.platform == "win32":
        try:
            raw, sealed = _dpapi(raw, True), True
        except OSError as exc:
            log.warning("DPAPI steht nicht zur Verfügung: %s", exc)
    return {"dpapi": sealed, "key": base64.b64encode(raw).decode("ascii")}


def unseal(saved: dict[str, Any]) -> bytes:
    raw = base64.b64decode(saved["key"])
    return _dpapi(raw, False) if saved.get("dpapi") else raw


_key: Any = None


def own_key() -> Any:
    """Schlüsselpaar dieser Installation (Ed25519), beim ersten Aufruf erzeugt. Lässt sich die Datei nicht mehr öffnen
    (anderes Windows-Konto, kopierter Datenordner), entsteht ein neues; die Server müssen dann neu angemeldet werden."""
    global _key
    if _key is not None:
        return _key
    import asyncssh
    try:
        _key = asyncssh.import_private_key(unseal(json.loads(KEY_FILE.read_text(encoding="utf-8"))))
        return _key
    except FileNotFoundError:
        pass
    except Exception as exc:  # beschädigt oder für ein anderes Konto verschlüsselt
        log.warning("SSH-Schlüssel der Remote-GPU nicht lesbar (%s), ein neuer wird angelegt", type(exc).__name__)
    key = asyncssh.generate_private_key("ssh-ed25519", comment=KEY_COMMENT)
    KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
    KEY_FILE.write_text(json.dumps(seal(key.export_private_key("openssh"))), encoding="utf-8")
    if sys.platform != "win32":
        os.chmod(KEY_FILE, 0o600)
    _key = key
    return key


def public_key() -> str:
    """Eine Zeile für authorized_keys oder das Schlüsselfeld des Anbieters (RunPod, Vast.ai, Verda verlangen es so)."""
    return own_key().export_public_key("openssh").decode("ascii").strip()


# ------------------------------------------------------------ gemerkte Server

_state: dict[str, Any] | None = None


def _load() -> dict[str, Any]:
    global _state
    if _state is None:
        try:
            data = json.loads(FILE.read_text(encoding="utf-8"))
            _state = {"servers": [{k: v for k, v in s.items() if k != "auto_freeze_min"}  # nur 1.12.0 fror von selbst ein
                                  for s in data.get("servers", []) if isinstance(s, dict) and s.get("id")],
                      "active": data.get("active"), "me": data.get("me")}
        except (OSError, ValueError, AttributeError):
            _state = {"servers": [], "active": None}
        for s in _state["servers"]:  # bis 1.12.1 hieß ein Server ohne bekannten Anbieter wie seine Adresse
            if str(s.get("name") or "").startswith(f"{s.get('host')} · "):
                s["name"] = _default_name(s.get("provider"), str(s["name"]).split(" · ", 1)[1])
    return _state


def _save() -> None:
    config.ensure_dirs()
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(_load(), ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, FILE)


def save() -> None:
    _save()


def servers() -> list[dict[str, Any]]:
    return _load()["servers"]


def me() -> str:
    """Zufällige Kennung dieses NVAI-open. Sie steht auf dem Server neben ComfyUI, damit ein zweites NVAI-open dort weiß, wem es gehört."""
    state = _load()
    if not state.get("me"):
        state["me"] = uuid.uuid4().hex
        _save()
    return state["me"]


_others: dict[str, tuple[float, int]] = {}


def note_others(server_id: str, runs: int) -> None:
    _others[server_id] = (time.monotonic(), runs)


def others(server_id: str) -> int:
    """So viele Läufe rechnet oder reiht dort gerade ein anderes NVAI-open ein, soweit in den letzten 90 s nachgesehen."""
    at, runs = _others.get(server_id, (0.0, 0))
    if not runs or time.monotonic() - at >= 90:
        return 0
    s = next((s for s in servers() if s["id"] == server_id), None)
    return 0 if s and s.get("asleep") else runs  # auf einem angehaltenen Server rechnet niemand


def get(server_id: str) -> dict[str, Any]:
    s = next((s for s in servers() if s["id"] == server_id), None)
    if s is None:
        raise RemoteError("input", t("Diese Remote-GPU ist nicht angemeldet.", "This remote GPU is not registered."))
    return s


# ------------------------------------------------------------ Eingaben

_HOST = re.compile(r"^(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)*$")
_USER = re.compile(r"^[A-Za-z_][A-Za-z0-9_.-]{0,63}$")


def parse_target(text: str) -> dict[str, Any]:
    """Was Anbieter zum Kopieren zeigen: „ssh -p 22001 name@host -L 8080:localhost:8080“, „name@host:22001“ oder nur die
    Adresse. Gibt host, port und user zurück, soweit sie darin stehen."""
    import shlex
    text = (text or "").strip()
    if not text:
        return {}
    try:
        parts = shlex.split(text, posix=False)
    except ValueError:
        parts = text.split()
    out: dict[str, Any] = {}
    with_value = set("BbcDEeFIiJLlmOoPpQRSWw")
    i = 1 if parts[0].lower().removesuffix(".exe") == "ssh" else 0
    if not i and len(parts) > 1:
        return {"host": text}  # kein ssh-Befehl und keine einzelne Adresse: _checked lehnt es ab
    while i < len(parts):
        p = parts[i]
        if p.startswith("ssh://"):
            p = p[6:].rstrip("/")
        if p.startswith("-") and len(p) >= 2:
            flag, value = p[1], p[2:]
            if flag in with_value:
                if not value and i + 1 < len(parts):
                    i += 1
                    value = parts[i]
                if flag == "p" and value.isdigit():
                    out["port"] = int(value)
                elif flag == "l":
                    out["user"] = value
        elif "host" not in out:
            user, at, host = p.rpartition("@")
            if at:
                out["user"] = user
            m = re.fullmatch(r"\[([0-9A-Fa-f:]+)\](?::(\d+))?|([^:]+)(?::(\d+))?", host)
            if m:
                out["host"] = m.group(1) or m.group(3)
                if m.group(2) or m.group(4):
                    out.setdefault("port", int(m.group(2) or m.group(4)))
            else:
                out["host"] = host
        i += 1
    return out


def _price(value: Any, currency: Any = None) -> tuple[float | None, str | None]:
    """„0,64 €“, „$0.89“ oder eine Zahl: Betrag und Währungszeichen (ohne Zeichen das der Sprache)."""
    text = str(value if value is not None else "").strip()
    if not text:
        return None, None
    sign = next((z for z, names in (("€", ("€", "eur")), ("$", ("$", "usd")), ("£", ("£", "gbp"))) if any(n in text.lower() for n in names)), None)
    m = re.fullmatch(r"\D*?(\d+(?:[.,]\d+)?)\D*", text)
    amount = float(m.group(1).replace(",", ".")) if m and "-" not in text else -1.0
    if not 0 <= amount < 1000:
        raise RemoteError("input", t("Der Preis je Stunde ist keine Zahl.", "The price per hour is not a number."))
    return round(amount, 4), sign or (currency if currency in ("€", "$", "£") else t("€", "$"))


def money(server: dict[str, Any], hours: float = 1.0) -> str:
    """„0,64 € je Stunde“ in der Sprache des Fensters."""
    amount, sign = f"{(server.get('price_h') or 0) * hours:.2f}", server.get("currency") or "€"
    return t(f"{amount.replace('.', ',')} {sign} je Stunde", f"{sign}{amount} per hour")


def _checked(data: dict[str, Any]) -> dict[str, Any]:
    """Adresse, Port, Benutzer, Name und Preis aus dem Formular prüfen."""
    given = parse_target(str(data.get("host") or ""))
    host = str(given.get("host") or "").strip().strip(".")
    user = str(data.get("user") or given.get("user") or "").strip()
    port = data.get("port") or given.get("port") or 22
    ipv6 = ":" in host
    if ipv6:
        try:
            socket.inet_pton(socket.AF_INET6, host)
        except OSError:
            host = ""
    if not host or (not ipv6 and not _HOST.match(host)):
        raise RemoteError("input", t("Die Adresse des Servers fehlt oder stimmt nicht. Sie steht beim Anbieter unter „SSH“.",
                                     "The server's address is missing or wrong. Your provider shows it under “SSH”."))
    try:
        port = int(port)
    except (TypeError, ValueError):
        port = 0
    if not 1 <= port <= 65535:
        raise RemoteError("input", t("Der Port muss zwischen 1 und 65535 liegen.", "The port must be between 1 and 65535."))
    if not _USER.match(user):
        raise RemoteError("input", t("Der Benutzername fehlt oder stimmt nicht.", "The user name is missing or wrong."))
    price, currency = _price(data.get("price_h"), data.get("currency"))
    provider = next((k for k, (_, part, _u) in PROVIDERS.items() if ("." + host.lower()).endswith(part)), None)
    return {"host": host, "port": port, "user": user, "price_h": price, "currency": currency, "provider": provider,
            "name": re.sub(r"\s+", " ", str(data.get("name") or "")).strip()[:60]}


# ------------------------------------------------------------ Verbindung

def _explain(exc: BaseException, with_password: bool = False) -> RemoteError:
    """Fehler von SSH und Netz in Worte fassen, mit denen der Nutzer etwas anfangen kann."""
    import asyncssh
    if isinstance(exc, RemoteError):
        return exc
    if isinstance(exc, asyncssh.HostKeyNotVerifiable):
        return RemoteError("host_key", t(
            "Unter dieser Adresse antwortet ein anderer Rechner als beim Anmelden. Hast du den Server neu gemietet oder "
            "zurückgesetzt, melde ihn neu an. Sonst nicht verbinden und beim Anbieter nachfragen.",
            "A different computer answers at this address than when you registered it. If you rented the server again or "
            "reset it, register it again. Otherwise do not connect and ask the provider."))
    if isinstance(exc, asyncssh.PermissionDenied):
        if with_password:
            # „Der Server blockiert die Verbindung“, las ein Nutzer aus der kürzeren Meldung (26.12.2026): sagen, dass er antwortet
            return RemoteError("auth", t(
                "Der Server antwortet, lässt dich mit diesem Benutzer und Passwort aber nicht hinein. Bitte beides beim Anbieter noch "
                "einmal kopieren, in Chat-Nachrichten gehen leicht Zeichen verloren. Ohne Passwort geht es mit dem SSH-Schlüssel, der "
                "beim Anmelden unter den Feldern steht.",
                "The server answers, but it does not let you in with this user name and password. Please copy both from your provider "
                "again; chat messages easily lose characters. Without a password it works with the SSH key shown below the fields when "
                "you register."))
        return RemoteError("auth", t(
            "Der Server nimmt den Schlüssel von NVAI-open nicht an. Trage ihn beim Anbieter ein oder gib das Passwort ein.",
            "The server does not accept the key of NVAI-open. Add it at your provider or enter the password."))
    if isinstance(exc, socket.gaierror):
        return RemoteError("unreachable", t("Diese Adresse gibt es nicht. Bitte beim Anbieter noch einmal kopieren.",
                                            "This address does not exist. Please copy it from your provider again."))
    if isinstance(exc, (TimeoutError, asyncio.TimeoutError, ConnectionError, OSError, asyncssh.ConnectionLost)):
        return RemoteError("unreachable", t(
            "Der Server antwortet nicht. Läuft er beim Anbieter schon? Nach dem Start dauert es oft ein bis zwei Minuten. "
            "War er dort eingefroren, kann sich auch der Port geändert haben.",
            "The server does not answer. Is it running at your provider yet? After a start it often takes one or two "
            "minutes. If it was frozen there, the port may have changed as well."))
    return RemoteError("unreachable", f"{type(exc).__name__}: {str(exc)[:200]}")


async def _open(server: dict[str, Any], password: str | None = None) -> Any:
    """SSH-Verbindung öffnen, nur mit dem eigenen Schlüssel (und einmalig dem Passwort): weder ~/.ssh/config noch Schlüssel
    oder Agent des Nutzers werden angefasst. Ist der Server schon bekannt, muss sein Schlüssel stimmen."""
    import asyncssh
    trusted = None
    if server.get("host_key"):
        trusted = ([asyncssh.import_public_key(server["host_key"])], [], [])
    return await asyncssh.connect(
        server["host"], port=server["port"], username=server["user"], known_hosts=trusted,
        client_keys=[own_key()], password=password or None, agent_path=None, config=None, gss_host=None,
        connect_timeout=15, login_timeout=30, keepalive_interval=25, keepalive_count_max=4,
        client_version="NVAI-open")


class Link:
    """Eine offene Verbindung zu einem angemeldeten Server. Bricht sie ab, öffnet der nächste Aufruf eine neue."""

    def __init__(self, server_id: str) -> None:
        self.id = server_id
        self.conn: Any = None
        self.lock = asyncio.Lock()
        self.last_error: str | None = None

    def alive(self) -> bool:
        return self.conn is not None and not self.conn.is_closed()

    async def get(self) -> Any:
        async with self.lock:
            if not self.alive():
                try:
                    self.conn = await _open(get(self.id))
                    self.last_error = None
                except Exception as exc:
                    self.conn = None
                    err = _explain(exc)
                    if err.code == "unreachable" and not isinstance(exc, socket.gaierror):
                        from . import remote_provider  # erst hier: das Modul braucht dieses
                        if tip := remote_provider.tip(get(self.id)):
                            err = RemoteError(err.code, f"{err} {tip}")
                    self.last_error = str(err)
                    raise err from exc
            return self.conn

    async def script(self, text: str, timeout: float = 60) -> str:
        """Ein sh-Skript auf dem Server ausführen (über die Eingabe, damit nichts in der Prozessliste steht). Gibt aus, was
        zwischen den Marken steht; Begrüßungen aus Profilen fallen damit weg."""
        return await run_script(await self.get(), text, timeout)

    async def close(self) -> None:
        conn, self.conn = self.conn, None
        if conn is not None:
            conn.close()
            try:
                await asyncio.wait_for(conn.wait_closed(), 5)
            except (asyncio.TimeoutError, OSError):
                conn.abort()


async def run_script(conn: Any, text: str, timeout: float = 60) -> str:
    import asyncssh
    body = f"export LC_ALL=C\nPATH=\"$PATH:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin\"\necho '@@nvai'\n{text}\necho '@@end'\n"
    try:
        done = await conn.run("sh -s", input=body, check=False, timeout=timeout, encoding="utf-8", errors="replace")
    except asyncssh.ProcessError as exc:  # Zeitüberschreitung
        raise RemoteError("unreachable", t("Der Server braucht zu lange für eine Antwort.",
                                           "The server takes too long to answer.")) from exc
    except (asyncssh.Error, OSError) as exc:
        raise _explain(exc) from exc
    out = str(done.stdout or "")
    start = out.find("@@nvai\n")
    if start < 0:
        raise RemoteError("no_linux", t("Der Server führt keine Befehle aus. NVAI-open braucht vollen SSH-Zugang mit einer Shell.",
                                        "The server does not run commands. NVAI-open needs full SSH access with a shell."))
    return out[start + 7:].split("@@end", 1)[0]


# ------------------------------------------------------------ Rechnet gerade eine Remote-GPU?

_FOLLOW = "*"  # wie in der Oberfläche gewählt
_where: ContextVar[str | None] = ContextVar("nvai_where", default=_FOLLOW)
_loop: asyncio.AbstractEventLoop | None = None
# Rechnet immer auf diesem PC: eigene Programme neben ComfyUI, Schnitt und Export, das Training und der Bereich „Audio“
# (dessen Aufnahmen verlassen den PC nicht)
HERE_KINDS = {"tts", "singing", "talking_photo", "img23d", "studio_export", "vhs", "vhs_clean", "text_restore",
              "greenscreen", "video_finalize"}
_used_mb: dict[str, int] = {}


@contextlib.contextmanager
def at(server_id: str | None) -> Iterator[None]:
    """Karte, Speicher und Modelle gelten darin für diesen Rechner (None = dieser PC), egal was gerade gewählt ist."""
    token = _where.set(server_id)
    try:
        yield
    finally:
        _where.reset(token)


def here() -> contextlib.AbstractContextManager[None]:
    """Für alles, was immer auf diesem PC rechnet (Sprache, 3D, Gesang, Training, Export)."""
    return at(None)


def pinned() -> bool:
    """Ist der Rechner ausdrücklich vorgegeben (at, here), statt der Wahl in der Oberfläche zu folgen?"""
    return _where.get() != _FOLLOW


def runs_here(kind: str) -> bool:
    """Rechnet diese Auftragsart auf diesem PC, auch wenn ein Server gewählt ist?"""
    if kind == "txt2audio":  # Musik und Geräusche, solange dem Server ein Tonmodell fehlt
        from . import registry
        return registry.audio_here()
    return kind in HERE_KINDS or kind.startswith(("audio_", "lora_"))


def chosen_id() -> str | None:
    """Der in der Oberfläche gewählte Rechner (None = dieser PC), egal was at() gerade vorgibt."""
    return _load().get("active")


def active_id() -> str | None:
    where = _where.get()
    return _load().get("active") if where == _FOLLOW else where


def active() -> dict[str, Any] | None:
    """Der Server, auf dem Bilder, Videos und Ton gerade rechnen; None = dieser PC."""
    server_id = active_id()
    return next((s for s in servers() if s["id"] == server_id), None) if server_id else None


def set_active(server_id: str | None) -> None:
    if server_id:
        get(server_id)
    _load()["active"] = server_id
    _save()


def card() -> dict[str, Any] | None:
    """Grafikkarte der aktiven Remote-GPU in der Form von gpu.list_gpus."""
    server = active()
    if server is None:
        return None
    c = server["card"]
    return {"index": 0, "vendor": "nvidia", "name": c["name"], "vram_total_mb": c["vram_total_mb"], "vram_total_gb": c["vram_total_gb"],
            "compute_cap": c.get("compute_cap"), "driver": c.get("driver"), "pcie_gen": None, "pcie_width": None, "pcie_gbps": None, "remote": True}


def way(c: dict[str, Any] | None = None) -> str | None:
    """Rechenweg für die Zeitschätzung (jobs._note_engine): Läufe auf dieser Remote-Karte."""
    c = c or card()
    return f"remote:{c['name']}" if c else None


def note_usage(server_id: str, used_mb: int) -> None:
    _used_mb[server_id] = used_mb


_sample: tuple[float, str, dict[str, Any] | None] = (0.0, "", None)


async def sample() -> dict[str, Any] | None:
    """Last, Leistung und Speicher der Remote-Karte jetzt (wie vram_guard.sample), höchstens alle 4 s neu gelesen. Verbindet
    nie von selbst: Die Anzeige soll einen angehaltenen Server nicht ständig anrufen."""
    global _sample
    server = active()
    lk = _links.get(server["id"]) if server else None
    if server is None or lk is None or not lk.alive():
        return None
    if _sample[1] == server["id"] and time.monotonic() - _sample[0] < 4.0:
        return _sample[2]
    out: dict[str, Any] | None = None
    try:
        text = await lk.script("nvidia-smi --query-gpu=utilization.gpu,power.draw,power.limit,memory.used,memory.total "
                               "--format=csv,noheader,nounits | head -1", 6)
        util, power, limit, used, total = [float(x) for x in text.strip().split(",")]
        out = {"util": round(util), "power_w": round(power), "power_limit_w": round(limit), "vram_used_mb": round(used),
               "vram_total_mb": round(total), "swapping": False}
        note_usage(server["id"], round(used))
    except (RemoteError, ValueError):
        pass
    _sample = (time.monotonic(), server["id"], out)
    return out


def used_mb() -> int | None:
    """Zuletzt gelesene Belegung der Remote-Karte. Steht die Verbindung nicht, etwa bei einem angehaltenen Server, ist sie unbekannt."""
    server = active()
    lk = _links.get(server["id"]) if server else None
    return _used_mb.get(server["id"]) if server and lk and lk.alive() else None


def set_loop(loop: asyncio.AbstractEventLoop) -> None:
    global _loop
    _loop = loop


def loop() -> asyncio.AbstractEventLoop:
    """Die Ereignisschleife des Servers: Alle Verbindungen gehören ihr, Aufrufe aus Threads gehen über sie."""
    assert _loop is not None
    return _loop


memo.context = active_id


def parse_lines(out: str) -> dict[str, str]:
    """„name=Wert“ je Zeile."""
    return {k.strip(): v.strip() for k, eq, v in (line.partition("=") for line in out.splitlines()) if eq}


def scrub(text: str, server_id: str) -> str:
    """Adresse, Benutzer und Heimatordner des Servers aus Protokollen nehmen: Sie landen in Meldungen und Berichten."""
    s = get(server_id)
    for value, name in ((s.get("home"), "~"), (s["host"], "<server>"), (s["user"], "<user>")):
        if value and len(str(value)) > 3:
            text = text.replace(str(value), name)
    return re.sub(r"\b(?!127\.0\.0\.1\b)(?:\d{1,3}\.){3}\d{1,3}\b", "<ip>", text)


_links: dict[str, Link] = {}


def link(server_id: str) -> Link:
    get(server_id)
    return _links.setdefault(server_id, Link(server_id))


# ------------------------------------------------------------ Erkennen und Anmelden

_PROBE = r"""
echo "kernel=$(uname -s)"
echo "machine=$(uname -m)"
echo "os=$( (. /etc/os-release 2>/dev/null; echo "$PRETTY_NAME") )"
echo "home=$HOME"
echo "cpus=$(nproc 2>/dev/null)"
echo "ram_kb=$(awk '/^MemTotal/{print $2}' /proc/meminfo 2>/dev/null)"
echo "disk_kb=$(df -Pk "$HOME" 2>/dev/null | awk 'NR==2{print $4}')"
echo "disk_total_kb=$(df -Pk "$HOME" 2>/dev/null | awk 'NR==2{print $2}')"
echo "own=$(cat "$HOME/nvai-remote/comfy.port" 2>/dev/null)"
echo "uptime_s=$(ps -o etimes= -p 1 2>/dev/null | tr -d ' ')"
nvidia-smi --query-gpu=index,name,memory.total,memory.used,compute_cap,driver_version --format=csv,noheader,nounits 2>/dev/null | sed 's/^/gpu=/'
echo "setup=$(cat "$HOME/nvai-remote/setup.json" 2>/dev/null | tr -d '\n')"
echo "uid=$(id -u)"
awk '$4=="0A"{print "listen=" $2 "/" $8}' /proc/net/tcp /proc/net/tcp6 2>/dev/null | sort -u
"""


USUAL_PORTS = (8188, 8888, 48079, 48080)  # ComfyUI und Jupyter ab Werk und bei Trooper.AI


def _sockets(hexes: list[str], uid: int | None = None) -> dict[int, tuple[str, bool]]:
    """Lauschende Anschlüsse aus /proc/net/tcp und tcp6: je Port die Adresse, unter der der Server selbst ihn erreicht, und
    ob er auch von außen erreichbar wäre (True) oder nur vom Server selbst. Mit uid nur die eigenen Programme und die üblichen
    Anschlüsse: Die Dienste des Anbieters gehen NVAI-open nichts an, und Anbieter verbieten, ihre Technik abzuklopfen."""
    out: dict[int, tuple[str, bool]] = {}
    for item in hexes:
        item, _, owner = item.partition("/")
        addr, _, port = item.partition(":")
        try:
            raw = b"".join(bytes.fromhex(addr[i:i + 8])[::-1] for i in range(0, len(addr), 8))
            ip = ipaddress.ip_address(raw)
            number = int(port, 16)
        except ValueError:
            continue
        if uid is not None and owner.isdigit() and int(owner) != uid and number not in USUAL_PORTS:
            continue
        ip = getattr(ip, "ipv4_mapped", None) or ip
        if number not in out or not ip.is_loopback and not out[number][1]:
            out[number] = (("127.0.0.1" if ip.version == 4 else "::1") if ip.is_unspecified else str(ip), not ip.is_loopback)
    return out


async def _ask(conn: Any, host: str, port: int, path: str) -> tuple[int, str]:
    """Eine HTTP-Anfrage vom Server aus an einen seiner Dienste: Status und Anfang der Antwort, (0, "") = kein Webdienst."""
    async def talk() -> bytes:
        reader, writer = await conn.open_connection(host, port, encoding=None)
        try:
            writer.write(f"GET {path} HTTP/1.1\r\nHost: localhost:{port}\r\nAccept: application/json\r\nConnection: close\r\n\r\n".encode())
            data = b""
            while len(data) < 6000 and (part := await reader.read(4096)):
                data += part
                if not data.startswith(b"HTTP/"[:len(data)]):
                    break
            return data
        finally:
            writer.close()
    try:
        text = (await asyncio.wait_for(talk(), 4)).decode("utf-8", "replace")
    except Exception:  # noqa: BLE001 - kein Webdienst, zu langsam oder vom Server abgelehnt
        return 0, ""
    m = re.match(r"HTTP/1\.\d (\d{3})", text)
    return (int(m.group(1)), text) if m else (0, "")


async def services(conn: Any, hexes: list[str], own: int | None = None, uid: int | None = None) -> list[dict[str, Any]]:
    """ComfyUI und Jupyter auf dem Server und wer sie erreicht (Nutzer 25.12.2026: „confyui und firewal müssen abgesichert
    werden … auch in der NVAI einen hinweiss geben“, „es checkt ob mein confyui unsicher ist“). Beides bringen Anbieter oft
    fertig mit; Jupyter führt Befehle aus. state: open = lauscht für alle und antwortet ohne Anmeldung, login = lauscht für
    alle, verlangt aber eine Anmeldung, local = nur vom Server selbst erreichbar. Ob eine Firewall des Anbieters davor steht,
    sieht man vom Server aus nicht. own: Anschluss des ComfyUI von NVAI-open; es muss auf 127.0.0.1 lauschen (local)."""
    async def one(port: int, host: str, outside: bool) -> dict[str, Any] | None:
        if port == own:
            return {"port": port, "name": "ComfyUI", "state": "open" if outside else "local", "own": True}
        status, text = await _ask(conn, host, port, "/system_stats")
        if not status:
            return None
        name, free = ("ComfyUI", True) if status == 200 and "comfyui_version" in text else ("", False)
        if not name:
            status, api = await _ask(conn, host, port, "/api/status")
            if status == 200 and '"kernels"' in api:
                name, free = "Jupyter", True
            elif "tornadoserver" in (text + api).lower():
                name = "Jupyter"
            elif "comfyui" in (text + (await _ask(conn, host, port, "/login"))[1]).lower():
                name = "ComfyUI"
        return {"port": port, "name": name, "state": "local" if not outside else "open" if free else "login"} if name else None
    found = sorted(_sockets(hexes, uid).items(), key=lambda x: (not x[1][1], x[0]))[:24]
    return [x for x in await asyncio.gather(*(one(p, *at) for p, at in found if p != 22)) if x]


def _parse_probe(out: str) -> dict[str, Any]:
    info: dict[str, Any] = {"cards": [], "listen": []}
    for line in out.splitlines():
        k, eq, v = line.partition("=")
        v = v.strip()
        if not eq:
            continue
        if k == "gpu":
            p = [x.strip() for x in v.split(",")]
            if len(p) >= 6 and p[0].isdigit() and p[2].isdigit():
                total = int(p[2])
                try:
                    cap: float | None = float(p[4])
                except ValueError:
                    cap = None
                info["cards"].append({
                    "index": int(p[0]), "vendor": "nvidia", "name": p[1], "vram_total_mb": total,
                    "vram_total_gb": round(total / 1024, 1), "vram_used_mb": int(p[3]) if p[3].isdigit() else None,
                    "compute_cap": cap, "driver": p[5]})
        elif k in ("cpus", "ram_kb", "disk_kb", "disk_total_kb", "uptime_s", "own", "uid"):
            info[k] = int(v) if v.isdigit() else None
        elif k == "setup":
            try:
                info["setup"] = json.loads(v) if v else None
            except ValueError:
                info["setup"] = None
        elif k in ("kernel", "machine", "os", "home"):
            info[k] = v
        elif k == "listen":
            info["listen"].append(v)
    return info


async def probe(conn: Any) -> dict[str, Any]:
    """Betriebssystem, Prozessor, Speicher und Grafikkarten des Servers."""
    info = _parse_probe(await run_script(conn, _PROBE, 40))
    if info.get("kernel") != "Linux" or info.get("machine") not in ("x86_64", "amd64"):
        raise RemoteError("no_linux", t("NVAI-open rechnet auf Linux-Servern mit x86-Prozessor, am besten Ubuntu 22.04 oder 24.04.",
                                        "NVAI-open computes on Linux servers with an x86 processor, ideally Ubuntu 22.04 or 24.04."))
    if not info["cards"]:
        raise RemoteError("no_gpu", t("Auf dem Server antwortet keine NVIDIA-Karte (nvidia-smi). Bitte einen Server mit NVIDIA-Karte "
                                      "und installiertem Treiber mieten.",
                                      "No NVIDIA card answers on the server (nvidia-smi). Please rent a server with an NVIDIA card and "
                                      "an installed driver."))
    info["services"] = await services(conn, info["listen"], info.get("own"), info.get("uid"))
    return info


def _facts(info: dict[str, Any]) -> dict[str, Any]:
    """Was vom Server gemerkt wird. Was knapp ist, sagt _warnings erst beim Zeigen."""
    card = max(info["cards"], key=lambda c: (c["vram_total_mb"], c.get("compute_cap") or 0))
    major = int(m.group(0)) if (m := re.match(r"\d+", str(card.get("driver") or ""))) else 0
    disk = round((info.get("disk_kb") or 0) / 1024 ** 2)
    return {"card": card, "cards": len(info["cards"]), "os": info.get("os"), "home": info.get("home"), "cpus": info.get("cpus"),
            "ram_gb": round((info.get("ram_kb") or 0) / 1024 ** 2) or None, "disk_free_gb": disk,
            "uptime_s": info.get("uptime_s"), "setup": info.get("setup"), "driver_ok": major >= MIN_DRIVER,
            "disk_total_gb": round((info.get("disk_total_kb") or 0) / 1024 ** 2) or None, "services": info.get("services") or [],
            "open": [{"port": x["port"], "name": x["name"]} for x in info.get("services") or [] if x["state"] == "open"],
            "seen": time.time()}


_INSTALL_KEY = r"""
umask 077
mkdir -p "$HOME/.ssh" && touch "$HOME/.ssh/authorized_keys" || exit 0
f="$HOME/.ssh/authorized_keys"
if ! grep -qF '%(blob)s' "$f"; then
  [ -s "$f" ] && [ -n "$(tail -c1 "$f")" ] && echo >> "$f"
  printf '%%s\n' '%(line)s' >> "$f"
fi
grep -qF '%(blob)s' "$f" && echo "key=ok"
"""

_REMOVE_KEY = r"""
f="$HOME/.ssh/authorized_keys"
if [ -f "$f" ]; then
  umask 077
  grep -vF '%(blob)s' "$f" > "$f.nvai"; cat "$f.nvai" > "$f"; rm -f "$f.nvai"
fi
echo "key=removed"
"""


def _key_parts() -> dict[str, str]:
    line = public_key()
    return {"line": line, "blob": line.split()[1]}


async def _login(want: dict[str, Any], password: str) -> Any:
    """Verbinden, mit Passwort oder ohne. Beim Kopieren kommt leicht ein Leerzeichen mit: Lehnt der Server das Passwort damit ab,
    einmal ohne versuchen."""
    import asyncssh
    try:
        return await _open(want, password or None)
    except asyncssh.PermissionDenied:
        if password.strip() in ("", password):
            raise
        return await _open(want, password.strip())


async def register(data: dict[str, Any]) -> dict[str, Any]:
    """Server anmelden: mit Passwort (einmalig) oder, wenn der Anbieter den Schlüssel schon kennt, ohne. Danach muss der
    eigene Schlüssel allein reichen. Ein bekannter Server (gleicher Schlüssel) wird aktualisiert, nicht doppelt angelegt."""
    want = _checked(data)
    password = str(data.get("password") or "")
    conn = None
    try:
        try:
            conn = await _login(want, password)
        except Exception as exc:
            raise _explain(exc, bool(password)) from exc
        host_key = conn.get_server_host_key().export_public_key("openssh").decode("ascii").strip()
        info = await probe(conn)
        if password:
            out = await run_script(conn, _INSTALL_KEY % _key_parts())
            if "key=ok" not in out:
                raise RemoteError("auth", t("Der Schlüssel von NVAI-open ließ sich auf dem Server nicht eintragen (~/.ssh ist gesperrt).",
                                            "The key of NVAI-open could not be added on the server (~/.ssh is locked)."))
            conn.close()
            try:
                conn = await _open({**want, "host_key": host_key})
            except Exception as exc:
                raise RemoteError("auth", t(
                    "Der Server lässt nur die Anmeldung mit Passwort zu. NVAI-open braucht einen Zugang mit Schlüssel und "
                    "speichert keine Passwörter. Bitte beim Anbieter die Anmeldung mit SSH-Schlüssel einschalten.",
                    "The server only allows logging in with a password. NVAI-open needs access with a key and does not store "
                    "passwords. Please turn on SSH key login at your provider.")) from exc
        facts = _facts(info)
        state = _load()
        blob = host_key.split()[1]
        old = next((s for s in state["servers"] if str(s.get("host_key") or "").split()[1:2] == [blob] and s["user"] == want["user"]), None)
        label = want.pop("name") or (old or {}).get("name") or _default_name(want.get("provider"), facts["card"]["name"])
        server = {**(old or {"id": "rgpu_" + secrets.token_hex(4), "added": datetime.now().isoformat(timespec="seconds")}),
                  **{k: v for k, v in want.items() if v is not None or not old}, "name": label, "host_key": host_key, **facts}
        _woke(server)
        state["servers"] = [server if s["id"] == server["id"] else s for s in state["servers"]] if old else [*state["servers"], server]
        _save()
        lk = _links.setdefault(server["id"], Link(server["id"]))
        await lk.close()
        lk.conn, lk.last_error, conn = conn, None, None
        from . import remote_watch
        remote_watch.touch(server["id"])
        return public(server)
    finally:
        if conn is not None:
            conn.close()


def _default_name(provider: str | None, card: str) -> str:
    """Anbieter oder „Gemieteter Server“ und die Karte, nie die Adresse (Nutzer 26.12.2026: „127.0.0.1 ... das ist komisch. lieber
    server oder provider“). Der zweite gleiche bekommt eine Nummer."""
    who = PROVIDERS[provider][0] if provider in PROVIDERS else t("Gemieteter Server", "Rented server")
    name, taken = f"{who} · " + re.sub(r"^NVIDIA (?:GeForce )?", "", card), {s.get("name") for s in (_state or {}).get("servers", [])}
    return next(x for x in (name, *(f"{name} ({n})" for n in range(2, 100))) if x not in taken)


async def check(server_id: str) -> dict[str, Any]:
    """Erreichbar? Karte, freier Platz und Laufzeit neu lesen."""
    server = get(server_id)
    server.update(_facts(await probe(await link(server_id).get())))
    _woke(server)
    _save()
    return public(server)


SETTLE_S = 180.0


def _woke(server: dict[str, Any]) -> None:
    """Er antwortet, obwohl er zuletzt ruhte: beim Anbieter von Hand gestartet. War er eingefroren, zählt das für dessen Grenze."""
    asleep = server.get("asleep")
    # Eben erst von hier angehalten: Beim Herunterfahren antwortet er noch gut eine Minute
    if asleep and (asleep.get("why") == "provider" or time.time() - float(asleep.get("at") or 0) > SETTLE_S):
        from . import remote_provider
        remote_provider.woke(server)


async def update(server_id: str, data: dict[str, Any]) -> dict[str, Any]:
    """Name, Preis oder nach dem Auftauen eine neue Adresse bzw. ein neuer Port; der Schlüssel des Servers bleibt Pflicht."""
    server = get(server_id)
    want = _checked({"host": server["host"], "port": server["port"], "user": server["user"], "name": server["name"],
                     "price_h": server.get("price_h"), "currency": server.get("currency"), **{k: v for k, v in data.items() if k in ("host", "port", "user", "name", "price_h")}})
    moved = any(want[k] != server[k] for k in ("host", "port", "user"))
    server.update({**want, "name": want["name"] or server["name"], "provider": want["provider"] or server.get("provider")})
    for flag in ("auto_start", "remind"):
        if flag in data:
            server[flag] = bool(data[flag])
    _save()
    if moved and server_id in _links:
        await _links[server_id].close()
    return public(server)


async def forget(server_id: str, clean: bool = False) -> dict[str, Any]:
    """Abmelden. Modelle und Schlüssel bleiben auf dem Server: Wer ihn wieder anmeldet, macht ohne Passwort gleich weiter. clean
    (nur, wenn der Nutzer es ankreuzt) räumt vorher dort auf: ComfyUI beenden, ~/nvai-remote löschen, Schlüssel austragen.
    Benutzt ihn noch ein zweiter Rechner (ein weiterer Schlüssel „nvai-open“, etwa vom Mac), bleibt auch dann alles für ihn liegen
    und nur der eigene Schlüssel geht (shared=True). Ist der Server nicht erreichbar, wird er nur hier vergessen
    (cleaned=False). Angehalten wird er damit nicht."""
    get(server_id)
    cleaned = shared = False
    if clean:
        try:
            keys = _key_parts()
            out = await link(server_id).script(_ALONE % {**keys, "clean": _CLEAN} + _REMOVE_KEY % keys, 180)
            cleaned, shared = "key=removed" in out, "shared=1" in out
        except RemoteError as exc:
            log.info("Aufräumen auf dem Server ging nicht: %s", exc.code)
    if server_id in _links:
        await _links.pop(server_id).close()
    state = _load()
    state["servers"] = [s for s in state["servers"] if s["id"] != server_id]
    if state.get("active") == server_id:
        state["active"] = None
    _save()
    return {"ok": True, "cleaned": cleaned, "shared": shared}


# Nur der eigene Ordner, mit festem Namen; nie etwas anderes im Heimatordner
_CLEAN = r"""
d="$HOME/nvai-remote"
for f in "$d"/setup.pid "$d"/laden/*.pid; do
  p=$(cat "$f" 2>/dev/null) && grep -qa -e einrichten.sh -e "$d" "/proc/$p/cmdline" 2>/dev/null && kill -- "-$(ps -o pgid= -p "$p" | tr -d ' ')" 2>/dev/null
done
p=$(cat "$d/comfy.pid" 2>/dev/null); if [ -n "$p" ] && grep -qa "nvai-remote" "/proc/$p/cmdline" 2>/dev/null; then kill "$p" 2>/dev/null; sleep 1; fi
[ -n "$HOME" ] && [ -d "$d" ] && [ ! -L "$d" ] && rm -rf "$d"
"""

# Aufräumen nur, wenn kein anderer Rechner den Server mit NVAI-open benutzt (dieselbe Regel hat die Mac-Fassung)
OTHER_KEYS = f"""
n=$(grep -F ' {KEY_COMMENT}' "$HOME/.ssh/authorized_keys" 2>/dev/null | grep -vcF '%(blob)s')
"""
_ALONE = OTHER_KEYS + """if [ "${n:-0}" = 0 ]; then
%(clean)s
else echo "shared=1"; fi
"""


def wait(coro: Any) -> Any:
    """Aus einem Arbeitsthread auf den Server warten. Im Thread der Ereignisschleife selbst bliebe NVAI-open dabei stehen."""
    try:
        inside = asyncio.get_running_loop() is loop()
    except RuntimeError:
        inside = False
    if inside:
        coro.close()
        raise RuntimeError("remote.wait gehört in einen Arbeitsthread (asyncio.to_thread)")
    return asyncio.run_coroutine_threadsafe(coro, loop()).result()


# ------------------------------------------------------------ für die Oberfläche

def _warnings(server: dict[str, Any], ready: bool) -> list[str]:
    """Was knapp wird, in der Sprache des Fensters. Der Platz zählt nur vor dem Einrichten: Danach steht an jedem Modell der
    Liste, ob es noch auf den Server passt."""
    card, notes = server.get("card") or {}, []
    if not server.get("driver_ok", True):
        notes.append(t(f"Der Grafiktreiber {card.get('driver')} ist zu alt, nötig ist {MIN_DRIVER} oder neuer.",
                       f"The graphics driver {card.get('driver')} is too old; {MIN_DRIVER} or newer is needed."))
    if (vram := card.get("vram_total_gb")) and vram < MIN_VRAM_GB:
        notes.append(t(f"Mit {round(vram)} GB passen nur kleine Modelle.",
                       f"With {round(vram)} GB only small models fit."))
    if not ready and (disk := server.get("disk_free_gb")) is not None and disk < MIN_DISK_GB:
        notes.append(t(f"Frei sind nur {disk} GB, ein Videomodell braucht mit allem rund {MIN_DISK_GB} GB.",
                       f"Only {disk} GB are free; a video model needs about {MIN_DISK_GB} GB with everything."))
    return notes


_INTERNAL = ("host_key", "home", "seen", "uptime_s", "provider_ref", "auto", "auto_start", "asleep", "used", "remind",
             "starts", "stops", "start_block")


def public(server: dict[str, Any]) -> dict[str, Any]:
    """Ein Server für die Oberfläche, ohne seinen Schlüssel. uptime_s zählt seit der letzten Abfrage weiter."""
    lk = _links.get(server["id"])
    up = server.get("uptime_s")
    if up is not None and lk is not None and lk.alive():
        up = int(up + max(0.0, time.time() - (server.get("seen") or time.time())))
    known = PROVIDERS.get(server.get("provider") or "")
    from . import remote_auto, remote_provider, remote_setup, remote_watch
    ready = remote_setup.ready(server)
    return {"open": [], "services": [], **{k: v for k, v in server.items() if k not in _INTERNAL},
            "checked": server.get("seen"),
            "connected": bool(lk and lk.alive()), "error": lk.last_error if lk else None,
            "uptime_s": up if lk and lk.alive() else None,
            "warnings": _warnings(server, ready),
            "ready": ready, "outdated": bool(server.get("setup")) and not ready,
            "installing": remote_setup.progress(server["id"]),
            "auto": remote_auto.public(server), "power": remote_provider.public(server), "idle": remote_watch.idle(server),
            "remind": remote_watch.reminds(server), "up": remote_watch.up(server), "others": others(server["id"]),
            "provider_name": known[0] if known else None, "manage_url": known[2] if known else None}


def now() -> dict[str, Any] | None:
    """Für die Statusanzeige: die rechnende Remote-GPU und ob sie verbunden ist."""
    server = active()
    if server is None:
        return None
    lk = _links.get(server["id"])
    return {"id": server["id"], "name": server["name"], "connected": bool(lk and lk.alive()), "others": others(server["id"]),
            "asleep": bool(server.get("asleep"))}  # angehalten oder eingefroren: Der nächste Auftrag startet ihn (remote_provider.wake)


def state() -> dict[str, Any]:
    """GET /api/remote: angemeldete Server und der, auf dem gerechnet wird (null = dieser PC); here = die Karte dieses PCs."""
    from . import gpu
    with here():
        mine = gpu.detect() or {}
    return {"servers": [public(s) for s in servers()], "active": _load().get("active"),
            "here": {"name": mine.get("name"), "vram_gb": round(mine["vram_total_mb"] / 1024) if mine.get("vram_total_mb") else None}}


async def shutdown() -> None:
    """Beim Beenden von NVAI-open: Verbindungen schließen. ComfyUI auf dem Server beendet sich dann selbst."""
    for lk in list(_links.values()):
        await lk.close()
