"""Blocking v3 für „Die Stadt faltet sich“ (eigener Nachbau nach der Methode aus dem Reddit-Post): eine hohe graue
Klötzchenstadt, deren ferner Teil sich in einem runden Bogen nach oben biegt und überschlägt, bis er kopfüber über der
Straße hängt; zwei Gliederpuppen (dunkelgrau = er, links; rot = sie, rechts) gehen von der Kamera weg; die Kamera bleibt
von Anfang an mit, schwenkt weich nach oben und fährt am Ende unter der hängenden Stadt entlang.
Die Biegung steckt in Formschlüsseln (einer je Bild; mit einem alle 6 Bilder ruckelte sie), Gehen und Kamera in Schlüsselbildern:
Die .blend spielt die Animation ohne Skript ab. Aufruf:
    blender.exe --background --factory-startup --python fold_blocking_v3.py -- <Ausgabeordner> [Bilder] [nur_bilder]
"""
import math
import random
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = Path(argv[0] if argv else "frames_v3")
FRAMES = int(argv[1]) if len(argv) > 1 else 192
ONLY = [int(x) for x in argv[2].split(",")] if len(argv) > 2 else None   # nur diese Bilder rendern (Probe)
OUT.mkdir(parents=True, exist_ok=True)
FPS = 24
# Größe: Vorgabe 1344 × 768 (MiniMax-Entwurf); NVAI_BLOCK_SIZE=1890x1080 für den Vergleich in 1080p (gleiches Format)
W, H = (int(v) for v in __import__("os").environ.get("NVAI_BLOCK_SIZE", "1344x768").split("x"))

ROAD, WALK, DEPTH = 10.0, 3.0, 16.0      # Fahrbahn, Gehweg, Haustiefe (m)
LANE = 6.0                               # Gasse zwischen erster und zweiter Häuserreihe
ROWS = tuple(ROAD / 2 + WALK + DEPTH / 2 + k * (DEPTH + LANE) for k in range(3))   # drei Häuserreihen je Seite
GROUND = 2 * (ROAD / 2 + WALK + 3 * DEPTH + 2 * LANE) + 40
Y0 = 70.0                                # hier beginnt die Biegung
R = 60.0                                 # Radius der Biegung (höher als jedes Haus)
NEAR = (-70.0, Y0)
FAR_LEN = 380.0                          # Länge der Stadt, die sich biegt
CROSS, CROSS_W = 38.0, 10.0              # Querstraßen
SLICE = 3.0                              # Schnitte quer zur Straße, damit sich alles rund biegt
KEY_STEP = 1                             # ein Formschlüssel je Bild: die Faltung folgt exakt der weichen Kurve


def ease(t):
    """Weicher Anfang und weiches Ende (smootherstep)."""
    t = min(1.0, max(0.0, t))
    return t * t * t * (t * (6 * t - 15) + 10)


def fold_angle(frame):
    """Biegewinkel: Die Straße ist erst flach, faltet sich ab 0,8 s und hat sich bei 5,8 s überschlagen (180°)."""
    t = (frame - 1) / FPS
    return math.radians(180 * ease((t - 0.8) / 5.0))


def camera_at(t):
    """Kamera geht von Anfang an hinter den beiden her (1 m/s, sie sind schneller), schwenkt ab 1 s weich nach oben,
    steigt dabei und fährt am Ende schneller unter der hängenden Stadt entlang; senkrecht nach oben bei 7 s."""
    y = -3.0 + 1.0 * t + 0.35 * max(0.0, t - 4.0) ** 2
    z = 1.65 + 5.5 * ease((t - 1.5) / 6.0)
    pitch = 90.0 + 90.0 * ease((t - 1.0) / 6.0)
    return (0.0, y, z), pitch


scene = bpy.context.scene
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)


def material(name, rgb):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*rgb, 1.0)
    return m


MAT = {
    "house": material("Haus", (0.85, 0.85, 0.83)),
    "ledge": material("Gesims", (0.97, 0.97, 0.96)),
    "roof": material("Dach", (0.72, 0.72, 0.72)),
    "road": material("Fahrbahn", (0.42, 0.42, 0.43)),
    "walk": material("Gehweg", (0.64, 0.64, 0.64)),
    "car": material("Auto", (0.55, 0.55, 0.56)),
}
ORDER = list(MAT)


def box(bm, center, size, mat):
    r = bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation(Vector(center)) @ Matrix.Diagonal((*size, 1.0)))
    idx = ORDER.index(mat)
    for f in {f for v in r["verts"] for f in v.link_faces}:
        f.material_index = idx


def city(bm, y0, y1, seed, cross_at):
    """Straße mit Gehwegen, Boden bis hinter die Häuser, Häuserblöcke 24 bis 36 m mit Gesimsen je Stockwerk und
    Dachstufe, Querstraßen, parkende Autos; zwischen y0 und y1 in den Koordinaten von bm."""
    rnd = random.Random(seed)
    length = y1 - y0
    mid = (y0 + y1) / 2
    box(bm, (0, mid, -0.3), (GROUND, length, 0.4), "walk")
    box(bm, (0, mid, -0.05), (ROAD, length, 0.1), "road")
    for side in (-1, 1):
        box(bm, (side * (ROAD / 2 + WALK / 2), mid, 0.08), (WALK, length, 0.16), "walk")
    gaps = []
    for y in cross_at:  # Querstraßen (Mitte)
        gaps.append((y - CROSS_W / 2, y + CROSS_W / 2))
        box(bm, (0, y, -0.04), (GROUND, CROSS_W, 0.1), "road")

    def free(a, b):
        return all(b <= g0 or a >= g1 for g0, g1 in gaps)

    for side in (-1, 1):
        for row, xc in enumerate(ROWS):
            x = side * xc
            y = y0
            while y < y1:
                a, b = y, min(y1, y + rnd.uniform(8.0, 13.0))
                if free(a, b):
                    h = rnd.choice([24.0, 27.0, 30.0, 30.0, 33.0, 36.0]) - 3.0 * row
                    box(bm, (x, (a + b) / 2, h / 2), (DEPTH, b - a - 0.4, h), "house")
                    box(bm, (x - side * 1.5, (a + b) / 2, h + 1.0), (DEPTH - 4, b - a - 2.0, 2.0), "roof")
                    if row == 0:  # Gesimse nur zur Hauptstraße
                        fx = side * (ROAD / 2 + WALK + 0.2)
                        for fl in range(1, int(h / 3.2)):
                            box(bm, (fx, (a + b) / 2, fl * 3.2), (0.6, b - a - 0.6, 0.35), "ledge")
                y = b
        y = y0 + 3
        while y < y1 - 3:
            if free(y - 2.5, y + 2.5) and rnd.random() < 0.8:
                box(bm, (side * (ROAD / 2 - 1.2), y, 0.75), (1.9, 4.3, 1.4), "car")
            y += rnd.uniform(5.5, 8.0)


def mesh_object(name, bm):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for m in MAT.values():
        me.materials.append(m)
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    return ob


# Naher Teil: steht fest
bm = bmesh.new()
# keine Querstraße neben der Kamera (sie wirkte wie ein Loch in der Häuserwand), nur eine vor der Biegung
city(bm, NEAR[0], NEAR[1], 7, [Y0 - CROSS_W / 2])
mesh_object("Stadt_nah", bm)

# Ferner Teil: lokal ab 0 (= Beginn der Biegung), quer in Scheiben geschnitten, dann gebogen
bm = bmesh.new()
city(bm, 0.0, FAR_LEN, 11, [30.0 + k * CROSS for k in range(int((FAR_LEN - 30.0) // CROSS) + 1)])
y = SLICE
while y < FAR_LEN:
    geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
    bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(0, y, 0), plane_no=(0, 1, 0))
    y += SLICE
far = mesh_object("Stadt_fern", bm)
far.location = (0, Y0, 0)
n = len(far.data.vertices)
base = np.empty(n * 3, dtype=np.float32)
far.data.vertices.foreach_get("co", base)
base = base.reshape(n, 3)


def bend(co, phi):
    """Straße ab d = 0 auf einem Kreisbogen (Radius R, Mitte über dem Bogenanfang) nach oben, nach dem Bogen gerade
    weiter; was auf der Straße steht (Höhe z), bleibt senkrecht zu ihr. Bei 180° hängt der Rest kopfüber darüber."""
    x, d, z = co[:, 0], co[:, 1], co[:, 2]
    s_arc = R * phi
    r = R - z
    a = np.clip(d, 0.0, s_arc) / R
    e = np.maximum(d - s_arc, 0.0)
    return np.stack([x, r * np.sin(a) + e * math.cos(phi), R - r * np.cos(a) + e * math.sin(phi)], axis=1)


far.shape_key_add(name="Basis", from_mix=False)
keys = list(range(1, FRAMES + 1, KEY_STEP))
if keys[-1] != FRAMES:
    keys.append(FRAMES)
blocks = []
for f in keys:
    k = far.shape_key_add(name=f"Faltung_{f:03d}", from_mix=False)
    k.data.foreach_set("co", bend(base, fold_angle(f)).astype(np.float32).ravel())
    blocks.append((f, k))
for i, (f, k) in enumerate(blocks):
    prev_f = blocks[i - 1][0] if i else None
    next_f = blocks[i + 1][0] if i + 1 < len(blocks) else None
    for at, val in ((prev_f, 0.0), (f, 1.0), (next_f, 0.0)):
        if at is not None:
            k.value = val
            k.keyframe_insert("value", frame=at)
    k.value = 0.0


# Gliederpuppen: runde Gelenke, Glieder als Kapseln; Gehen per Schlüsselbild
def capsule_mesh(name, length, radius):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=16, radius1=radius, radius2=radius, depth=length,
                          matrix=Matrix.Translation((0, 0, -length / 2)))
    for zc in (0.0, -length):
        bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=8, radius=radius, matrix=Matrix.Translation((0, 0, zc)))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return me


def part(name, me, mat, parent, loc):
    ob = bpy.data.objects.new(name, me)
    ob.data.materials.append(mat)
    scene.collection.objects.link(ob)
    ob.parent = parent
    ob.location = loc
    return ob


def sphere_mesh(name, radius, scale=(1, 1, 1)):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=12, radius=radius,
                              matrix=Matrix.Diagonal((*scale, 1.0)))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return me


def mannequin(name, rgb, x, scale):
    mat = material(name, rgb)
    root = bpy.data.objects.new(name, None)
    scene.collection.objects.link(root)
    root.scale = (scale, scale, scale)
    pelvis_z = 0.95
    torso = part(name + "_Rumpf", capsule_mesh(name + "_Rumpf", 0.42, 0.15), mat, root, (0, 0, pelvis_z + 0.55))
    part(name + "_Becken", sphere_mesh(name + "_Becken", 0.16, (1.1, 0.75, 0.7)), mat, root, (0, 0, pelvis_z))
    part(name + "_Kopf", sphere_mesh(name + "_Kopf", 0.115, (0.9, 1.0, 1.1)), mat, root, (0, 0, pelvis_z + 0.78))
    joints = {}
    for side, s in (("L", -1), ("R", 1)):
        part(f"{name}_Schulter{side}", sphere_mesh(f"{name}_Schulter{side}", 0.07), mat, root, (s * 0.21, 0, pelvis_z + 0.5))
        up_arm = part(f"{name}_Oberarm{side}", capsule_mesh(f"{name}_Oberarm{side}", 0.27, 0.048), mat, root,
                      (s * 0.23, 0, pelvis_z + 0.49))
        low_arm = part(f"{name}_Unterarm{side}", capsule_mesh(f"{name}_Unterarm{side}", 0.25, 0.042), mat, up_arm,
                       (0, 0, -0.29))
        up_leg = part(f"{name}_Oberschenkel{side}", capsule_mesh(f"{name}_Oberschenkel{side}", 0.4, 0.07), mat, root,
                      (s * 0.1, 0, pelvis_z - 0.05))
        low_leg = part(f"{name}_Unterschenkel{side}", capsule_mesh(f"{name}_Unterschenkel{side}", 0.4, 0.058), mat,
                       up_leg, (0, 0, -0.43))
        foot = part(f"{name}_Fuss{side}", sphere_mesh(f"{name}_Fuss{side}", 0.06, (0.8, 1.9, 0.6)), mat, low_leg,
                    (0, 0.05, -0.44))
        joints[side] = (up_arm, low_arm, up_leg, low_leg, foot)
    del torso
    return root, joints


SPEED = 1.45      # m/s
CYCLE = 1.0       # s je Doppelschritt
figures = [mannequin("Er_dunkelgrau", (0.17, 0.17, 0.18), -0.55, 1.03),
           mannequin("Sie_rot", (0.75, 0.07, 0.06), 0.55, 0.96)]
for (root, joints), x, ph0 in zip(figures, (-0.55, 0.55), (0.0, 0.45)):
    for f in range(1, FRAMES + 1, 2):
        t = (f - 1) / FPS
        p = 2 * math.pi * (t / CYCLE + ph0)
        root.location = (x, 1.0 + SPEED * t, 0.025 * abs(math.cos(p)))
        root.keyframe_insert("location", frame=f)
        for side, sgn in (("L", 1), ("R", -1)):
            up_arm, low_arm, up_leg, low_leg, foot = joints[side]
            swing = sgn * math.sin(p)
            up_leg.rotation_euler = (math.radians(26 * swing), 0, 0)
            low_leg.rotation_euler = (math.radians(-38 * max(0.0, math.sin(p * sgn + 1.3))), 0, 0)
            up_arm.rotation_euler = (math.radians(-22 * swing), 0, math.radians(-sgn * 4))
            low_arm.rotation_euler = (math.radians(18 + 8 * max(0.0, -swing)), 0, 0)
            for ob in (up_leg, low_leg, up_arm, low_arm):
                ob.keyframe_insert("rotation_euler", frame=f)

# Kamera: Schlüsselbild alle 2 Bilder aus camera_at (glatt, ohne Stillstand am Anfang)
cam_data = bpy.data.cameras.new("Kamera")
cam_data.lens = 24
cam_data.clip_end = 2000
cam = bpy.data.objects.new("Kamera", cam_data)
scene.collection.objects.link(cam)
scene.camera = cam
KEYS = [(f, *camera_at((f - 1) / FPS)) for f in list(range(1, FRAMES + 1, 2)) + [FRAMES]]
for f, loc, pitch in KEYS:
    cam.location = loc
    cam.rotation_euler = (math.radians(pitch), 0, 0)
    cam.keyframe_insert("location", frame=f)
    cam.keyframe_insert("rotation_euler", frame=f)

scene.render.engine = "BLENDER_WORKBENCH"
sh = scene.display.shading
sh.light = "STUDIO"
sh.color_type = "MATERIAL"
sh.show_shadows = True
sh.shadow_intensity = 0.3
sh.show_cavity = True
sh.cavity_type = "WORLD"
scene.display.render_aa = "8"
if scene.world is None:
    scene.world = bpy.data.worlds.new("Welt")
scene.world.color = (0.74, 0.76, 0.79)
scene.render.resolution_x, scene.render.resolution_y = W, H
scene.render.resolution_percentage = 100
scene.render.fps = FPS
scene.frame_start, scene.frame_end = 1, FRAMES
scene.render.image_settings.file_format = "PNG"
bpy.ops.wm.save_as_mainfile(filepath=str(OUT.parent / "fold_blocking_v3.blend"))
if ONLY:
    for f in ONLY:
        scene.frame_set(f)
        scene.render.filepath = str(OUT / f"f_{f:04d}.png")
        bpy.ops.render.render(write_still=True)
else:
    scene.render.filepath = str(OUT / "f_")
    bpy.ops.render.render(animation=True)
print("FERTIG", n, "Punkte in der fernen Stadt,", len(blocks), "Formschlüssel")
