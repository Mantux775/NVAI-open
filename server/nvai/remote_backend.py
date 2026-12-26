"""ComfyUI auf der Remote-GPU als Rechner für Bild, Video und Ton (seit 1.12.0).

Nimmt den Platz des ComfyUI auf diesem PC ein (comfy.MAIN), solange eine Remote-GPU aktiv ist: Aufträge gehen durch den
SSH-Tunnel, Eingaben vorher hinüber, Ergebnisse danach zurück, und beides wird auf dem Server gelöscht. Reißt die Verbindung
ab (etwa beim nächtlichen Wechsel der eigenen IP), rechnet der Server weiter, und NVAI-open holt das Ergebnis danach ab.
"""
from __future__ import annotations

import asyncio
import logging
import re
import shlex
import socket
import time
from pathlib import Path
from typing import Any

import asyncssh
import httpx

from . import comfy, config, remote, remote_models, remote_provider, remote_setup, remote_watch, resume, workflows
from .i18n import t

log = logging.getLogger("nvai.remote")
RECOVER_S = 20 * 60.0  # so lange auf eine abgerissene Verbindung warten
OTHERS_S = comfy.OTHERS_S  # so lange höchstens warten, bis ein anderes NVAI-open auf demselben Server fertig ist
SILENT_S = 120.0  # ComfyUI dort lebt, antwortet aber nicht: So lange kann es gerade starten oder ein großes Modell laden


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class RemoteBackend(comfy.Backend):
    remote = True

    def __init__(self, server_id: str) -> None:
        super().__init__("main", f"http://127.0.0.1:{_free_port()}", "image")
        self.server_id = server_id
        self.log_path = config.DATA_DIR / "comfyui-remote.log"
        self._forward: Any = None
        self._conn: Any = None
        self._there: int | None = None  # Anschluss des eigenen ComfyUI auf dem Server
        self._lock = asyncio.Lock()
        self._up = False
        self._checked = False  # Knoten in dieser Sitzung schon abgeglichen?
        self._sent: set[str] = set()
        self._stages: dict[str, Path] = {}  # Zwischenstände dieses Laufs: Name auf dem Server -> Datei auf diesem PC
        self._outputs: set[str] = set()  # Anfänge der Dateinamen, unter denen dieser Lauf speichert

    # -- Verbindung

    async def tunnel(self, fresh: bool = False) -> None:
        """Lokaler Anschluss auf ComfyUI des Servers; nach einem Abriss derselbe Anschluss über die neue Verbindung. fresh: dort
        nachsehen, ob es noch das eigene ist. Starb es und übernahm ein fremdes seinen Anschluss, bekäme das sonst den Auftrag."""
        async with self._lock:
            conn = await remote.link(self.server_id).get()
            if self._forward is not None and self._conn is conn and not fresh:
                return
            there = await remote_setup.running_port(self.server_id)
            if self._forward is None or self._conn is not conn or there != self._there:
                self._drop()
                if there:  # läuft dort noch nichts von NVAI-open, gibt es nichts zu verbinden
                    self._forward = await conn.forward_local_port("127.0.0.1", self.port, "127.0.0.1", there)
                self._conn, self._there = conn, there

    def _drop(self) -> None:
        if self._forward is not None:
            self._forward.close()
            self._forward = None

    async def recover(self) -> bool:
        """Nach einem Abriss wieder verbinden. False, wenn der Server zu lange nicht antwortet."""
        end = time.monotonic() + RECOVER_S
        while time.monotonic() < end:
            try:
                await self.tunnel(fresh=True)
                if self._forward is None:
                    return False  # ComfyUI selbst ist beendet
                if await self.is_running(10.0):
                    return True
            except remote.RemoteError:
                pass
            await asyncio.sleep(5)
        return False

    async def is_running(self, timeout: float = 2.0, fresh: bool = False) -> bool:
        try:
            await self.tunnel(fresh)
        except remote.RemoteError:
            self._up = False
            return False
        self._up = await self.system_stats(max(timeout, 4.0)) is not None
        return self._up

    async def system_stats(self, timeout: float = 5.0) -> dict[str, Any] | None:
        if self._forward is None or self._conn is None or self._conn.is_closed():
            return None
        stats = await super().system_stats(max(timeout, 4.0))
        argv = ((stats or {}).get("system") or {}).get("argv") or []
        if argv and not any(remote.FOLDER in str(a) for a in argv):
            return None  # ein fremdes ComfyUI bekam den Anschluss, bevor unseres dort lauschte
        dev = ((stats or {}).get("devices") or [{}])[0]
        if dev.get("vram_total"):
            remote.note_usage(self.server_id, round((dev["vram_total"] - (dev.get("vram_free") or 0)) / 1024 ** 2))
            if (n := await self._queue()) is not None:
                remote.note_others(self.server_id, max(0, n - len(self._runs)))
        return stats

    async def _queue(self) -> int | None:
        """Läufe, die dort rechnen oder warten, auch fremde. Nur die Zahl: Was ein anderer rechnet, geht dieses NVAI-open nichts an."""
        try:
            async with httpx.AsyncClient(timeout=4.0) as c:
                return int((await c.get(f"{self.url}/api/prompt")).json()["exec_info"]["queue_remaining"])
        except (httpx.HTTPError, OSError, ValueError, KeyError, TypeError):
            return None

    def process_alive(self) -> bool:
        return self._up

    # -- Starten und Beenden

    def start(self) -> Any:
        raise RuntimeError("RemoteBackend: ensure() verwenden")

    async def ensure(self, on_progress: Any = None) -> None:
        remote_watch.touch(self.server_id)
        try:
            await remote.link(self.server_id).get()
        except remote.RemoteError as exc:  # eingefroren oder angehalten? Mit dem API-Schlüssel des Anbieters startet NVAI-open ihn
            if exc.code != "unreachable" or not await remote_provider.wake(self.server_id, on_progress):
                raise
        if not remote_setup.ready(remote.get(self.server_id)):
            # nach einem Update von NVAI-open: ComfyUI und Pakete auf denselben Stand bringen, geladen wird nur, was fehlt
            await self._others_done(on_progress)
            await remote_setup.install(self.server_id, on_progress, waited=True)
            await remote_setup.stop(self.server_id)
        if not self._checked:
            if await remote_setup.nodes_differ(self.server_id):  # neue Knoten liest ComfyUI erst beim Start
                await self._others_done(on_progress)
                await remote_setup.sync_nodes(self.server_id)
                await remote_setup.stop(self.server_id)
            self._checked = True
        if await self.is_running(fresh=True) or await self._comes_up():
            return
        await remote_setup.start(self.server_id)
        self._drop()  # der Anschluss dort kann ein anderer sein als beim letzten Mal
        self.ran, self.loaded = set(), None
        end = time.monotonic() + 240
        while time.monotonic() < end:
            if await self.is_running():
                return
            if await remote_setup.running_port(self.server_id) is None:
                break  # schon wieder beendet
            await asyncio.sleep(1)
        await self.pull_log()
        raise self.not_started()

    async def _others_done(self, on_progress: Any = None) -> None:
        """Bevor ComfyUI dort neu starten muss: warten, bis ein anderes NVAI-open auf demselben Server fertig gerechnet hat."""
        end, silent, waited = time.monotonic() + OTHERS_S, time.monotonic() + SILENT_S, False
        while (n := await others(self.server_id)) != 0:
            if time.monotonic() > end:
                raise remote.RemoteError("busy", remote_setup.busy_text())
            if n is not None:
                silent = time.monotonic() + SILENT_S
            elif time.monotonic() > silent:
                break  # es lebt, antwortet aber seit Minuten nicht: hängt, und der Neustart hilft auch dem anderen
            if on_progress:
                on_progress(0.0, t("wartet: Auf dem Server rechnet gerade ein anderes NVAI-open", "waiting: another NVAI-open is computing on the server"))
            waited = True
            await asyncio.sleep(5)
        if waited:
            comfy.begins_now()

    async def _comes_up(self) -> bool:
        """Der Prozess dort lebt, antwortet aber nicht. Vielleicht startet ihn gerade ein anderes NVAI-open: erst abwarten, dann neu starten."""
        end = time.monotonic() + SILENT_S
        while self._there is not None and time.monotonic() < end:
            if await self.is_running(10.0, fresh=True):
                return True
            await asyncio.sleep(2)
        return False

    async def pull_log(self) -> None:
        """Protokoll des Servers holen, für Fehlermeldungen und „Problem melden“ (ohne Adresse und Benutzer)."""
        try:
            self.log_path.write_text(await remote_setup.log_tail(self.server_id), encoding="utf-8")
        except (remote.RemoteError, OSError) as exc:
            log.info("Protokoll der Remote-GPU nicht lesbar: %s", exc)

    def stop(self) -> None:
        self.loaded, self.ran, self._up = None, set(), False

    async def shutdown(self, timeout: float = 20.0) -> None:
        self.stop()
        self._checked = False  # eigene Knoten beim nächsten Start neu abgleichen (nodepacks lädt manche erst bei Bedarf)
        if any(s["id"] == self.server_id and s.get("asleep") for s in remote.servers()):
            return  # angehalten: Dort läuft nichts mehr, und das Verbinden kostete nur Zeit
        try:
            await asyncio.wait_for(self._end_there(), timeout)
        except (remote.RemoteError, asyncio.TimeoutError) as exc:
            log.info("ComfyUI auf der Remote-GPU nicht beendet: %s", exc)

    async def _end_there(self) -> None:
        """ComfyUI dort beenden, aber nur das eigene und nur, wenn es niemand sonst braucht: Ein zweites NVAI-open auf demselben Server
        rechnet mit demselben. Bis 1.12.2 riss das Zurückschalten auf diesen PC dessen Clip mit ab (26.12.2026)."""
        use = await remote_setup.use(self.server_id)
        if use["running"]:
            busy = (use["queue"] or 0) > len(self._runs)
            if busy or use["mine"] is False or use["mine"] is None and use["queue"] is None:
                log.info("ComfyUI auf der Remote-GPU bleibt an: Ein anderes NVAI-open benutzt es")
                return
        await remote_setup.stop(self.server_id)

    async def close(self) -> None:
        self._drop()

    # -- Dateien

    async def _push_stages(self, graph: dict[str, Any]) -> None:
        """Zwischenstände (resume.py) stehen im Graphen mit ihrem Pfad auf diesem PC. Auf dem Server liegen sie unter
        ~/nvai-remote/zwischen: Was geladen wird, geht vorher hinüber, was entsteht, holt tidy zurück."""
        nodes = [n["inputs"] for n in graph.values() if isinstance(n, dict)
                 and n.get("class_type") in (workflows.CHECKPOINT_NODE, workflows.LOAD_CHECKPOINT_NODE)]
        if not nodes:
            return
        folder = f"{remote.FOLDER}/zwischen"
        home = remote.get(self.server_id).get("home") or ""
        conn = await remote.link(self.server_id).get()
        async with conn.start_sftp_client() as sftp:
            await sftp.makedirs(folder, exist_ok=True)
            for inputs in nodes:
                mine = Path(str(inputs["path"]))
                name = f"{mine.parent.name}_{mine.name}"
                self._stages[name] = mine
                if mine.is_file():
                    await sftp.put(str(mine), f"{folder}/{name}")
                inputs["path"] = f"{home}/{folder}/{name}"

    async def push_inputs(self, graph: dict[str, Any]) -> None:
        """Was der Graph aus input/ liest, auf den Server legen."""
        await self._push_stages(graph)
        self._outputs |= {n["inputs"]["filename_prefix"] for n in graph.values() if isinstance(n, dict) and isinstance((n.get("inputs") or {}).get("filename_prefix"), str)}
        folder = config.COMFY_ROOT / "input"
        names = {v.removesuffix(" [input]") for n in graph.values() if isinstance(n, dict) for v in (n.get("inputs") or {}).values()
                 if isinstance(v, str) and 0 < len(v) < 200 and re.fullmatch(r"[\w .()\[\]-]+\.\w{2,5}(?: \[input\])?", v)}
        todo = [n for n in sorted(names - self._sent) if (folder / n).is_file()]
        if not todo:
            return
        conn = await remote.link(self.server_id).get()
        async with conn.start_sftp_client() as sftp:
            for name in todo:
                await sftp.put(str(folder / name), f"{remote.FOLDER}/ComfyUI/input/{name}")
                self._sent.add(name)

    async def fetch(self, items: list[tuple[dict[str, Any], Path]]) -> None:
        """Ergebnisse vom Server holen. Reißt die Verbindung dabei ab, nach dem Wiederverbinden noch einmal."""
        for attempt in range(5):
            try:
                conn = await remote.link(self.server_id).get()
                async with conn.start_sftp_client() as sftp:
                    for img, dest in items:
                        src = "/".join(x for x in (remote.FOLDER, "ComfyUI", img.get("type") or "output", img.get("subfolder") or "", img["filename"]) if x)
                        if dest.exists() and dest.stat().st_size == (await sftp.stat(src)).size:
                            continue
                        await sftp.get(src, str(dest))
                return
            except (asyncssh.Error, OSError, remote.RemoteError) as exc:
                if attempt == 4 or isinstance(exc, asyncssh.SFTPNoSuchFile) or not await self.recover():
                    raise RuntimeError(t(f"Das Ergebnis ließ sich nicht vom Server holen: {exc}", f"The result could not be fetched from the server: {exc}")) from exc

    async def tidy(self) -> None:
        """Eingaben und Ergebnisse auf dem Server löschen: Dort bleiben nur ComfyUI und die Modelle. Neue Zwischenstände
        kommen vorher auf diesen PC, auch nach einem Abbruch: Der Auftrag geht dann von dort weiter. Hat noch ein anderes
        NVAI-open seinen Schlüssel dort, geht nur das Eigene und was seit zwölf Stunden liegt: Der andere holt vielleicht gerade
        sein Ergebnis ab."""
        names, self._sent = self._sent, set()
        outputs, self._outputs = self._outputs, set()
        stages, self._stages = self._stages, {}
        try:
            if stages:
                await self._pull_stages(stages)
        except (remote.RemoteError, OSError, asyncssh.Error) as exc:
            log.info("Zwischenstände der Remote-GPU nicht geholt: %s", exc)
        own = " ".join([*(shlex.quote(f"input/{n}") for n in sorted(names)), *(shlex.quote(f"../zwischen/{n}") for n in sorted(stages)),
                        *(shlex.quote(f"output/{p}") + "*" for p in sorted(outputs) if p)])
        try:
            await remote.link(self.server_id).script(remote.OTHER_KEYS % remote._key_parts() + f'''
cd "$HOME/nvai-remote/ComfyUI" || exit 0
rm -f -- {own or "input/.leer"}
if [ "${{n:-0}}" = 0 ]; then rm -rf output/* temp/* ../zwischen/*
else find input output temp ../zwischen -type f -mmin +720 -delete 2>/dev/null; fi
''', 30)
        except remote.RemoteError as exc:
            log.info("Aufräumen auf der Remote-GPU ging nicht: %s", exc)

    async def _pull_stages(self, stages: dict[str, Path]) -> None:
        conn = await remote.link(self.server_id).get()
        async with conn.start_sftp_client() as sftp:
            for name, mine in stages.items():
                src = f"{remote.FOLDER}/zwischen/{name}"
                if mine.is_file() or not await sftp.exists(src):
                    continue
                mine.parent.mkdir(parents=True, exist_ok=True)
                part = mine.with_suffix(".tmp")
                await sftp.get(src, str(part))
                part.replace(mine)


async def others(server_id: str) -> int | None:
    """Läufe eines anderen NVAI-open, die auf diesem Server gerade rechnen oder warten. None: ComfyUI läuft dort, sagt aber nichts."""
    use = await remote_setup.use(server_id)
    if not use["running"]:
        remote.note_others(server_id, 0)
        return 0
    if use["queue"] is None:
        return None
    far = comfy.main()
    n = max(0, use["queue"] - (len(far._runs) if isinstance(far, RemoteBackend) and far.server_id == server_id else 0))
    remote.note_others(server_id, n)
    return n


async def activate(server_id: str | None) -> None:
    """Rechnen auf der Remote-GPU (oder mit None wieder auf diesem PC). Das andere ComfyUI wird beendet: Hier wird die
    Grafikkarte frei, dort bleibt nichts laufen, außer ein anderes NVAI-open benutzt es (_end_there)."""
    old = comfy.main()
    if server_id:
        if not remote_setup.ready(remote.get(server_id)):
            raise remote.RemoteError("setup", t("Der Server ist noch nicht eingerichtet.", "The server is not set up yet."))
        try:
            await remote_models.refresh(server_id)
            await remote.check(server_id)  # auch, ob dort inzwischen ein ComfyUI ohne Passwort offen steht
        except remote.RemoteError as exc:
            # angehalten oder eingefroren: trotzdem umschalten, der nächste Auftrag startet ihn (ensure). Bekannt ist, was zuletzt dort lag
            server = remote.get(server_id)
            if exc.code != "unreachable" or not (remote_provider.usable(server) and server.get("auto_start", True)):
                raise
        await old.shutdown()
        if isinstance(old, RemoteBackend):
            await old.close()
        comfy.set_remote(RemoteBackend(server_id))
        remote.set_active(server_id)
    else:
        remote.set_active(None)
        comfy.set_remote(None)
        if isinstance(old, RemoteBackend):
            await old.shutdown()
            await old.close()


def restore() -> None:
    """Beim Start von NVAI-open: Die zuletzt gewählte Remote-GPU bleibt gewählt, verbunden wird beim ersten Auftrag."""
    server = remote.active()
    if server:
        comfy.set_remote(RemoteBackend(server["id"]))


async def shutdown() -> None:
    """Beim Beenden von NVAI-open: ComfyUI auf dem Server beenden und die Verbindungen schließen. Der Server selbst läuft weiter."""
    await remote_watch.shutdown()
    far = comfy.main()
    if isinstance(far, RemoteBackend):
        if far.process_alive():
            await far.shutdown(12.0)
        await far.close()
    await remote.shutdown()
