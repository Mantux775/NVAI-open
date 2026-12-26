"""Takes pictures of the recording copy in an invisible browser, with real mouse and keyboard events.

    async def studio(b):                       # in shots.py of your work folder
        await b.open("Studio", project="My first film")
        await b.shot("start")
        await b.hover("Export", name="export")  # composer: spot("export") is where the pointer goes
        await b.shot("export_hover")
        await b.click("Export")

Pictures instead of a screen recording: every one is as sharp as a photo (3840 x 2160), and pointer, camera and timing are added
later, so a single one can be taken again at any time.

Privacy: the browser is a fresh one without accounts, it reaches nothing but this computer, and its profile is deleted at the end.
Before every picture the visible text is searched for private words (see Privacy); if one is found, no picture is saved.
"""
from __future__ import annotations

import asyncio
import base64
import getpass
import json
import math
import os
import platform
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import aiohttp

VIEW = (1600, 900)
SCALE = 2.4                                              # 1600 x 2.4 = 3840 pixels
CLICKABLE = "button,a,summary,label,select,input,textarea,[role=tab],[role=button],[role=menuitem],[role=option]"
# How the app starts in the pictures: right column down to the bottom, no welcome window, no offer of the assistant
LOOK = {"nvai-studio-tall-side": "1", "nvai-welcome-dismissed": "1", "nvai-wizard-ask": "never"}

# Runs in every new page. Version numbers date a film and red lines under words disturb it.
# __find: an element by its visible text, first what can be clicked, first the exact words
FIND = r"""
addEventListener('DOMContentLoaded', () => {
  document.documentElement.setAttribute('spellcheck', 'false');
  document.head.append(Object.assign(document.createElement('style'), { textContent: '.brand-version { visibility: hidden }' }));
});
window.__find = (what, within) => {
  const root = within ? document.querySelector(within) : document;
  if (!root) return null;
  const shown = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== 'hidden'; };
  if (what.startsWith('css=')) return [...root.querySelectorAll(what.slice(4))].find(shown) || null;
  const text = e => (e.innerText || e.value || e.getAttribute('aria-label') || '').trim().replace(/\s+/g, ' ');
  const tests = [t => t === what, t => t.startsWith(what)];
  const clickable = [...root.querySelectorAll('CLICKABLE')].filter(shown);
  for (const test of tests) { const e = clickable.find(e => test(text(e))); if (e) return e; }
  const leaves = [...root.querySelectorAll('*')].filter(e => !e.children.length && shown(e));
  for (const test of tests) { const e = leaves.find(e => test(text(e))); if (e) return e; }
  return clickable.find(e => text(e).includes(what)) || null;
};""".replace("CLICKABLE", CLICKABLE)

# Which private words can be seen? Only texts that match are examined closely: inside the window, not scrolled away
LOOK_FOR = r"""
(patterns => {
  const tests = patterns.map(([name, source]) => [name, new RegExp(source, 'giu')]);
  const visible = (e, r) => {
    if (e.checkVisibility && !e.checkVisibility()) return null;   // inside a closed box, which still has a size
    let a = [Math.max(r.left, 0), Math.max(r.top, 0), Math.min(r.right, innerWidth), Math.min(r.bottom, innerHeight)];
    for (let p = e; p && p !== document.documentElement; p = p.parentElement) {
      const s = getComputedStyle(p);
      if (s.display === 'none' || +s.opacity === 0 || (p === e && s.visibility === 'hidden')) return null;
      if (s.overflowX !== 'visible' || s.overflowY !== 'visible') {
        const q = p.getBoundingClientRect();
        a = [Math.max(a[0], q.left), Math.max(a[1], q.top), Math.min(a[2], q.right), Math.min(a[3], q.bottom)];
      }
    }
    return a[2] - a[0] > 1 && a[3] - a[1] > 1 ? a : null;
  };
  const found = [];
  const check = (text, e, box) => {
    if (!text) return;
    for (const [name, re] of tests) {
      re.lastIndex = 0;
      const m = re.exec(text);
      if (!m) continue;
      const v = visible(e, box());
      if (v) found.push([name, m[0], Math.round((v[0] + v[2]) / 2), Math.round((v[1] + v[3]) / 2)]);
    }
  };
  const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n; (n = walk.nextNode());) {
    const e = n.parentElement;
    if (!e || /^(SCRIPT|STYLE|NOSCRIPT|OPTION|TEXTAREA)$/.test(e.tagName)) continue;
    check(n.data, e, () => { const r = document.createRange(); r.selectNodeContents(n); return r.getBoundingClientRect(); });
  }
  for (const e of document.querySelectorAll('input,textarea,select')) {
    if (e.type === 'password') continue;
    check(e.tagName === 'SELECT' ? (e.selectedOptions[0] || {}).textContent : (e.value || e.placeholder), e, () => e.getBoundingClientRect());
  }
  return found;
})(PATTERNS)"""


class PrivateText(SystemExit):
    pass


class Privacy:
    """The words that must never be in a picture: your name on this computer, its name, folders of your account, e-mail and home
    network addresses, access tokens, the names of LoRAs you added yourself, and everything listed under "private".
    Words under "allowed" may be shown, for example when your user name is an everyday word."""

    COMMON = {"admin", "administrator", "user", "users", "studio", "home", "owner", "public", "guest", "desktop", "windows"}

    def __init__(self, own: list[str] = (), loras: list[str] = (), allowed: list[str] = ()):
        letter = "A-Za-z0-9\u00c0-\u024f"

        def word(w: str) -> str:
            return f"(?<![{letter}])" + re.sub(r"([.*+?^${}()|\[\]\\/])", r"\\\1", w) + f"(?![{letter}])"

        free = self.COMMON | {a.lower() for a in allowed}
        names = {getpass.getuser(), Path.home().name}
        self.patterns = [("your name on this computer", word(n)) for n in sorted(names) if len(n) > 2 and n.lower() not in free]
        if len(platform.node()) > 2 and platform.node().lower() not in free:
            self.patterns.append(("the name of this computer", word(platform.node())))
        self.patterns += [
            # neutral stand-ins such as C:\\Users\\you may be shown
            ("a folder of your account", r"(?:[A-Za-z]:[\\/]+Users|[\\/](?:Users|home))[\\/]+(?!(?:you|name|username)(?![\w.-]))[^\\/\s]+"),
            # you@server.example.com is a stand-in, too
            ("an e-mail address", r"[\w.%+-]+@(?!(?:[\w-]+\.)*example\.(?:com|net|org)(?![\w-]|\.[\w-]))[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,}"),
            ("an address in your home network", r"\b(?:192\.168|10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b"),
            ("an access token", r"\b(?:hf_|sk-|gh[pousr]_)[A-Za-z0-9_\-]{12,}"),
        ]
        self.patterns += [("your own LoRA", word(n)) for n in sorted(set(loras)) if len(n) > 3 and n.lower() not in free]
        self.patterns += [("from your private list", word(n)) for n in own if n.strip()]

    def find(self, text: str) -> list[tuple[str, str]]:
        """Private words in a text (subtitles, file details): [(what it is, the text), …]"""
        return [(what, m[0]) for what, source in self.patterns for m in [re.search(source, text, re.I)] if m]


def find_browser() -> str:
    """Chrome or Edge, both work the same way here."""
    tried = [os.environ.get("TUTORIAL_BROWSER")]
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"), os.environ.get("LOCALAPPDATA")):
        if base:
            tried += [rf"{base}\Google\Chrome\Application\chrome.exe", rf"{base}\Microsoft\Edge\Application\msedge.exe"]
    tried += ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", *(shutil.which(n) for n in ("google-chrome", "chromium"))]
    for p in tried:
        if p and Path(p).exists():
            return str(p)
    raise SystemExit("Chrome or Edge not found. Name it in the environment variable TUTORIAL_BROWSER.")


class Recorder:
    """The browser. `async with Recorder(url, folder) as b:`"""

    def __init__(self, app, shots: Path, language: str = "en", privacy: Privacy | None = None, microphone: str | None = None):
        self.app, self.url = app, app.url + "/"          # b.app("/api/…"): the REST interface of the copy, to prepare something
        self.shots, self.language, self.project = Path(shots), language, None
        self.privacy, self.microphone = privacy or Privacy(), microphone
        self.count = 0
        self._id = 0

    # ---- start and end

    async def __aenter__(self) -> "Recorder":
        self.shots.mkdir(parents=True, exist_ok=True)
        self.profile = Path(tempfile.mkdtemp(prefix="nvai-tutorial-"))
        args = [find_browser(), "--headless=new", "--remote-debugging-port=0", f"--user-data-dir={self.profile}",
                f"--window-size={VIEW[0]},{VIEW[1]}", "--no-first-run", "--no-default-browser-check", "--hide-scrollbars",
                "--mute-audio", "--disable-gpu", "--force-color-profile=srgb", "--autoplay-policy=no-user-gesture-required",
                # nothing goes out: no accounts, no updates, no address but this computer
                "--disable-sync", "--disable-extensions", "--disable-background-networking", "--disable-component-update",
                "--metrics-recording-only", "--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1"]
        if self.microphone:                              # this file is heard instead of a microphone
            path = str(Path(self.microphone).resolve()).replace("\\", "/")
            args += ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream", f"--use-file-for-fake-audio-capture={path}"]
        self.browser = subprocess.Popen([*args, "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.http = aiohttp.ClientSession()
        try:
            port = await self._port()
            async with self.http.get(f"http://127.0.0.1:{port}/json") as r:
                page = next(p for p in await r.json(content_type=None) if p.get("type") == "page")
            self.ws = await self.http.ws_connect(page["webSocketDebuggerUrl"], max_msg_size=0)
            await self.send("Emulation.setDeviceMetricsOverride", width=VIEW[0], height=VIEW[1], deviceScaleFactor=SCALE, mobile=False)
            await self.send("Page.enable")
            await self.send("Page.addScriptToEvaluateOnNewDocument", source=FIND)
        except BaseException:
            await self.__aexit__()
            raise
        return self

    async def _port(self) -> int:
        file = self.profile / "DevToolsActivePort"
        for _ in range(150):
            if self.browser.poll() is not None:
                raise SystemExit("The browser closed right away.")
            try:
                return int(file.read_text().split()[0])
            except (OSError, ValueError, IndexError):
                await asyncio.sleep(0.1)
        raise SystemExit("The browser does not answer.")

    async def __aexit__(self, *error) -> None:
        try:
            await asyncio.wait_for(self.send("Browser.close"), 5)
        except Exception:  # noqa: BLE001 - it closes the line while answering
            pass
        await self.http.close()
        try:
            await asyncio.to_thread(self.browser.wait, 10)
        except subprocess.TimeoutExpired:
            self.browser.kill()
        for _ in range(20):                              # the profile stays locked for a moment
            shutil.rmtree(self.profile, ignore_errors=True)
            if not self.profile.exists():
                break
            await asyncio.sleep(0.25)

    async def send(self, method: str, **params):
        self._id += 1
        me = self._id
        await self.ws.send_json({"id": me, "method": method, "params": params})
        async for message in self.ws:
            if message.type != aiohttp.WSMsgType.TEXT:
                break
            m = json.loads(message.data)
            if m.get("method") == "Input.dragIntercepted":
                self._in_hand = m["params"]["data"]
            if m.get("id") == me:
                if "error" in m:
                    raise RuntimeError(f"{method}: {m['error'].get('message')}")
                return m.get("result", {})
        raise RuntimeError("The browser closed the line.")

    async def js(self, code: str):
        """Runs JavaScript in the page and returns its value."""
        r = await self.send("Runtime.evaluate", expression=code, awaitPromise=True, returnByValue=True)
        if r.get("exceptionDetails"):
            d = r["exceptionDetails"]
            raise RuntimeError((d.get("exception") or {}).get("description") or d.get("text"))
        return (r.get("result") or {}).get("value")

    # ---- the app

    async def _go(self) -> None:
        await self.send("Page.navigate", url=self.url)
        for _ in range(100):
            await asyncio.sleep(0.1)
            if await self.js("document.readyState === 'complete' && !!document.querySelector('#root > *')"):
                break
        await asyncio.sleep(0.6)

    async def open(self, tab: str = "Studio", project: str | None = None) -> None:
        """A fresh page with this tab and this Studio project. Start every part with it, so each one can be repeated alone."""
        if project:
            known = self.app("/api/studio/projects")
            self.project = next((p["id"] for p in known if p["name"] == project), None)
            if not self.project:
                raise SystemExit(f"The copy has no project {project!r}, only: {', '.join(p['name'] for p in known) or 'none'}")
        await self._go()
        look = {**LOOK, "nvai-lang": self.language, **({"nvai-studio-project": self.project} if self.project else {})}
        await self.js(f"Object.entries({json.dumps(look)}).forEach(([k, v]) => localStorage.setItem(k, v))")
        await self._go()
        await self.click(tab, wait=1.0)

    async def find(self, what: str, within: str | None = None, seconds: float = 8) -> list[float]:
        """x, y of the center, then x, y, width and height of an element: by its visible text, or "css=…". Something behind a
        fixed bar is scrolled to the middle; what still covers it afterwards is in self.covered, and click() refuses then."""
        end = time.time() + seconds
        while True:
            r = await self.js(f"(() => {{ const e = window.__find({json.dumps(what)}, {json.dumps(within)}); if (!e) return null;"
                              "const at = () => { const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2, r.x, r.y, r.width, r.height]; };"
                              "const over = () => { const [x, y] = at(), h = document.elementFromPoint(x, y); return h && h !== e && !e.contains(h) && !h.contains(e) ? h : null; };"
                              "e.scrollIntoView({block: 'nearest', inline: 'nearest', behavior: 'instant'});"
                              "if (over()) e.scrollIntoView({block: 'center', inline: 'nearest', behavior: 'instant'});"
                              "const h = over(); return [at(), h ? (h.innerText || h.className || h.tagName).toString().slice(0, 60) : null]; })()")
            if r:
                self.covered = r[1]
                return r[0]
            if time.time() > end:
                raise SystemExit(f"Not found in the app: {what!r}{f' inside {within}' if within else ''}")
            await asyncio.sleep(0.25)

    async def _at(self, target, within: str | None = None) -> list[float]:
        """A text, "css=…" or a point (x, y)."""
        self.covered = None
        return [*target, target[0], target[1], 0, 0] if isinstance(target, (tuple, list)) else await self.find(target, within)

    def _remember(self, name: str | None, at: list[float]) -> None:
        if name:
            file = self.shots / "spots.json"
            spots = json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}
            spots[name] = [round(v, 1) for v in at]
            file.write_text(json.dumps(spots, ensure_ascii=False, indent=1), encoding="utf-8")

    async def move(self, x: float, y: float, held: bool = False) -> None:
        await self.send("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y, button="left" if held else "none", buttons=int(held))

    async def hover(self, target, name: str | None = None, within: str | None = None, wait: float = 0.25) -> list[float]:
        """Points at something. name: remember the place for the composer."""
        at = await self._at(target, within)
        self._remember(name, at)
        await self.move(at[0], at[1])
        await asyncio.sleep(wait)
        return at

    async def click(self, target, name: str | None = None, within: str | None = None, right: bool = False, wait: float = 0.5) -> list[float]:
        at = await self.hover(target, name, within, 0.05)
        if self.covered:
            raise SystemExit(f"{target!r} is covered by {self.covered!r}: scroll or close that first, otherwise the click lands there")
        button, held = ("right", 2) if right else ("left", 1)
        for kind, buttons in (("mousePressed", held), ("mouseReleased", 0)):
            await self.send("Input.dispatchMouseEvent", type=kind, x=at[0], y=at[1], button=button, buttons=buttons, clickCount=1)
        await asyncio.sleep(wait)
        return at

    async def drag(self, start, end, shots: str | None = None, steps: int = 24, wait: float = 0.5) -> None:
        """Drags something, with a picture per step (shots="drag_{:03d}", composer: Drag("drag_{:03d}", steps, seconds))."""
        a, b = await self._at(start), await self._at(end)
        await self.move(a[0], a[1])
        if shots:
            await self.shot(shots.format(0))
        await self.send("Input.dispatchMouseEvent", type="mousePressed", x=a[0], y=a[1], button="left", buttons=1, clickCount=1)
        for i in range(1, steps + 1):
            await self.move(a[0] + (b[0] - a[0]) * i / steps, a[1] + (b[1] - a[1]) * i / steps, held=True)
            if shots:
                await self.shot(shots.format(i))
        await self.send("Input.dispatchMouseEvent", type="mouseReleased", x=b[0], y=b[1], button="left", buttons=0, clickCount=1)
        await asyncio.sleep(wait)

    async def carry(self, start, end, over: str | None = None, wait: float = 0.8) -> None:
        """The browser's own drag and drop, as from the media panel onto a track or into a box. over: a picture while the tile hangs above
        the target. The tile at the pointer is never part of a screenshot, the composer draws it (c.carry)."""
        a, b = await self._at(start), await self._at(end)
        self._in_hand = None
        await self.send("Input.setInterceptDrags", enabled=True)
        try:
            await self.move(a[0], a[1])
            await self.send("Input.dispatchMouseEvent", type="mousePressed", x=a[0], y=a[1], button="left", buttons=1, clickCount=1)
            for i in range(1, 12):                           # the browser takes it in hand after a few points
                await self.move(a[0] + 2 * i, a[1] + i, held=True)
                if self._in_hand:
                    break
            if not self._in_hand:
                raise SystemExit(f"{start!r} cannot be dragged")
            for i in range(1, 13):
                await self.send("Input.dispatchDragEvent", type="dragEnter" if i == 1 else "dragOver", data=self._in_hand,
                                x=a[0] + (b[0] - a[0]) * i / 12, y=a[1] + (b[1] - a[1]) * i / 12)
                await asyncio.sleep(0.03)
            if over:
                await asyncio.sleep(0.2)
                await self.shot(over)
            await self.send("Input.dispatchDragEvent", type="drop", data=self._in_hand, x=b[0], y=b[1])
            await self.send("Input.dispatchMouseEvent", type="mouseReleased", x=b[0], y=b[1], button="left", buttons=0, clickCount=1)
        finally:
            await self.send("Input.setInterceptDrags", enabled=False)
        await asyncio.sleep(wait)

    async def type(self, text: str, shots: str | None = None) -> int:
        """Types into the focused field, with a picture per letter (composer: Shots("type_{:03d}", 0, <letters>, fps)). Returns the letters."""
        if shots:
            await self.shot(shots.format(0))
        for i, letter in enumerate(text, 1):
            await self.send("Input.insertText", text=letter)
            if shots:
                await self.shot(shots.format(i))
        return len(text)

    async def key(self, name: str, ctrl: bool = False, shift: bool = False, wait: float = 0.2) -> None:
        """A key: "Enter", "Escape", "Delete", "ArrowRight", " ", "a" …"""
        codes = {"Enter": 13, "Escape": 27, "ArrowLeft": 37, "ArrowUp": 38, "ArrowRight": 39, "ArrowDown": 40, " ": 32, "Home": 36,
                 "End": 35, "Delete": 46, "Backspace": 8, "Tab": 9}
        a = {"key": name, "code": "Space" if name == " " else name if len(name) > 1 else f"Key{name.upper()}",
             "windowsVirtualKeyCode": codes.get(name, ord(name.upper()) if len(name) == 1 else 0), "modifiers": 2 * ctrl + 8 * shift}
        text = {"text": "\r"} if name == "Enter" else {"text": name} if len(name) == 1 and not ctrl else {}
        await self.send("Input.dispatchKeyEvent", type="keyDown", **a, **text)
        await self.send("Input.dispatchKeyEvent", type="keyUp", **a)
        await asyncio.sleep(wait)

    async def scroll(self, target: str, to: float, shots: str | None = None, steps: int = 14) -> None:
        """Scrolls an area ("css=.st-side") softly to this height in points, with a picture per step."""
        area = f"window.__find({json.dumps(target)})"
        now = await self.js(f"{area}.scrollTop")
        to = max(0, min(to, await self.js(f"{area}.scrollHeight - {area}.clientHeight")))
        for i in range(1, steps + 1):
            await self.js(f"({area}.scrollTop = {now + (to - now) * (0.5 - 0.5 * math.cos(math.pi * i / steps))}, 1)")
            await asyncio.sleep(0.05)
            if shots:
                await self.shot(shots.format(i))

    async def row(self, shots: str, count: int, step, part: tuple[float, float, float, float] | None = None) -> None:
        """A row of pictures with something done before each one: row("play_{:03d}", 48, lambda: b.key("ArrowRight", wait=0.05))."""
        for i in range(count):
            await step()
            await self.shot(shots.format(i), part)

    async def hide(self, target: str) -> None:
        """Makes something invisible without moving the rest."""
        await self.js(f"(e => e && (e.style.visibility = 'hidden'))(window.__find({json.dumps(target)}))")

    async def private(self) -> list[list]:
        """Private words in the page right now: [[what it is, the text, x, y], …]"""
        return await self.js(LOOK_FOR.replace("PATTERNS", json.dumps(self.privacy.patterns)))

    async def shot(self, name: str, part: tuple[float, float, float, float] | None = None) -> Path:
        """A picture of the page (part: only x, y, width, height), unless private words are visible."""
        if found := await self.private():
            lines = "\n".join(f"  {what}: {text!r} at {x}, {y}" for what, text, x, y in found[:8])
            raise PrivateText(f"No picture {name!r}, this must not be in it:\n{lines}\nClose or hide it: await b.hide(\"…\")")
        a = {"format": "jpeg", "quality": 93, "captureBeyondViewport": False}
        if part:
            a["clip"] = {"x": part[0], "y": part[1], "width": part[2], "height": part[3], "scale": 1}
        r = await self.send("Page.captureScreenshot", **a)
        file = self.shots / f"{name}.jpg"
        file.write_bytes(base64.b64decode(r["data"]))
        self.count += 1
        return file
