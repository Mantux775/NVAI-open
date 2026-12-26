"""Gesicht nachrechnen (seit 28.11.2026): Werkzeuge für den Auftrag face_fix. Läuft als eigenes Skript im ComfyUI-venv
(OpenCV aus opencv-python-headless < 5 mit Haar-Kaskaden, numpy, Pillow, PyAV); der Server-venv hat sie nicht.

    python face_tools.py detect <bild>
    python face_tools.py detect-all <bild>   (frontal und Profil, für Charakterblätter, seit 1.8.5)
    python face_tools.py prepare <bild> <gesicht-json> <ausschnitt.png> <weich.png>
    python face_tools.py composite <bild> <ergebnis> <ausschnitt.png> <gesicht-json> <ziel.png>
    python face_tools.py frame <video> <sekunden> <breite> <ziel.png>
    python face_tools.py video <video> <schlüsselbild.png> <schlüssel_neu.png> <gesichter-json> <breite> <ziel.mp4>
    python face_tools.py eyes <video> <zeiten-json>
    python face_tools.py stills <video> <ordner> <anzahl>   (Standbilder als Referenzbilder, seit 1.9.14)

Hintergrund: In 1344 × 768 hatte ein Gesicht ab den Knien rund 105 px,
ein Auge 10 px; das Videomodell rechnet in Einheiten von 32 × 32 px und verlor die Pupillen ab dem ersten Bild, jeder
Seed anders. Hier wird ein Bild mit FLUX 3 und dem Originalfoto neu gemalt (der Server macht den Modelllauf) und dann
in jedem Bild per ECC auf den laufenden Kopf gelegt, mit angeglichenem Licht. Mit „Keep the first image exactly“
übernahm FLUX das schon abweichende Gesicht; deshalb gehen die Gesichtszüge weichgezeichnet ins Modell (prepare), das
Gesicht kommt dann aus dem Foto. Alles ist auf Listen von Gesichtern gebaut, damit später mehrere getauscht werden
können; der Auftrag nimmt vorerst eins.
Ausgabe: eine JSON-Zeile.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

# Mit python -I fehlt der eigene Ordner in sys.path; outpaint_align.py liegt daneben.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import upright as up  # noqa: E402
from outpaint_align import measure, refine  # noqa: E402

SIDE = 1024          # Arbeitsgröße des Modells für den Kopfausschnitt
YUNET = Path(__file__).resolve().with_name("face_detection_yunet_2023mar.onnx")
# Höchstens so viel mittlerer Abstand der fünf Gesichtspunkte nach dem Ausrichten (in Pixeln des 1024er-Ausschnitts),
# sonst gilt die Ausrichtung an den Punkten als gescheitert
LANDMARK_MAX_ERR = 18.0
# Seit 8.12.2026: Eine Ausrichtung, die das Ergebnis stärker skaliert oder die Mitte weiter verschiebt, gilt als
# gescheitert (falsche Gesichtspunkte), siehe _align_landmarks
ALIGN_SCALE = (0.8, 1.25)
ALIGN_SHIFT = 0.15  # Anteil der Seite des Ausschnitts
# Seit 1.8.8: Wie gut das Gesicht des Schlüsselbilds im Bild noch passt (ECC). Gemessen: ruhiger Kopf 0,94–1,00, ein
# Mann, der den Kopf wegdreht, 0,74 bei 1,0 s und 0,48 bei 3 s -- dort verzerrte das eingesetzte frontale Gesicht. Ab
# FADE_FULL voll eingesetzt, bis FADE_ZERO weich ausgeblendet (dort bleibt das Original), über ±3 Bilder geglättet.
FADE_FULL, FADE_ZERO = 0.90, 0.78
CROP = 2.4           # Ausschnitt = 2,4 × Gesichtsbreite (Haar-Box), quadratisch

# OpenCV öffnet unter Windows keine Pfade mit Zeichen außerhalb von ASCII (gemessen 7.12.2026, OpenCV 4.14: imread,
# CascadeClassifier und FaceDetectorYN scheitern an „Tést – Jürgen“, VideoCapture/VideoWriter nicht). Studio-Projekte
# mit Umlaut oder Gedankenstrich im Namen und Benutzernamen wie „Jürgen“ brachen deshalb ab. Gelesen wird über Bytes.


def _imread(path: str | Path, flags: int = cv2.IMREAD_COLOR) -> np.ndarray | None:
    """Wie cv2.imread, auch für Pfade mit Umlauten und Sonderzeichen."""
    try:
        data = np.fromfile(str(path), dtype=np.uint8)
    except OSError:
        return None
    return cv2.imdecode(data, flags) if data.size else None


_CASCADES: dict[str, Any] = {}


def _cascade(name: str) -> Any:
    """Haar-Kaskade aus cv2.data, aus dem Speicher geladen (der Pfad liegt im Benutzerordner)."""
    if name not in _CASCADES:
        xml = (Path(cv2.data.haarcascades) / name).read_text(encoding="utf-8")
        fs = cv2.FileStorage(xml, cv2.FILE_STORAGE_READ | cv2.FILE_STORAGE_MEMORY)
        cas = cv2.CascadeClassifier()
        if not cas.read(fs.getFirstTopLevelNode()) or cas.empty():
            raise SystemExit(f"Kaskade nicht lesbar: {name}")
        _CASCADES[name] = cas
    return _CASCADES[name]


def _yunet(size: tuple[int, int], score: float, nms: float = 0.3, top_k: int = 5000) -> Any:
    """YuNet aus dem Puffer statt vom Pfad (Programmordner im Benutzerordner)."""
    return cv2.FaceDetectorYN.create("onnx", np.fromfile(str(YUNET), dtype=np.uint8), np.empty(0, np.uint8), size,
                                     score, nms, top_k)


def _confirmed_first(img: np.ndarray, faces: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Haar-Treffer gegen YuNet prüfen: bestätigte Kästen (Mitte eines YuNet-Gesichts im Kasten) zuerst, dann Gesichter,
    die nur YuNet fand (als Haar-artiger Kasten, "yunet": True), unbestätigte zuletzt. Findet YuNet nichts (kleine oder
    abgewandte Gesichter), bleibt die Haar-Reihenfolge.
    Seit 7.12.2026: In einem Ganzkörperbild (Kopf 200 px) fand die Haar-Kaskade den Kopf nicht, nur zwei Stellen an der
    Hose (Gewicht 4,0 und 2,8 statt um 56); „Gesicht nachrechnen“ setzte dort ein Kachelmuster aus Gesichtern ein.
    Kastenmaß gemessen an elf Köpfen, die beide fanden: gleiche Mitte (±4 px), Haar-Seite = 1,23 × YuNet-Breite bzw.
    0,90 × YuNet-Höhe (Mittel aus beiden)."""
    if not YUNET.exists():
        return faces
    h, w = img.shape[:2]
    try:
        _, found = _yunet((w, h), 0.6).detect(img)
    except cv2.error:
        return faces
    if found is None or not len(found):
        return faces
    boxes = [tuple(float(v) for v in r[:4]) + (float(r[-1]),) for r in found]

    def inside(f: dict[str, Any], b: tuple[float, ...]) -> bool:
        cx, cy = b[0] + b[2] / 2, b[1] + b[3] / 2
        return f["x"] <= cx <= f["x"] + f["w"] and f["y"] <= cy <= f["y"] + f["h"]

    good = [f for f in faces if any(inside(f, b) for b in boxes)]
    extra = []
    for bx, by, bw, bh, score in boxes:
        if any(inside(f, (bx, by, bw, bh)) for f in faces):
            continue
        side = (1.23 * bw + 0.90 * bh) / 2
        cx, cy = bx + bw / 2, by + bh / 2
        x, y = max(0, int(round(cx - side / 2))), max(0, int(round(cy - side / 2)))
        s = int(round(min(side, w - x, h - y)))
        extra.append({"x": x, "y": y, "w": s, "h": s, "score": round(score, 3), "yunet": True})
    extra.sort(key=lambda f: -f["score"])
    return good + extra + [f for f in faces if f not in good]


IMAGE_FACES_MAX_SIDE = 2560  # größere Bilder für YuNet verkleinern (Zeit), Werte in Originalpixeln
TINY_EYES = 25.0    # Augenabstand auf 1080 Zeilen, darunter zählt ein Gesicht erst nach dem zweiten Blick
TINY_SURE = 0.80    # Schwelle dafür, gemessen an 115 Fällen (26.12.2026): siehe _second_look


def _second_look(img: np.ndarray, r: Any, scale: float) -> float:
    """Ein winziges Gesicht noch einmal suchen, im vergrößerten Ausschnitt (vierfache Kastenbreite auf 320 px); gibt die
    Sicherheit des Treffers an derselben Stelle zurück, 0 ohne Treffer. Seit 26.12.2026: Schnee auf einem Busch (Kasten
    23 px, 0,78) gab am Startbild den Hinweis „ein kleines Nebengesicht“. An 115 winzigen Treffern aus fertigen Bildern:
    Mit 0,80 fielen 11 von 14 Fehlalarmen weg (Schnee, Locken, Blumen, Krüge, ein Stiefel), von 101 Gesichtern neun, alle
    unscharf auf Bildschirmen im Hintergrund oder unter Brille und Maske."""
    x, y, bw, bh = (float(v) / scale for v in r[:4])
    h, w = img.shape[:2]
    cx, cy, half = x + bw / 2, y + bh / 2, max(bw, bh) * 2
    x0, y0, x1, y1 = (int(round(v)) for v in (max(0, cx - half), max(0, cy - half), min(w, cx + half), min(h, cy + half)))
    part = img[y0:y1, x0:x1]
    if min(part.shape[:2]) < 8:
        return 0.0
    s = 320.0 / max(part.shape[:2])
    big = cv2.resize(part, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC)
    try:
        _, found = _yunet((big.shape[1], big.shape[0]), 0.3).detect(big)
    except cv2.error:
        return 1.0                      # kein zweiter Blick möglich: der erste gilt
    best = 0.0
    for q in found if found is not None else []:
        near = abs((q[0] + q[2] / 2) / s + x0 - cx) < bw * 0.6 and abs((q[1] + q[3] / 2) / s + y0 - cy) < bh * 0.6
        if near and 0.5 < q[2] / s / bw < 2:
            best = max(best, float(q[-1]))
    return best


def image_faces(path: str | Path, limit: int = 8) -> dict[str, Any]:
    """Gesichter eines Bildes für den Prüfschritt (seit 1.9.1): YuNet wie check() (Schwelle 0,7), je Gesicht Kasten
    und Augenabstand in Pixeln, dazu auf 1080 Zeilen umgerechnet wie bei Videos; größtes zuerst. Anlass: Startbilder
    mit 20–23 px Augenabstand gaben im Video defekte Augen, Nachrechnen machte sie schief (Music Clip, 9.12.2026).
    Ohne YuNet-Datei bleibt faces leer ("yunet": False)."""
    img = _imread(path)
    if img is None:
        raise ValueError(f"Bild nicht lesbar: {path}")
    h, w = img.shape[:2]
    out: dict[str, Any] = {"rows": int(h), "cols": int(w), "faces": []}
    if not YUNET.exists():
        return {**out, "yunet": False}
    scale = min(1.0, IMAGE_FACES_MAX_SIDE / max(h, w))
    small = img if scale >= 1.0 else cv2.resize(img, (max(1, round(w * scale)), max(1, round(h * scale))),
                                                interpolation=cv2.INTER_AREA)
    sh, sw = small.shape[:2]
    try:
        _, found = _yunet((sw, sh), 0.7).detect(small)
    except cv2.error:
        return {**out, "yunet": False}
    faces = []
    for r in found if found is not None else []:
        eyes = float(np.hypot(r[4] - r[6], r[5] - r[7])) / scale
        # Plausibel: Augenabstand 0,45–0,52 × Kastenbreite bei echten Gesichtern (acht FLUX-Bilder, 9.12.2026); eine
        # Explosion (0,07) und eine Faust (0,27) kamen bei Schwelle 0,5 als „Gesicht“ durch, bei 0,7 nicht mehr
        if not 0.3 <= eyes / max(float(r[2]) / scale, 1.0) <= 0.75:
            continue
        if eyes * 1080.0 / h < TINY_EYES and _second_look(img, r, scale) < TINY_SURE:
            continue
        faces.append({"x": int(round(r[0] / scale)), "y": int(round(r[1] / scale)), "w": int(round(r[2] / scale)),
                      "h": int(round(r[3] / scale)), "score": round(float(r[-1]), 3), "eyes": round(eyes, 1),
                      "eyes_1080": round(eyes * 1080.0 / h, 1)})
    faces.sort(key=lambda f: -f["w"] * f["h"])
    return {**out, "faces": faces[:limit]}


def detect(path: str | Path) -> list[dict[str, Any]]:
    """Frontale Gesichter, sicherste zuerst: [{x, y, w, h, score}]. Zwei Haar-Kaskaden; Gewicht der letzten Stufe
    statt Größe (große Kästen umfassten Helm und Schultern); von YuNet bestätigte Kästen vorn (_confirmed_first)."""
    img = _imread(path)
    if img is None:
        raise SystemExit(f"Bild nicht lesbar: {path}")
    return _confirmed_first(img, _faces(cv2.equalizeHist(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))))


def detect_all(path: str | Path) -> list[dict[str, Any]]:
    """Frontale Gesichter wie detect(), dazu Profile (Haar-Kaskade für Profile, auch auf dem gespiegelten Bild, die
    Kaskade kennt nur eine Blickrichtung), mit "kind" frontal/profile; seit 1.8.5 für Charakterblätter, deren
    Profilansicht detect() nicht fand. Was sich mit einem frontalen Kasten überschneidet, fällt weg."""
    img = _imread(path)
    if img is None:
        raise SystemExit(f"Bild nicht lesbar: {path}")
    gray = cv2.equalizeHist(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))
    faces = [{**f, "kind": "frontal"} for f in _confirmed_first(img, _faces(gray))]
    cas = _cascade("haarcascade_profileface.xml")
    min_side = max(24, min(gray.shape) // 40)
    width = gray.shape[1]
    found: list[dict[str, Any]] = []
    for flipped in (False, True):
        g = cv2.flip(gray, 1) if flipped else gray
        boxes, _, weights = cas.detectMultiScale3(g, scaleFactor=1.05, minNeighbors=3, minSize=(min_side, min_side),
                                                  outputRejectLevels=True)
        for (x, y, w, h), wt in zip(boxes, np.ravel(weights) if len(boxes) else []):
            x = width - x - w if flipped else x
            found.append({"x": int(x), "y": int(y), "w": int(w), "h": int(h), "score": round(float(wt), 3),
                          "kind": "profile"})
    found.sort(key=lambda f: -f["score"])
    for f in found:
        cx, cy = f["x"] + f["w"] / 2, f["y"] + f["h"] / 2
        if all(abs(cx - (k["x"] + k["w"] / 2)) > max(k["w"], f["w"]) * 0.5
               or abs(cy - (k["y"] + k["h"] / 2)) > max(k["h"], f["h"]) * 0.5 for k in faces):
            faces.append(f)
    return faces


def _faces(gray: np.ndarray) -> list[dict[str, Any]]:
    """Kern von detect() auf einem ausgeglichenen Graubild."""
    found: list[dict[str, Any]] = []
    for name in ("haarcascade_frontalface_alt2.xml", "haarcascade_frontalface_default.xml"):
        cas = _cascade(name)
        min_side = max(24, min(gray.shape) // 40)
        boxes, _, weights = cas.detectMultiScale3(gray, scaleFactor=1.05, minNeighbors=6,
                                                  minSize=(min_side, min_side), outputRejectLevels=True)
        for (x, y, w, h), wt in zip(boxes, np.ravel(weights) if len(boxes) else []):
            found.append({"x": int(x), "y": int(y), "w": int(w), "h": int(h), "score": round(float(wt), 3)})
        if found:
            break
    # sich überlappende Kästen zusammenfassen: der sicherste bleibt
    found.sort(key=lambda f: -f["score"])
    keep: list[dict[str, Any]] = []
    for f in found:
        cx, cy = f["x"] + f["w"] / 2, f["y"] + f["h"] / 2
        if all(abs(cx - (k["x"] + k["w"] / 2)) > k["w"] * 0.5 or abs(cy - (k["y"] + k["h"] / 2)) > k["h"] * 0.5
               for k in keep):
            keep.append(f)
    return keep


def _eye_pair(gray: np.ndarray, face: dict[str, Any]) -> tuple[float, float, float] | None:
    """Augenmitte (x, y) und Augenabstand im Gesicht `face`: Augen-Kaskade in den oberen 60 %, als Paar gilt, was
    etwa auf einer Höhe links und rechts der Gesichtsmitte liegt (Gesichtskästen allein maßen bei Mützen die
    Größe um 26 % falsch, der Augenabstand traf sie auf 4 %)."""
    x, y, w, h = face["x"], face["y"], face["w"], face["h"]
    roi = gray[y:y + int(h * 0.6), x:x + w]
    if roi.size == 0:
        return None
    cas = _cascade("haarcascade_eye.xml")
    side = max(8, int(w * 0.12))
    found = cas.detectMultiScale(roi, scaleFactor=1.05, minNeighbors=5, minSize=(side, side),
                                 maxSize=(int(w * 0.4), int(w * 0.4)))
    pts = sorted((x + ex + ew / 2, y + ey + eh / 2) for ex, ey, ew, eh in found)
    mid, best = x + w / 2, None
    for i in range(len(pts)):
        for j in range(i + 1, len(pts)):
            a, b = pts[i], pts[j]
            d = b[0] - a[0]
            if 0.25 * w <= d <= 0.65 * w and abs(b[1] - a[1]) < 0.25 * d and a[0] < mid < b[0]:
                off = abs((a[0] + b[0]) / 2 - mid)
                if best is None or off < best[0]:
                    best = (off, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, d))
    return best[1] if best else None


def eyes(video: str, times: list[float]) -> dict[str, Any]:
    """Augen je Zeitpunkt (Sekunden Medienzeit) für „Köpfe in der Überblendung angleichen“: je Zeit das Bild, das dort
    beginnt, das Gesicht nahe dem vorigen (anfangs das sicherste), darin Augenmitte und -abstand. Koordinaten in
    Pixeln des Videos. {width, height, fps, frames: [{t, face, eyes: [x, y, abstand] | null}]}."""
    import av
    import upright as up
    want = sorted(float(v) for v in times)
    frames: list[dict[str, Any]] = []
    last = None
    with av.open(video) as c:
        st = c.streams.video[0]
        fps = float(st.average_rate or 24)
        width, height = up.size(video)
        i = 0
        for fr in c.decode(video=0):
            if i >= len(want):
                break
            ft = float(fr.time or 0.0)
            while i < len(want) and ft >= want[i] - 0.5 / fps:
                gray = cv2.equalizeHist(cv2.cvtColor(_upright(fr), cv2.COLOR_BGR2GRAY))
                # Vorrang: Gesichter mit Augenpaar; anfangs das größte (die sicherste Haar-Erkennung war im
                # Test-Clip ein Licht im Hintergrund, 89 statt 229 px), danach das dem vorigen nächste
                cands = [(f, _eye_pair(gray, f)) for f in _faces(gray)]
                pool = [c for c in cands if c[1]] or cands
                if last is None:
                    pool.sort(key=lambda c: -c[0]["w"])
                else:
                    pool.sort(key=lambda c: abs(c[0]["x"] + c[0]["w"] / 2 - last[0])
                              + abs(c[0]["y"] + c[0]["h"] / 2 - last[1]))
                face, pair = pool[0] if pool else (None, None)
                if face:
                    last = (face["x"] + face["w"] / 2, face["y"] + face["h"] / 2)
                frames.append({"t": want[i], "face": face, "eyes": [round(v, 2) for v in pair] if pair else None})
                i += 1
    return {"width": width, "height": height, "fps": fps, "frames": frames}


def crop_box(face: dict[str, Any], size: tuple[int, int]) -> tuple[int, int, int]:
    W, H = size
    side = min(min(W, H), int(round(max(face["w"], face["h"]) * CROP)))
    cx, cy = face["x"] + face["w"] / 2, face["y"] + face["h"] * 0.55
    x0 = max(0, min(W - side, int(round(cx - side / 2))))
    y0 = max(0, min(H - side, int(round(cy - side / 2))))
    return x0, y0, side


def prepare(image: str, face: dict[str, Any], crop_out: str, soft_out: str) -> dict[str, Any]:
    """Kopfausschnitt auf SIDE vergrößert, dazu eine Fassung mit weichgezeichneten Gesichtszügen fürs Modell."""
    orig = Image.open(image).convert("RGB")
    x0, y0, side = crop_box(face, orig.size)
    crop = orig.crop((x0, y0, x0 + side, y0 + side)).resize((SIDE, SIDE), Image.LANCZOS)
    crop.save(crop_out)
    sc = SIDE / side
    cx, cy = (face["x"] + face["w"] / 2 - x0) * sc, (face["y"] + face["h"] / 2 - y0) * sc
    rx, ry = face["w"] * 0.36 * sc, face["h"] * 0.42 * sc
    mask = Image.new("L", (SIDE, SIDE), 0)
    ImageDraw.Draw(mask).ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(face["w"] * 0.08 * sc))
    Image.composite(crop.filter(ImageFilter.GaussianBlur(face["w"] * 0.10 * sc)), crop, mask).save(soft_out)
    return {"box": [x0, y0, side]}


def _landmarks(img: Image.Image) -> np.ndarray | None:
    """Augen, Nasenspitze und Mundwinkel des Hauptgesichts (YuNet), oder None. Hauptgesicht: das größte unter den
    sicheren (Wert ab 80 % des besten). Seit 8.12.2026, vorher einfach das größte: Bei einem Mann mit Irokesenschnitt
    und Kriegsbemalung fand YuNet im Ausschnitt dazu ein falsches, größeres Gesicht vom Haarkamm bis zum Mund (Wert
    0,61 gegen 0,91); die Ausrichtung verschob das gute FLUX-Ergebnis um 220 px, im Bild stand ein doppelter Hals."""
    if not YUNET.exists():
        return None
    arr = cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR)
    h, w = arr.shape[:2]
    det = _yunet((w, h), 0.5)
    _, faces = det.detect(arr)
    if faces is None or not len(faces):
        return None
    best = max(float(f[-1]) for f in faces)
    sure = [f for f in faces if float(f[-1]) >= 0.8 * best]
    return np.asarray(max(sure, key=lambda r: r[2] * r[3])[4:14], np.float32).reshape(5, 2)


def _align_landmarks(res: Image.Image, crop: Image.Image) -> tuple[Image.Image, dict[str, Any]] | None:
    """Ergebnis per Ähnlichkeitstransformation (Verschieben, Drehen, Skalieren) so legen, dass seine Gesichtspunkte
    auf denen des Ausschnitts sitzen. Seit 1.8.8: Die Korrelation über den ganzen Ausschnitt verlor den Kopf, wenn FLUX
    Haare und Hintergrund anders malte (Frau am Hafen, Gesicht 90 px: Übereinstimmung 0,51, Versatz -70 px, doppelte
    Augen)."""
    lr, lc = _landmarks(res), _landmarks(crop)
    if lr is None or lc is None:
        return None
    m, _ = cv2.estimateAffinePartial2D(lr, lc, method=cv2.LMEDS)
    if m is None:
        return None
    err = float(np.linalg.norm((lr @ m[:, :2].T + m[:, 2]) - lc, axis=1).mean())
    scale = float(np.hypot(m[0, 0], m[0, 1]))
    # Das Modell soll Lage und Größe des Kopfes halten (gemessen 1,03-1,04 und 12-35 px Versatz der Bildmitte); weit
    # darüber hinaus waren die Gesichtspunkte falsch (8.12.2026: 1,21 und 218 px bei Fehler 17,5 unter der Grenze 18),
    # dann lieber die Korrelation um die unverschobene Lage
    c = np.array([SIDE / 2, SIDE / 2])
    shift = float(np.linalg.norm(m[:, :2] @ c + m[:, 2] - c))
    if err > LANDMARK_MAX_ERR or not ALIGN_SCALE[0] <= scale <= ALIGN_SCALE[1] or shift > ALIGN_SHIFT * SIDE:
        return None
    warped = cv2.warpAffine(np.asarray(res), m, (SIDE, SIDE), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT)
    return Image.fromarray(warped), {"method": "landmarks", "scale": round(scale, 4), "dx": round(float(m[0, 2]), 1),
                                     "dy": round(float(m[1, 2]), 1), "landmark_err": round(err, 2)}


def composite(image: str, result: str, crop_path: str, face: dict[str, Any], out: str) -> dict[str, Any]:
    """Ergebnis des Modells am unveränderten Ausschnitt ausrichten und mit weicher Ellipse einsetzen; außerhalb bleibt
    jedes Pixel. Ausgerichtet wird an den Gesichtspunkten, die Korrelation über den Ausschnitt ist der Rückfall."""
    orig = Image.open(image).convert("RGB")
    x0, y0, side = crop_box(face, orig.size)
    crop = Image.open(crop_path).convert("RGB")
    res = Image.open(result).convert("RGB").resize((SIDE, SIDE), Image.LANCZOS)
    by_points = _align_landmarks(res, crop)
    if by_points is not None:
        aligned, info = by_points
    else:
        s, px, py, v = measure(res, crop, 0, 0)
        s, px, py, v = refine(res, crop, s, px, py)
        aligned = res.transform((SIDE, SIDE), Image.AFFINE, (s, 0, px, 0, s, py), resample=Image.BICUBIC)
        info = {"method": "ncc", "scale": round(float(s), 4), "dx": round(float(px), 1), "dy": round(float(py), 1),
                "ncc": round(float(v), 4)}
    small = aligned.resize((side, side), Image.LANCZOS)
    cx, cy = face["x"] + face["w"] / 2 - x0, face["y"] + face["h"] * 0.62 - y0
    rx, ry = face["w"] * 0.62, face["h"] * 0.80
    mask = Image.new("L", (side, side), 0)
    ImageDraw.Draw(mask).ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(max(2.0, face["w"] * 0.07)))
    region = orig.crop((x0, y0, x0 + side, y0 + side))
    orig.paste(Image.composite(small, region, mask), (x0, y0))
    orig.save(out)
    return info


# Kleine Gesichter (seit 1.9.5, unter 30 px Augenabstand): Statt des Kopfausschnitts (2,4 × Gesichtsbreite, auf 1024 px
# gut zwölffach vergrößert, das Ergebnis saß schief) die ganze Person mit Umfeld, auf rund 1,3 MP. Gemessen am
# Musikvideo (Fahrer hinter der Scheibe, 14 px Augenabstand): Ausschnitt ×4 mit FLUX 3 und dem Foto als zweiter
# Referenz, zurückgesetzt nur um die Person, 2 von 2 sauber und erkennbar.
PERSON_W, PERSON_UP, PERSON_DOWN = 7.0, 1.2, 4.5   # Breite, Raum über und unter dem Gesicht, in Gesichtsgrößen
PERSON_PIXELS = 1_300_000


def person_box(face: dict[str, Any], size: tuple[int, int]) -> tuple[int, int, int, int]:
    W, H = size
    fw, fh = face["w"], face["h"]
    w = min(W, int(round(fw * PERSON_W)))
    h = min(H, int(round(fh * (PERSON_UP + 1.0 + PERSON_DOWN))))
    x0 = max(0, min(W - w, int(round(face["x"] + fw / 2 - w / 2))))
    y0 = max(0, min(H - h, int(round(face["y"] - fh * PERSON_UP))))
    return x0, y0, w, h


def prepare_person(image: str, face: dict[str, Any], crop_out: str) -> dict[str, Any]:
    """Ausschnitt um die Person, auf rund PERSON_PIXELS vergrößert (Kanten Vielfache von 16), ohne Weichzeichnen: Bei so
    kleinen Gesichtern steckt in den Zügen ohnehin nichts, das Modell soll Haltung und Umfeld sehen."""
    orig = Image.open(image).convert("RGB")
    x0, y0, w, h = person_box(face, orig.size)
    k = (PERSON_PIXELS / max(w * h, 1)) ** 0.5
    tw, th = max(256, int(round(w * k / 16)) * 16), max(256, int(round(h * k / 16)) * 16)
    orig.crop((x0, y0, x0 + w, y0 + h)).resize((tw, th), Image.LANCZOS).save(crop_out)
    return {"box": [x0, y0, w, h], "work": [tw, th]}


def composite_person(image: str, result: str, crop_path: str, face: dict[str, Any], out: str) -> dict[str, Any]:
    """Ergebnis am Ausschnitt ausrichten (Korrelation, Maßstab und Versatz) und nur Kopf und Schultern weich einsetzen;
    außerhalb bleibt jedes Pixel."""
    orig = Image.open(image).convert("RGB")
    x0, y0, w, h = person_box(face, orig.size)
    crop = Image.open(crop_path).convert("RGB")
    res = Image.open(result).convert("RGB").resize(crop.size, Image.LANCZOS)
    # Ausgerichtet über den ganzen Ausschnitt (Korrelation): FLUX malt hier auch Umfeld neu (Scheibe, Lenkrad, Sitz), das
    # muss deckungsgleich bleiben. An den Gesichtspunkten ausgerichtet (1.9.5-Test, Maßstab 0,82 und 119 px) standen
    # Rahmen und Lenkrad doppelt im Bild
    s, px, py, v = measure(res, crop, 0, 0)
    s, px, py, v = refine(res, crop, s, px, py)
    aligned = res.transform(crop.size, Image.AFFINE, (s, 0, px, 0, s, py), resample=Image.BICUBIC)
    info = {"method": "person", "align": "ncc", "scale": round(float(s), 4), "dx": round(float(px), 1),
            "dy": round(float(py), 1), "ncc": round(float(v), 4)}
    small = aligned.resize((w, h), Image.LANCZOS)
    fw, fh = face["w"], face["h"]
    # Kopf und Schultern, nach oben nur bis knapp über die Stirn: Mit 0,7 Gesichtshöhen darüber (1.9.5-Test) lagen Haare
    # und Brille des größer gemalten Kopfes über Scheibenrahmen und Dach; was darüber liegt, bleibt vom Original
    cx, cy = face["x"] + fw / 2 - x0, face["y"] + fh * 1.0 - y0
    rx, ry = fw * 1.4, fh * 1.3
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(max(1.5, fw * 0.12)))
    region = orig.crop((x0, y0, x0 + w, y0 + h))
    orig.paste(Image.composite(small, region, mask), (x0, y0))
    orig.save(out)
    return {**info, "box": [x0, y0, w, h]}


def _size(w: int, h: int, width: int) -> tuple[int, int]:
    """Arbeitsbreite: kleinere Videos auf `width` vergrößern (Lanczos; das Gesicht bekommt mehr Pixel), größere bleiben."""
    if width and w < width:
        return width, int(round(h * width / w / 2)) * 2
    return w, h


def frame(video: str, seconds: float, width: int, out: str) -> dict[str, Any]:
    import av
    with av.open(video) as c:
        st = c.streams.video[0]
        fps, zero = float(st.average_rate or 24), up.start(c)
        pick, n = None, 0
        for fr in c.decode(video=0):
            pick = fr
            if fr.time is not None and fr.time - zero >= seconds - 0.5 / fps:
                break
            n += 1
        if pick is None:
            raise SystemExit("Video ohne Bild")
        img = Image.fromarray(cv2.cvtColor(_upright(pick), cv2.COLOR_BGR2RGB))
        W, H = _size(img.width, img.height, width)
        if (W, H) != img.size:
            img = img.resize((W, H), Image.LANCZOS)
        img.save(out)
        return {"frame": n, "time": pick.time, "width": W, "height": H, "fps": fps}


def video(src: str, key_png: str, key_fixed_png: str, faces: list[dict[str, Any]], width: int, out: str) -> dict[str, Any]:
    """Jedes Gesicht des Schlüsselbilds (Liste, vorerst eins) per ECC über alle Bilder verfolgen und die nachgerechnete
    Fassung mit derselben affinen Abbildung einsetzen; Licht über den Lab-Mittelwert (wie hat sich das Originalgesicht
    gegenüber dem Schlüsselbild verändert); weicher Rand. Ton bleibt (neu kodiert als AAC)."""
    import av
    import video_color as vc
    key = _imread(key_png)
    fixed = _imread(key_fixed_png)
    if key is None or fixed is None or key.shape != fixed.shape:
        raise SystemExit("Schlüsselbild fehlt oder hat eine andere Größe")
    H, W = key.shape[:2]
    tracks = []
    for f in faces:
        fx, fy, fw, fh = f["x"], f["y"], f["w"], f["h"]
        t0 = (fx + int(fw * 0.15), fy + int(fh * 0.12), fx + int(fw * 0.85), fy + int(fh * 0.92))
        p0 = (max(0, fx - int(fw * 0.35)), max(0, fy - int(fh * 0.35)),
              min(W, fx + fw + int(fw * 0.35)), min(H, fy + fh + int(fh * 0.35)))
        mask = np.zeros((p0[3] - p0[1], p0[2] - p0[0]), np.float32)
        cv2.ellipse(mask, (fx + fw // 2 - p0[0], fy + fh // 2 - p0[1]), (int(fw * 0.31), int(fh * 0.40)), 0, 0, 360,
                    1.0, -1)
        mask = cv2.GaussianBlur(mask, (0, 0), max(1.0, fw * 0.07))
        tracks.append({
            "tmpl": cv2.cvtColor(key, cv2.COLOR_BGR2GRAY)[t0[1]:t0[3], t0[0]:t0[2]].astype(np.float32),
            "fix": fixed[p0[1]:p0[3], p0[0]:p0[2]].astype(np.float32),
            "key": key[p0[1]:p0[3], p0[0]:p0[2]].astype(np.float32), "mask": mask,
            "d": np.array([p0[0] - t0[0], p0[1] - t0[1]], np.float64), "t0": t0, "face": f,
            "start": np.array([[1, 0, t0[0]], [0, 1, t0[1]]], np.float32)})

    def color_frames():
        """Zweiter Durchgang: Farbbilder einzeln (bei 15 s in 1080p sonst über 2 GB im Speicher)."""
        with av.open(src) as cc:
            for fr in cc.decode(video=0):
                arr = _upright(fr)
                if arr.shape[1] != W or arr.shape[0] != H:
                    arr = cv2.resize(arr, (W, H), interpolation=cv2.INTER_LANCZOS4)
                yield arr

    # Erster Durchgang: nur Graustufen für die Verfolgung und eine kleine Fassung zum Finden des Schlüsselbilds
    grays: list[np.ndarray] = []
    diffs: list[float] = []
    key_small = cv2.resize(key, (160, 90)).astype(np.float32)
    audio: list[Any] = []
    with av.open(src) as c:
        vst = c.streams.video[0]
        fps = vst.average_rate or 24
        has_audio = bool(c.streams.audio)
    for arr in color_frames():
        grays.append(cv2.cvtColor(arr, cv2.COLOR_BGR2GRAY))
        diffs.append(float(np.abs(cv2.resize(arr, (160, 90)).astype(np.float32) - key_small).mean()))
    if has_audio:
        with av.open(src) as c:
            audio = list(c.decode(audio=0))
    crit = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 80, 1e-5)
    # Schlüsselbild im Video finden (das ähnlichste Bild), von dort vor- und rückwärts verfolgen
    ki = int(np.argmin(diffs))
    misses = 0
    for tr in tracks:
        warps: list[np.ndarray | None] = [None] * len(grays)

        ccs = [0.0] * len(grays)

        def track(i: int, init: np.ndarray) -> np.ndarray:
            nonlocal misses
            g = grays[i].astype(np.float32)
            try:
                cc, w = cv2.findTransformECC(tr["tmpl"], g, init.copy(), cv2.MOTION_AFFINE, crit, None, 5)
                ccs[i] = float(cc)
                if cc > 0.6:
                    return w
            except cv2.error:
                pass
            misses += 1
            return init

        warps[ki] = track(ki, tr["start"])
        for i in range(ki + 1, len(grays)):
            warps[i] = track(i, warps[i - 1])
        for i in range(ki - 1, -1, -1):
            warps[i] = track(i, warps[i + 1])
        tr["warps"] = warps
        raw = np.clip((np.array(ccs) - FADE_ZERO) / (FADE_FULL - FADE_ZERO), 0.0, 1.0)
        kernel = np.ones(7) / 7.0
        tr["weight"] = np.convolve(np.pad(raw, 3, mode="edge"), kernel, mode="valid")
        tr["faded"] = int((tr["weight"] < 0.5).sum())
    n_frames = len(grays)
    grays.clear()

    out_c = av.open(out, "w", options={"movflags": "+faststart"})
    vs = out_c.add_stream("libx264", rate=fps)
    vs.width, vs.height, vs.pix_fmt = W, H, "yuv420p"
    vs.options = {"crf": "12", "preset": "medium"}
    yuv = vc.Yuv709(vs)
    # Tonspur vor dem ersten Paket anlegen (danach lehnt der Container neue Spuren ab)
    ast = out_c.add_stream("aac", rate=audio[0].sample_rate) if audio else None
    ones = None
    for i, f in enumerate(color_frames()):
        if i >= n_frames:
            break
        o = f.astype(np.float32)
        for tr in tracks:
            w = tr["warps"][i]
            a, b = w[:, :2].astype(np.float64), w[:, 2].astype(np.float64)
            pw = np.hstack([a, (a @ tr["d"] + b)[:, None]]).astype(np.float32)
            wf = cv2.warpAffine(tr["fix"], pw, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
            wk = cv2.warpAffine(tr["key"], pw, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
            m = cv2.warpAffine(tr["mask"], pw, (W, H), flags=cv2.INTER_LINEAR)
            if ones is None or ones.shape != tr["mask"].shape:
                ones = np.ones_like(tr["mask"])
            m *= cv2.warpAffine(ones, pw, (W, H), flags=cv2.INTER_NEAREST)
            sel = m > 0.5
            m *= float(tr["weight"][i])
            if sel.any():
                lab_f = cv2.cvtColor(np.clip(o, 0, 255).astype(np.uint8), cv2.COLOR_BGR2LAB).astype(np.float32)
                lab_k = cv2.cvtColor(np.clip(wk, 0, 255).astype(np.uint8), cv2.COLOR_BGR2LAB).astype(np.float32)
                lab_x = cv2.cvtColor(np.clip(wf, 0, 255).astype(np.uint8), cv2.COLOR_BGR2LAB).astype(np.float32)
                lab_x += lab_f[sel].mean(axis=0) - lab_k[sel].mean(axis=0)
                wf = cv2.cvtColor(np.clip(lab_x, 0, 255).astype(np.uint8), cv2.COLOR_LAB2BGR).astype(np.float32)
            o = o * (1 - m[..., None]) + wf * m[..., None]
        vf = av.VideoFrame.from_ndarray(np.clip(o + 0.5, 0, 255).astype(np.uint8), format="bgr24")
        for pkt in vs.encode(yuv(vf)):
            out_c.mux(pkt)
    for pkt in vs.encode():
        out_c.mux(pkt)
    if ast is not None:
        vc.mux_audio(out_c, ast, audio, audio[0].sample_rate)
    out_c.close()
    return {"frames": n_frames, "width": W, "height": H, "fps": float(fps), "key_frame": ki,
            "faces": len(tracks), "track_misses": misses, "faded_frames": sum(tr["faded"] for tr in tracks)}


CHECK_WIDTH = 480      # Breite fürs Messen der Bewegung; Werte in px/Bild bei dieser Breite
CHECK_FACE_EVERY = 0.5  # Sekunden zwischen zwei Gesichtsmessungen
CHECK_TOP_MOVES = 1.2   # px/Bild: Bewegt sich das stärkste Prozent der Bildpunkte so stark, ist der Bildwechsel nicht starr (kleines
                        # Motiv; in zwei wirklich stehenden Fahrzeug-Clips lagen 90 % der starren Wechsel unter 1,1)


def check(video: str) -> dict[str, Any]:
    """Prüfung eines Video-Takes vor der Auswahl (seit 1.9.0; Music Clip 9.12.2026: 10 von 13 Mängeln, die der Nutzer
    notierte, waren an Standbildern nicht zu sehen: stehende Fahrzeuge, Rückwärtsfahrt, eingefrorene Bilder, zu kleine
    Gesichter). Ein Durchlauf:
    - Bewegung: optischer Fluss (Farnebäck) auf CHECK_WIDTH, Mitte (mittlere Hälfte, meist das Motiv) und Rand
      (Hintergrund) getrennt, je Drittel; rim_dx/rim_dy = mittlere Richtung des Rands (+ = nach rechts/unten);
      frozen = Anteil der Bildwechsel ohne Bewegung (ganzes Bild unter 0,05 px, auch kein kleines Motiv); start_still_s = wie lange das Bild am
      Anfang steht, bis die Bewegung des ganzen Bilds zum ersten Mal 40 % ihres Medians erreicht (mindestens 0,25 px;
      seit 1.9.1: LTX-2.5 braucht nach dem Startbild bis 1,2 s, im Drittelmittel ging das unter).
      top, top_thirds, top_start_s (seit 1.12.1) = dasselbe für das stärkste Prozent der Bildpunkte: Ein kleines Motiv vor
      ruhigem Hintergrund geht im Mittel des Bilds unter, hier nicht.
    - Gesichter alle CHECK_FACE_EVERY s mit YuNet: Augenabstand des größten Gesichts, umgerechnet auf 1080 Zeilen.
    Die Bewertung (Schwellen, Hinweise) macht der Server (studio.take_check_flags)."""
    import av
    import upright as up
    mids: list[float] = []
    rims: list[float] = []
    rim_dx: list[float] = []
    rim_dy: list[float] = []
    frozen = 0
    alls: list[float] = []
    tops: list[float] = []
    eyes_px: list[float] = []
    sure = 0.0  # höchste Sicherheit über alle Messungen (seit 1.12.1): Räder und Blumen kommen nie über 0,82
    samples = 0
    prev = None
    detector = None
    with av.open(video) as c:
        st = c.streams.video[0]
        fps = float(st.average_rate or 24)
        width, height = up.size(video)
        small_h = max(2, int(round(height * CHECK_WIDTH / width)))
        box = np.zeros((small_h, CHECK_WIDTH), bool)
        box[small_h // 4: 3 * small_h // 4, CHECK_WIDTH // 4: 3 * CHECK_WIDTH // 4] = True
        step = max(1, int(round(fps * CHECK_FACE_EVERY)))
        for i, fr in enumerate(c.decode(video=0)):
            bgr = _upright(fr)
            gray = cv2.resize(cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY), (CHECK_WIDTH, small_h),
                              interpolation=cv2.INTER_AREA)
            if prev is not None:
                flow = cv2.calcOpticalFlowFarneback(prev, gray, None, 0.5, 3, 15, 3, 5, 1.2, 0)
                mag = np.linalg.norm(flow, axis=2)
                mids.append(float(mag[box].mean()))
                rims.append(float(mag[~box].mean()))
                rim_dx.append(float(flow[..., 0][~box].mean()))
                rim_dy.append(float(flow[..., 1][~box].mean()))
                alls.append(float(mag.mean()))
                tops.append(float(np.percentile(mag, 99)))
                frozen += alls[-1] < 0.05 and tops[-1] < CHECK_TOP_MOVES
            prev = gray
            if i % step == 0 and YUNET.exists():
                samples += 1
                h, w = bgr.shape[:2]
                if detector is None:
                    detector = _yunet((w, h), 0.7)
                try:
                    _, found = detector.detect(bgr)
                except cv2.error:
                    found = None
                if found is not None and len(found):
                    best = max(found, key=lambda r: r[2] * r[3])
                    eyes_px.append(float(np.hypot(best[4] - best[6], best[5] - best[7])) * 1080.0 / h)
                    sure = max(sure, float(best[-1]))
    n = len(rims)
    if not n:
        raise SystemExit("Video ohne Bildwechsel")

    def thirds(values: list[float]) -> list[float]:
        k = max(1, n // 3)
        parts = [values[:k], values[k:n - k] or values[:k], values[n - k:]]
        return [round(float(np.mean(v)), 3) for v in parts]

    level = max(0.25, 0.4 * float(np.median(alls)))
    start_still = next((i for i, v in enumerate(alls) if v >= level), n)
    top_level = max(0.6, 0.4 * float(np.median(tops)))
    top_start = next((i for i, v in enumerate(tops) if v >= top_level), n)
    faces = {"samples": samples, "found": len(eyes_px)}
    if eyes_px:
        faces.update({"eyes_median": round(float(np.median(eyes_px)), 1), "eyes_min": round(min(eyes_px), 1),
                      "eyes_max": round(max(eyes_px), 1), "score": round(sure, 3)})
    return {"version": 3, "width": width, "height": height, "fps": fps, "frames": n + 1,
            "motion": {"mid": round(float(np.mean(mids)), 3), "rim": round(float(np.mean(rims)), 3),
                       "rim_dx": round(float(np.mean(rim_dx)), 3), "rim_dy": round(float(np.mean(rim_dy)), 3),
                       "mid_thirds": thirds(mids), "rim_thirds": thirds(rims), "frozen": round(frozen / n, 3),
                       "start_still_s": round(start_still / fps, 2), "top": round(float(np.mean(tops)), 3),
                       "top_thirds": thirds(tops), "top_start_s": round(top_start / fps, 2)},
            "faces": faces}


STILLS_LOOK = 160         # höchstens so viele Bilder eines Videos ansehen, gleichmäßig verteilt
STILLS_SCAN_S = 300.0     # längere Videos nur bis hier durchsehen
STILLS_WORK = 960         # längere Seite für YuNet und die Schärfe
STILLS_MAX_SHORT = 2048   # gespeichert höchstens so groß (kurze Seite); mehr nimmt MiniMax H3 auch mit "max" nicht
STILLS_MIN_EYES = 12.0    # Augenabstand in Pixeln des Videos, darunter taugt ein Gesicht nicht als Vorlage
STILLS_FRONTAL = 0.12     # |Nase − Augenmitte| / Augenabstand, darunter gilt ein Gesicht als frontal
STILLS_OPEN_EYES = 25.0   # erst ab diesem Augenabstand (Arbeitsgröße) findet die Augen-Kaskade offene Augen sicher


def _upright(fr: Any) -> np.ndarray:
    """Ein Bild des Videos in BGR, aufrecht: Handyvideos tragen die Drehung nur als Anzeigematrix (upright.py)."""
    import upright as up
    img = fr.to_ndarray(format="bgr24")
    k = up.turns(fr)
    return np.ascontiguousarray(np.rot90(img, k)) if k else img


def stills(video: str, out_dir: str, count: int) -> dict[str, Any]:
    """Standbilder eines Videos als Referenzbilder (seit 1.9.14). Anlass: Ein Tester wollte wie bei Cloud-Diensten einen
    Clip als Referenz geben, aus dem nur das Aussehen der Person kommt; die Bewegung sollte neu aus dem Prompt entstehen.
    Das Vorlagenvideo von MiniMax H3 Referenz (<Video 1>) gibt dagegen Kamera und Bewegung vor.
    Erster Durchgang über höchstens STILLS_LOOK Bilder: das größte plausible Gesicht (YuNet wie image_faces), Schärfe im
    Gesicht (Laplace-Varianz auf 128 × 128, sonst gewönnen große Gesichter allein durch ihre Größe), Kopfdrehung aus den
    Gesichtspunkten (Nase gegen Augenmitte), offene Augen (Augen-Kaskade, nur bei großen Gesichtern). Gewählt wird zuerst
    das beste frontale Bild, dann jeweils das beste, das sich in der Zeit (Abstand gegen Länge / Anzahl), in der
    Kopfdrehung oder in der Gesichtsgröße (nah: Gesicht, weit: Kleidung) von den gewählten unterscheidet; fast gleiche
    fallen weg. Ohne Gesicht: die schärfsten Bilder, über die
    Länge verteilt. Zweiter Durchgang: die gewählten Bilder in voller Größe als PNG (das Video wird nicht im Speicher
    gehalten). Reihenfolge: das frontale zuerst, die übrigen nach der Zeit."""
    import av
    count = max(1, min(9, int(count)))
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    cands: list[dict[str, Any]] = []
    det, det_size = None, (0, 0)
    with av.open(video) as c:
        st = c.streams.video[0]
        st.thread_type = "AUTO"
        fps = float(st.average_rate or 24)
        if st.duration and st.time_base:
            dur = float(st.duration * st.time_base)
        else:
            dur = float(c.duration) / av.time_base if c.duration else 0.0
        total = int(st.frames or round(min(dur, STILLS_SCAN_S) * fps) or 0)
        step = max(1, min(total, int(STILLS_SCAN_S * fps)) // STILLS_LOOK) if total else max(1, int(round(fps / 4)))
        for i, fr in enumerate(c.decode(video=0)):
            t = float(fr.time) if fr.time is not None else i / fps
            if t > STILLS_SCAN_S:
                break
            if i % step:
                continue
            img = _upright(fr)
            h, w = img.shape[:2]
            s = min(1.0, STILLS_WORK / max(h, w))
            small = img if s >= 1.0 else cv2.resize(img, (max(1, round(w * s)), max(1, round(h * s))),
                                                    interpolation=cv2.INTER_AREA)
            sh, sw = small.shape[:2]
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            cand: dict[str, Any] = {"index": i, "time": t, "w": w, "h": h,
                                    "sharp_all": float(cv2.Laplacian(gray, cv2.CV_64F).var())}
            cands.append(cand)
            if not YUNET.exists():
                continue
            if det is None or det_size != (sw, sh):
                det, det_size = _yunet((sw, sh), 0.7), (sw, sh)
            try:
                _, found = det.detect(small)
            except cv2.error:
                found = None
            best = None
            for r in found if found is not None else []:
                if not 0.3 <= float(np.hypot(r[4] - r[6], r[5] - r[7])) / max(float(r[2]), 1.0) <= 0.75:
                    continue  # wie image_faces: Explosionen und Fäuste kamen sonst als Gesicht durch
                if best is None or r[2] * r[3] > best[2] * best[3]:
                    best = r
            if best is None:
                continue
            x, y, bw, bh = (float(v) for v in best[:4])
            x0, y0 = max(0, int(x)), max(0, int(y))
            roi = gray[y0:max(y0 + 1, int(y + bh)), x0:max(x0 + 1, int(x + bw))]
            if roi.size < 16:
                continue
            eyes = float(np.hypot(best[4] - best[6], best[5] - best[7]))
            cand.update(
                face={"x": round(x / s), "y": round(y / s), "w": round(bw / s), "h": round(bh / s)},
                eyes=eyes / s,
                face_sharp=float(cv2.Laplacian(cv2.resize(roi, (128, 128), interpolation=cv2.INTER_AREA),
                                               cv2.CV_64F).var()),
                yaw=float((best[8] - (best[4] + best[6]) / 2) / max(eyes, 1.0)))
            if eyes >= STILLS_OPEN_EYES:
                cand["eyes_open"] = _eye_pair(gray, {"x": x0, "y": y0, "w": int(bw), "h": int(bh)}) is not None
    if not cands:
        raise SystemExit("Video ohne Bild")
    faces = [k for k in cands if k.get("face") and k["eyes"] >= STILLS_MIN_EYES]
    pool = faces or cands
    if faces:
        med = float(np.median([k["face_sharp"] for k in faces])) or 1.0
        top = max(k["eyes"] for k in faces)
        for k in faces:
            # oben angeschnittener Kopf (Gesichtskasten fast am Rand): Haare und Kopfform fehlen in der Vorlage
            cut = 0.85 if k["face"]["y"] < 0.15 * k["face"]["h"] else 1.0
            k["quality"] = min(k["face_sharp"] / med, 2.0) * (k["eyes"] / top) ** 0.5 * cut * (
                1.15 if k.get("eyes_open") else 1.0)
    else:
        med = float(np.median([k["sharp_all"] for k in cands])) or 1.0
        for k in cands:
            k["quality"] = min(k["sharp_all"] / med, 2.0)
    span = max(dur, cands[-1]["time"] - cands[0]["time"], 1e-3)
    gap = span / count
    frontal = [k for k in pool if k.get("face") and abs(k["yaw"]) < STILLS_FRONTAL]
    picked = [max(frontal or pool, key=lambda k: k["quality"])]
    while len(picked) < count:
        best_k, best_v = None, 0.0
        for k in pool:
            if any(k is p for p in picked):
                continue
            d_t = min(abs(k["time"] - p["time"]) for p in picked) / gap
            d_y = d_s = 0.0
            if k.get("face"):
                d_y = min(abs(k["yaw"] - p.get("yaw", 0.0)) for p in picked) / 0.3
                # andere Gesichtsgröße = anderer Ausschnitt: nah zeigt das Gesicht, weit die Kleidung
                d_s = min(abs(math.log(k["eyes"] / p["eyes"])) for p in picked if p.get("face")) / math.log(1.6) \
                    if any(p.get("face") for p in picked) else 0.0
            div = min(1.0, max(d_t, d_y, d_s))
            if div < 0.25:
                continue  # fast dasselbe Bild
            v = k["quality"] * (0.4 + 0.6 * div)
            if v > best_v:
                best_k, best_v = k, v
        if best_k is None:
            break
        picked.append(best_k)
    picked = picked[:1] + sorted(picked[1:], key=lambda k: k["time"])
    want = {k["index"]: n for n, k in enumerate(picked)}
    files: dict[int, str] = {}
    with av.open(video) as c:
        c.streams.video[0].thread_type = "AUTO"
        for i, fr in enumerate(c.decode(video=0)):
            if i in want:
                img = _upright(fr)
                h, w = img.shape[:2]
                s = min(1.0, STILLS_MAX_SHORT / min(h, w))
                if s < 1.0:
                    img = cv2.resize(img, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA)
                path = out / f"still_{want[i] + 1}.png"
                ok, buf = cv2.imencode(".png", img)
                if not ok:
                    raise SystemExit("PNG nicht schreibbar")
                buf.tofile(str(path))  # tofile statt imwrite: Pfade mit Umlauten
                files[i] = str(path)
                if len(files) == len(want):
                    break
    result = []
    for k in picked:
        if k["index"] not in files:
            continue
        item: dict[str, Any] = {"file": files[k["index"]], "time": round(k["time"], 3),
                                "quality": round(k["quality"], 3)}
        if k.get("face"):
            item.update(face=k["face"], eyes=round(k["eyes"], 1), yaw=round(k["yaw"], 3),
                        frontal=abs(k["yaw"]) < STILLS_FRONTAL, eyes_open=k.get("eyes_open"))
        result.append(item)
    return {"duration": round(span, 3), "fps": round(fps, 3), "width": cands[0]["w"], "height": cands[0]["h"],
            "looked": len(cands), "with_face": len(faces), "stills": result}


def main(argv: list[str]) -> None:
    cmd = argv[0] if argv else ""
    if cmd == "detect" and len(argv) == 2:
        result: Any = {"faces": detect(argv[1])}
    elif cmd == "detect-all" and len(argv) == 2:
        result = {"faces": detect_all(argv[1])}
    elif cmd == "prepare" and len(argv) == 5:
        result = prepare(argv[1], json.loads(argv[2]), argv[3], argv[4])
    elif cmd == "composite" and len(argv) == 6:
        result = composite(argv[1], argv[2], argv[3], json.loads(argv[4]), argv[5])
    elif cmd == "frame" and len(argv) == 5:
        result = frame(argv[1], float(argv[2]), int(argv[3]), argv[4])
    elif cmd == "video" and len(argv) == 7:
        result = video(argv[1], argv[2], argv[3], json.loads(argv[4]), int(argv[5]), argv[6])
    elif cmd == "eyes" and len(argv) == 3:
        result = eyes(argv[1], json.loads(argv[2]))
    elif cmd == "check" and len(argv) == 2:
        result = check(argv[1])
    elif cmd == "image-faces" and len(argv) == 2:
        result = image_faces(argv[1])
    elif cmd == "stills" and len(argv) == 4:
        result = stills(argv[1], argv[2], int(argv[3]))
    elif cmd == "prepare-person" and len(argv) == 4:
        result = prepare_person(argv[1], json.loads(argv[2]), argv[3])
    elif cmd == "composite-person" and len(argv) == 6:
        result = composite_person(argv[1], argv[2], argv[3], json.loads(argv[4]), argv[5])
    else:
        raise SystemExit(__doc__)
    print(json.dumps(result))


if __name__ == "__main__":
    main(sys.argv[1:])
