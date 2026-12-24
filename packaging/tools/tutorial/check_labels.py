"""Are all buttons in a guide called what the app calls them? Every bold text is compared with the texts of the interface; what
is left over is a renamed button or just an emphasized word.

    python check_labels.py docs/tutorials/scenes.md docs/de/tutorials/szenen.md

Pages below a folder "de" are compared with the German interface, all others with the English one.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[3] / "frontend" / "src"
PAIR = re.compile(r"""\bt\(\s*(['"`])((?:\\.|(?!\1).)*)\1\s*,\s*(['"`])((?:\\.|(?!\3).)*)\3""", re.S)


def labels() -> tuple[set[str], set[str]]:
    """The German and the English texts of the interface."""
    pairs = [m for f in SOURCE.rglob("*.ts*") for m in PAIR.findall(f.read_text(encoding="utf-8-sig"))]
    return {plain(p[1]) for p in pairs}, {plain(p[3]) for p in pairs}


def plain(s: str) -> str:
    """Without arrows and other signs around it, with … for every number and value that is filled in."""
    s = re.sub(r"\$\{[^}]*\}|\d+", "…", s.replace("\\'", "'").replace('\\"', '"'))
    return re.sub(r"^[^\w\"“„]+|[^\w\"”“?!)…]+$", "", s).strip()


def main(pages: list[str]) -> int:
    german, english = labels()
    unknown = 0
    for page in map(Path, pages):
        known = german if "de" in page.resolve().parent.parts else english
        text = re.sub(r"\s+", " ", page.read_text(encoding="utf-8"))
        for bold in dict.fromkeys(re.findall(r"\*\*(.+?)\*\*", text)):
            name = plain(bold)
            if name in known or not name or bold[-1] in ".:?!" or bold.startswith("["):
                continue
            close = [k for k in known if name.split(" …")[0] in k and len(k) < 90][:3]
            unknown += 1
            print(f"{page.name}: {bold!r} is not in the interface" + (f", but {close}" if close else ""))
    print(f"{unknown} to look at" if unknown else "All bold texts are in the interface.")
    return 1 if unknown else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:] or [__doc__]) if len(sys.argv) > 1 else __doc__)
