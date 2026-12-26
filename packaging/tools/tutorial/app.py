"""Finds NVAI-open, starts a second one for recording, and talks to both.

The second one ("the copy") never shows anything of yours: it gets an empty data folder inside the tutorial's work folder, ports
of its own, and answers only on this computer. Your own NVAI-open keeps running untouched; the tool asks it for the voice
and the finished film.
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

PORT = int(os.environ.get("NVAI_TUTORIAL_PORT") or 8122)  # the copy; with another number (8124) two run side by side
# Helpers of the copy, away from those of your own NVAI-open
_MORE = (PORT - 8122) * 50
PORTS = {"NVAI_COMFY_URL": f"http://127.0.0.1:{8198 + _MORE}", "NVAI_COMFY_TEXT_URL": f"http://127.0.0.1:{8199 + _MORE}",
         "NVAI_TRIPOSG_URL": f"http://127.0.0.1:{8210 + _MORE}", "NVAI_TRELLIS2_URL": f"http://127.0.0.1:{8211 + _MORE}",
         "NVAI_QWEN3TTS_PORT": str(8212 + _MORE), "NVAI_JEVERATION_PORT": str(8213 + _MORE), "NVAI_CHATTERBOX_PORT": str(8214 + _MORE)}
REPO = Path(__file__).resolve().parents[3]


def installed() -> dict[str, object]:
    """Folders and port of the installed Windows version."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\NV-AI") as key:
            out = {}
            for name in ("InstallDir", "ModelDir", "Port"):
                try:
                    out[name] = winreg.QueryValueEx(key, name)[0]
                except OSError:
                    pass
            return out
    except (ImportError, OSError):
        return {}


def _python(folder: Path) -> Path:
    return folder / "server" / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def find_app(folder: str | None = None) -> Path:
    """The NVAI-open to record: the given folder, otherwise the installed one, otherwise this repository."""
    tried = [Path(p) for p in (folder, installed().get("InstallDir") if not folder else None, None if folder else REPO) if p]
    for p in tried:
        if _python(p).exists() and (p / "server" / "nvai").is_dir():
            return p.resolve()
    raise SystemExit("NVAI-open not found in: " + ", ".join(map(str, tried)) + "\nName its folder with --app <folder>.")


def own_url() -> str:
    """Your own NVAI-open, for the voice and the film."""
    return os.environ.get("NVAI_API_URL") or f"http://127.0.0.1:{installed().get('Port') or 8100}"


class Api:
    """The REST interface of one NVAI-open."""

    def __init__(self, url: str):
        self.url = url.rstrip("/")

    def __call__(self, path: str, data: object = None, method: str | None = None, timeout: float = 120):
        body = None if data is None else json.dumps(data).encode()
        req = urllib.request.Request(self.url + path, body, {"content-type": "application/json"},
                                     method=method or ("GET" if data is None else "POST"))
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                text = r.read()
                return json.loads(text) if text else None
        except urllib.error.HTTPError as e:
            raise SystemExit(f"NVAI-open refused {path}: {e.code} {e.read().decode('utf-8', 'replace')[:500]}") from None
        except urllib.error.URLError:
            raise SystemExit(f"NVAI-open does not answer at {self.url}. Start it first.") from None

    def alive(self) -> bool:
        try:
            with urllib.request.urlopen(self.url + "/api/version", timeout=2) as r:
                return json.loads(r.read()).get("name") == "NV-AI"
        except (OSError, ValueError):
            return False

    def upload(self, path: Path, name: str, folder: str, **more: str) -> str:
        """Puts a file into the history (in this folder) and returns its id. more: said and language of a voice recording."""
        edge = uuid.uuid4().hex
        head = ("".join(f'--{edge}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n' for k, v in {"folder": folder, **more}.items())
                + f'--{edge}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\n'
                "Content-Type: application/octet-stream\r\n\r\n").encode()
        req = urllib.request.Request(self.url + "/api/upload", head + path.read_bytes() + f"\r\n--{edge}--\r\n".encode(),
                                     {"content-type": f"multipart/form-data; boundary={edge}"})
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                return json.loads(r.read())["id"]
        except urllib.error.HTTPError as e:
            raise SystemExit(f"Upload of {path.name} refused: {e.read().decode('utf-8', 'replace')[:300]}") from None

    def download(self, file: str, target: Path) -> Path:
        """file: the file name of an asset, or its address /files/…"""
        address = file if file.startswith("/files/") else "/files/" + urllib.parse.quote(file)
        target.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(self.url + address, timeout=300) as r, target.open("wb") as f:
            while part := r.read(1 << 20):
                f.write(part)
        return target

    def wait(self, job: str, what: str) -> dict:
        """Waits for a job and shows how far it is."""
        shown = None
        while True:
            j = self(f"/api/jobs/{job}")
            if j["status"] not in ("queued", "running"):
                print(" " * 60, end="\r")
                if j["status"] != "done":
                    raise SystemExit(f"{what}: {j['status']} {j.get('error') or ''}")
                return j
            now = f"{what}: {j['status']} {round(100 * (j.get('progress') or 0))} %"
            if now != shown:
                print(now.ljust(60), end="\r", flush=True)
                shown = now
            time.sleep(1.5)


def _taken(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) == 0


class Copy:
    """The second NVAI-open: `with Copy(work, app) as api:`. If `tutorial.py open` already runs it, it is used and left running."""

    def __init__(self, work: Path, app: Path):
        self.data, self.log, self.app = work / "data", work / "server.log", app
        self.api = Api(f"http://127.0.0.1:{PORT}")
        self.process: subprocess.Popen | None = None

    def _is_mine(self) -> bool:
        """Does the server on this port really use the work folder? Otherwise your own history would be recorded."""
        return Path(self.api("/api/settings/folders")["data_dir"]).resolve() == self.data.resolve()

    def __enter__(self) -> Api:
        if self.api.alive():
            if not self._is_mine():
                raise SystemExit(f"Port {PORT} belongs to another NVAI-open, which is not recorded. Close it first.")
            return self.api
        if _taken(PORT):
            raise SystemExit(f"Port {PORT} is used by another program.")
        self.data.mkdir(parents=True, exist_ok=True)
        env = {k: v for k, v in os.environ.items() if k not in ("NVAI_TOKEN", "NVAI_TOKEN_FILE", "NVAI_API_URL")}
        env.update({k: v for k, v in PORTS.items() if k not in os.environ})
        env.update(NVAI_HOST="127.0.0.1", NVAI_PORT=str(PORT), NVAI_DATA_DIR=str(self.data), NVAI_UPDATE_CHECK="0")
        if "NVAI_MODEL_DIR" not in env and (models := installed().get("ModelDir")):
            env["NVAI_MODEL_DIR"] = str(models)          # your models count as installed, nothing is loaded twice
        with self.log.open("w", encoding="utf-8") as log:
            self.process = subprocess.Popen([str(_python(self.app)), "-m", "uvicorn", "nvai.main:app", "--host", "127.0.0.1",
                                             "--port", str(PORT), "--timeout-graceful-shutdown", "5"],
                                            cwd=self.app / "server", env=env, stdout=log, stderr=subprocess.STDOUT)
        for _ in range(240):
            if self.api.alive():
                if not self._is_mine():
                    self.__exit__()
                    raise SystemExit("The second NVAI-open did not take the work folder; nothing was recorded.")
                return self.api
            if self.process.poll() is not None:
                break
            time.sleep(0.5)
        self.__exit__()
        raise SystemExit(f"The second NVAI-open did not start. See {self.log}")

    def __exit__(self, *error) -> None:
        if not self.process:
            return
        try:                                             # like Ctrl+C: it also ends its ComfyUI and the voice helpers
            urllib.request.urlopen(urllib.request.Request(self.api.url + "/api/shutdown", b"{}",
                                                          {"content-type": "application/json"}), timeout=10).read()
        except OSError:
            pass
        try:
            self.process.wait(40)
        except subprocess.TimeoutExpired:
            self.process.kill()
        self.process = None


if __name__ == "__main__":
    print("NVAI-open to record:", find_app(sys.argv[1] if len(sys.argv) > 1 else None))
    print("Your own NVAI-open: ", own_url(), "(running)" if Api(own_url()).alive() else "(not running)")
