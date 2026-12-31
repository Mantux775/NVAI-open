"""Modelle auf der Remote-GPU (seit 1.12.0): was dort liegt, laden und löschen.

Rechnet eine Remote-GPU, meint „geladen“ bei allem, was über ComfyUI läuft, den Server. Der Server lädt die Dateien selbst von
Hugging Face, nicht über diesen PC. Bei gesperrten Repos holt dieser PC mit dem Token des Nutzers nur den zeitlich begrenzten
Link auf die Datei: Das Token verlässt den PC nie. Eigene LoRA-Dateien gehen von hier hinüber.
"""
from __future__ import annotations

import asyncio
import json
import logging
import shlex
import time
from pathlib import Path
from typing import Any, Callable

from . import config, remote
from .i18n import t

log = logging.getLogger("nvai.remote")

# Ordner, aus denen ComfyUI Modelle liest; alles andere (Sprache, 3D, Gesang …) rechnet auf diesem PC
FOLDERS = {"checkpoints", "diffusion_models", "unet", "text_encoders", "clip", "clip_vision", "vae", "loras", "controlnet",
           "model_patches", "latent_upscale_models", "upscale_models", "frame_interpolation", "audio_encoders", "embeddings"}
_files: dict[str, dict[str, int]] = {}
_parts: dict[str, dict[str, int]] = {}  # angefangene Downloads (Pfad mit .part: Größe), Stand der letzten Abfrage


_seen: dict[str, dict[str, str]] = {}


def _cache_file(server_id: str) -> Path:
    return config.DATA_DIR / "remote" / f"models_{server_id}.json"


def rel(f: dict[str, Any]) -> str | None:
    """Pfad einer Katalogdatei im Modellordner des Servers; None, wenn sie nur auf diesem PC gebraucht wird."""
    if f.get("snapshot") or str(f.get("target") or "").split("/")[0] not in FOLDERS:
        return None
    if f.get("local"):  # eigene Datei von diesem PC (own_models): liegt dort unter dem Namen, den auch ComfyUI hier sieht
        return f"{f['target']}/{f['comfy'].replace(chr(92), '/')}"
    return f"{f['target']}/{f.get('as') or Path(f['file']).name}"


def there(server_id: str) -> dict[str, int]:
    """Dateien auf dem Server (Pfad: Größe), Stand der letzten Abfrage."""
    if server_id not in _files:
        try:
            _files[server_id] = {str(k): int(v) for k, v in json.loads(_cache_file(server_id).read_text(encoding="utf-8")).items()}
        except (OSError, ValueError, AttributeError, TypeError):
            _files[server_id] = {}
    return _files[server_id]


def size(f: dict[str, Any]) -> int | None:
    """Größe der Datei auf der aktiven Remote-GPU oder None, wenn sie dort fehlt."""
    server, path = remote.active(), rel(f)
    return there(server["id"]).get(path) if server and path else None


_LIST = r'''
mkdir -p "$HOME/nvai-remote/models" && cd "$HOME/nvai-remote/models" && find . -type f -printf "%P\t%s\n"
df -Pk "$HOME" | awk 'NR==2{print "disk=" $3 " " $4}'
'''


def known(server_id: str) -> bool:
    """Wurde seit dem Start schon nachgesehen, was dort liegt?"""
    return server_id in _seen


async def refresh(server_id: str, more: str = "") -> dict[str, int]:
    """Neu nachsehen, was auf dem Server liegt und wie viel Platz noch ist. more: weitere Zeilen des Skripts, ihre Ausgabe
    (Name=Wert) steht danach in _seen."""
    out = await remote.link(server_id).script(_LIST + more, 60)
    found: dict[str, int] = {}
    parts: dict[str, int] = {}
    for line in out.splitlines():
        name, tab, n = line.rpartition("\t")
        if tab and n.isdigit():
            (parts if name.endswith(".part") else found)[name] = int(n)
    _seen[server_id] = remote.parse_lines(out)
    used, _, free = _seen[server_id].get("disk", "").partition(" ")
    if used.isdigit() and free.isdigit():
        remote.get(server_id).update(disk_free_gb=round(int(free) / 1024 ** 2), disk_total_gb=round((int(used) + int(free)) / 1024 ** 2))
    _files[server_id], _parts[server_id] = found, parts
    path = _cache_file(server_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(found, indent=0), encoding="utf-8")
    remote.save()
    return found


# ------------------------------------------------------------ Speicherplatz

_SIZES = r'''
du -k --max-depth=1 "$HOME/nvai-remote" 2>/dev/null | awk '{n=$2; sub(/.*\//, "", n); print "dir_" n "=" $1}'
'''


async def storage(server_id: str) -> dict[str, Any]:
    """Wie voll die Platte des Servers ist und was wie viel belegt (Nutzer 25.12.2026: „wieviel speicher da ist und was wiviel
    belegt“). models: fertig geladene Modelle mit ihren eigenen Dateien (gb) und dem, was sie mit anderen teilen (shared_gb);
    shared: diese geteilten Dateien; loose: Dateien, die kein fertig geladenes Modell braucht, etwa ein abgebrochener Download."""
    from . import jobs, registry
    await refresh(server_id, _SIZES)
    seen, found, parts = _seen[server_id], there(server_id), _parts.get(server_id) or {}
    kb = {k[4:]: int(v) for k, v in seen.items() if k.startswith("dir_") and v.isdigit()}
    used, _, free = seen.get("disk", "0 0").partition(" ")
    gb = lambda n: round(n / 1024 ** 3, 2)  # noqa: E731
    models_b = sum(found.values()) + sum(parts.values())
    ours_kb = max(kb.get("nvai-remote", 0), round(models_b / 1024))
    loading = {str(rel(f)) for e in jobs.downloads_to(server_id) for f in e["files"]}

    def sort() -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
        entries = [e for e in registry.all_entries() if e.get("kind") not in registry.LOCAL_KINDS and all(rel(f) for f in e["files"])]
        ready = [e for e in entries if registry.is_installed(e)]
        users: dict[str, list[str]] = {}
        for e in ready:
            for path in {str(rel(f)) for f in e["files"]} & found.keys():
                users.setdefault(path, []).append(e["id"])
        names = {e["id"]: registry.display_name(e) for e in entries}
        models = []
        for e in ready:
            mine = [p for p in {str(rel(f)) for f in e["files"]} if p in users]
            own = [p for p in mine if len(users[p]) == 1]
            models.append({"id": e["id"], "name": names[e["id"]], "kind": e["kind"], "gb": gb(sum(found[p] for p in own)),
                           "shared_gb": gb(sum(found[p] for p in mine if len(users[p]) > 1)), "files": len(mine)})
        shared = [{"path": p, "gb": gb(found[p]), "used_by": sorted(names[i] for i in ids)} for p, ids in users.items() if len(ids) > 1]
        loose = []
        for path, size_b in {**{p: n for p, n in found.items() if p not in users}, **parts}.items():
            real = path.removesuffix(".part")
            of = sorted(names[e["id"]] for e in entries if real in {rel(f) for f in e["files"]})
            loose.append({"path": path, "gb": gb(size_b), "partial": path != real, "loading": real in loading, "used_by": of[:3]})
        big = lambda x: -x["gb"]  # noqa: E731
        return sorted(models, key=big), sorted(shared, key=big), sorted(loose, key=big)

    with remote.at(server_id):
        models, shared, loose = await asyncio.to_thread(sort)
    return {"total_gb": gb((int(used) + int(free)) * 1024), "used_gb": gb(int(used) * 1024), "free_gb": gb(int(free) * 1024),
            "models_gb": gb(models_b), "program_gb": gb(ours_kb * 1024 - models_b), "rest_gb": gb(max(0, int(used) - ours_kb) * 1024),
            "models": models, "shared": shared, "loose": loose}


async def drop_loose(server_id: str, paths: list[str]) -> float:
    """Dateien löschen, die kein fertig geladenes Modell braucht. Was gerade geladen wird, bleibt."""
    free = {x["path"] for x in (await storage(server_id))["loose"] if not x["loading"]}
    if stay := [p for p in paths if p not in free]:
        raise remote.RemoteError("busy", t(f"Diese Dateien werden gebraucht oder gerade geladen: {', '.join(Path(p).name for p in stay)}",
                                           f"These files are needed or being downloaded: {', '.join(Path(p).name for p in stay)}"))
    return await delete(server_id, paths)


# ------------------------------------------------------------ Laden

def _hf_link(f: dict[str, Any]) -> tuple[str, int]:
    """Direkter Link auf die Datei und ihre Größe. Bei gesperrten Repos ein signierter Link, der nur kurz gilt."""
    from huggingface_hub import get_hf_file_metadata, hf_hub_url

    from . import registry
    meta = get_hf_file_metadata(hf_hub_url(f["repo"], f["file"], revision=f.get("revision")), token=registry.hf_token() or False)
    return meta.location, int(meta.size or 0)


def _civitai_link(url: str) -> tuple[str, int]:
    import httpx

    from . import registry
    head = {"Authorization": f"Bearer {tok}"} if (tok := registry.civitai_token()) and "civitai.com" in url else {}
    with httpx.stream("GET", url, headers=head, follow_redirects=False, timeout=60) as r:
        if r.status_code in (401, 403):
            raise RuntimeError(t("Civitai verlangt für diesen Download einen API-Schlüssel – unter „Modelle“ → „Civitai“ eintragen.",
                                 "Civitai requires an API key for this download – enter it under “Models” → “Civitai”."))
        link = r.headers.get("location") or url
    with httpx.stream("GET", link, headers={"Range": "bytes=0-0"}, timeout=60) as r:
        total = (r.headers.get("content-range") or "").rpartition("/")[2]
    return link, int(total) if total.isdigit() else 0


# Der Link kommt über die Eingabe in eine Datei, die nur der Benutzer lesen darf: In der Prozessliste stünde er für alle
_FETCH = r'''
B="$HOME/nvai-remote"; D="$B/models/"@DEST@; mkdir -p "$(dirname "$D")" "$B/laden"; cd "$B/laden" || exit 0
umask 077; rm -f @ID@.rc; printf 'url = "%s"\n' @URL@ > @ID@.conf; printf '%s\n' @URL@ > @ID@.url
cat > @ID@.sh <<'@@S'
if command -v curl >/dev/null 2>&1; then curl -fsSL --retry 6 --retry-delay 3 -C - -K "$1.conf" -o "$2.part"
elif command -v wget >/dev/null 2>&1; then wget -q -c -t 6 -i "$1.url" -O "$2.part"
else python3 -c 'import sys,shutil,urllib.request as u; shutil.copyfileobj(u.urlopen(open(sys.argv[1]+".url").read().strip()), open(sys.argv[2]+".part","wb"), 1<<20)' "$1" "$2"; fi
echo $? > "$1.rc"; rm -f "$1.conf" "$1.url" "$1.sh"
@@S
(setsid nohup sh @ID@.sh @ID@ "$D" > @ID@.log 2>&1 < /dev/null & echo $! > @ID@.pid); echo ok
'''
_FETCH_STATE = r'''
cd "$HOME/nvai-remote/laden" 2>/dev/null; echo "rc=$(cat @ID@.rc 2>/dev/null)"; echo "log=$(tail -c 200 @ID@.log 2>/dev/null | tr '\n' ' ')"
echo "size=$(stat -c %s "$HOME/nvai-remote/models/"@DEST@.part 2>/dev/null)"
'''


async def _fetch(server_id: str, path: str, link: Callable[[], tuple[str, int]], tick: Callable[[int, int], None],
                 should_stop: Callable[[], bool] | None) -> None:
    lk, job, q = remote.link(server_id), f"d{int(time.time() * 1000) % 10 ** 9}", shlex.quote(path)
    fill = lambda text, url="": text.replace("@DEST@", q).replace("@ID@", job).replace("@URL@", shlex.quote(url))  # noqa: E731
    for attempt in range(4):  # ein signierter Link gilt nur eine Weile: dann mit einem neuen dort weiter, wo er aufhörte
        url, total = await asyncio.to_thread(link)
        if "ok" not in await lk.script(fill(_FETCH, url)):
            raise RuntimeError(t("Der Server nimmt keine Dateien an.", "The server does not accept files."))
        lost = 0
        while True:
            await asyncio.sleep(1.0)
            if should_stop and should_stop():
                await lk.script(f'cd "$HOME/nvai-remote/laden" && kill -- -"$(ps -o pgid= -p "$(cat {job}.pid)" | tr -d " ")" 2>/dev/null; rm -f {job}.*')
                from . import registry
                raise registry.DownloadCancelled()
            try:
                st = remote.parse_lines(await lk.script(fill(_FETCH_STATE), 30))
                lost = 0
            except remote.RemoteError:
                lost += 1  # Verbindung weg (etwa der nächtliche Wechsel der eigenen IP): Der Server lädt weiter
                if lost > 40:
                    raise
                await asyncio.sleep(3)
                continue
            have = int(st["size"]) if st.get("size", "").isdigit() else 0
            tick(have, total)
            if st.get("rc"):
                break
        await lk.script(f'rm -f "$HOME/nvai-remote/laden/{job}".*')
        if st["rc"] == "0" and (not total or have == total):
            await lk.script(f'cd "$HOME/nvai-remote/models" && mv -f {q}.part {q}')
            return
        log.warning("Download auf der Remote-GPU: %s, Ende mit %s bei %s von %s Bytes", path, st["rc"], have, total)
        if total and have > total:
            await lk.script(f'rm -f "$HOME/nvai-remote/models/"{q}.part')
    raise RuntimeError(t(f"{Path(path).name} ließ sich auf dem Server nicht laden: {st.get('log') or st.get('rc')}",
                         f"{Path(path).name} could not be downloaded on the server: {st.get('log') or st.get('rc')}"))


async def _upload(server_id: str, src: Path, path: str, tick: Callable[[int, int], None]) -> None:
    conn = await remote.link(server_id).get()
    dest = f"{remote.FOLDER}/models/{path}"
    async with conn.start_sftp_client() as sftp:
        await sftp.makedirs(dest.rpartition("/")[0], exist_ok=True)
        await sftp.put(str(src), dest + ".part", progress_handler=lambda s, d, done, total: tick(done, total))
        await sftp.posix_rename(dest + ".part", dest)


def download(entry: dict[str, Any], on_progress: Callable[[float, str], None] | None = None,
             should_stop: Callable[[], bool] | None = None) -> list[Path]:
    """Alle Dateien eines Modells auf den Server laden (Gegenstück zu registry.download). Blockiert, gehört in einen Thread."""
    server = remote.active()
    assert server is not None
    return remote.wait(_download(server["id"], entry, on_progress or (lambda f, s: None), should_stop))


async def _download(server_id: str, entry: dict[str, Any], say: Callable[[float, str], None],
                    should_stop: Callable[[], bool] | None) -> list[Path]:
    from . import registry
    await refresh(server_id)
    todo = [f for f in entry["files"] if rel(f)]
    failed: list[str] = []

    async def weight(f: dict[str, Any]) -> int:
        if str(rel(f)) in there(server_id) or f.get("optional") and not registry.file_relevant(f):
            return 0
        try:
            if f.get("local"):
                return Path(f["local"]).stat().st_size
            return (await asyncio.to_thread(_hf_link, f))[1] if f.get("repo") and not entry.get("uploaded") else 1
        except Exception:  # noqa: BLE001 - kein Zugang oder kein Netz: das meldet gleich der Download selbst
            return 1
    # nach Bytes statt nach Dateien: Bei LTX-2.5 stand sonst zehn Minuten lang „0 %“, weil die erste von 13 Dateien 22 GB hat
    share = await asyncio.gather(*(weight(f) for f in todo))
    whole, before = sum(share) or 1, 0
    room = remote.get(server_id).get("disk_free_gb") or 0
    need = (whole - sum(n for p, n in _parts.get(server_id, {}).items() if p.removesuffix(".part") in {rel(f) for f in todo})) / 1024 ** 3
    if need > room - 1:  # vorher sagen, nicht nach 40 GB an der letzten Datei scheitern
        raise RuntimeError(t(f"Auf dem Server sind nur {room} GB frei, nötig sind {need:.0f} GB. Unter „Remote-GPU“ → „Modelle und Speicher“ Platz schaffen.",
                             f"Only {room} GB are free on the server, {need:.0f} GB are needed. Make room under “Remote GPU” → “Models and storage”."))
    for i, f in enumerate(todo):
        path, name = str(rel(f)), Path(f["file"]).name
        head = f"{i + 1}/{len(todo)} {name}"
        base, before = before, before + share[i]
        if path in there(server_id):
            say(base / whole, t(f"{head}: bereits auf dem Server", f"{head}: already on the server"))
            continue
        if f.get("optional") and not registry.file_relevant(f):
            continue
        say(base / whole, t(f"{head}: startet", f"{head}: starting"))
        last = [0.0]

        def tick(done: int, total: int, base: int = base, part: int = share[i]) -> None:
            if time.monotonic() - last[0] > 0.8:
                last[0] = time.monotonic()
                say(min(1.0, (base + part * (done / total if total else 0)) / whole), f"{head}: {done / 1e9:.1f} / {total / 1e9:.1f} GB")

        with remote.here():
            here = registry.file_path(f)
        try:
            if f.get("url"):
                await _fetch(server_id, path, lambda f=f: _civitai_link(f["url"]), tick, should_stop)
            elif f.get("repo") and not entry.get("uploaded") and not f.get("local"):
                await _fetch(server_id, path, lambda f=f: _hf_link(f), tick, should_stop)
            elif here.exists():
                await _upload(server_id, here, path, tick)
            else:
                raise RuntimeError(t(f"{name} gibt es nur auf dem PC, auf dem sie hinzugefügt wurde.",
                                     f"{name} only exists on the computer it was added on."))
        except registry.DownloadCancelled:
            raise
        except Exception as exc:
            blocked = type(exc).__name__ in ("GatedRepoError", "RepositoryNotFoundError") or " 403 " in f" {exc} "
            if not f.get("optional"):
                raise (registry.access_missing(f) if blocked else exc) from exc
            log.warning("Zusatz %s nicht auf den Server geladen: %s", name, type(exc).__name__)
            if not blocked:
                failed.append(f"{name}: {exc}")
        await refresh(server_id)
    if failed:
        raise RuntimeError(t(f"Das Modell ist geladen, aber diese Zusätze nicht: {'; '.join(failed)[:600]}",
                             f"The model is downloaded, but these extras are not: {'; '.join(failed)[:600]}"))
    say(1.0, t("fertig", "done"))
    return []


# ------------------------------------------------------------ Löschen

async def delete(server_id: str, paths: list[str]) -> float:
    """Dateien auf dem Server löschen; gibt die frei gewordenen GB zurück."""
    known = {**there(server_id), **_parts.get(server_id, {})}
    paths = [p for p in paths if p in known]
    if paths:
        freed = sum(known[p] for p in paths)
        await remote.link(server_id).script('cd "$HOME/nvai-remote/models" && rm -f -- ' + " ".join(shlex.quote(p) for p in paths))
        await refresh(server_id)
        return round(freed / 1024 ** 3, 2)
    return 0.0
