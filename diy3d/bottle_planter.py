"""Blender scene: plastic bottle -> self-watering planter.

blender -b -P diy3d/bottle_planter.py -- <outdir> [--frames 10,200] [--pct 100]
"""
import json
import math
import sys
from math import cos, pi, sin
from pathlib import Path

import bmesh
import bpy
from mathutils import Euler, Vector

args = sys.argv[sys.argv.index("--") + 1:]
OUT = Path(args[0]).resolve()


def opt(name, default):
    return args[args.index(name) + 1] if name in args else default


T = json.loads((OUT / "timing.json").read_text())
FPS = T["fps"]
B = {b["id"]: (b["start"], b["start"] + b["length"]) for b in T["beats"]}

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
col = scene.collection


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def ease(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def back(x):
    x = clamp(x)
    c = 1.7
    return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2


def seg(t, a, b):
    return clamp((t - a) / (b - a))


def prog(t, beat, a=0.0, b=1.0):
    s, e = B[beat]
    return seg(t, s + (e - s) * a, s + (e - s) * b)


def mix(a, b, k):
    if isinstance(a, (tuple, list, Vector)):
        return Vector(a).lerp(Vector(b), k)
    return a + (b - a) * k


def mat(name, color, rough=0.5, metal=0.0, alpha=1.0, trans=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*color, 1)
    p.inputs["Roughness"].default_value = rough
    p.inputs["Metallic"].default_value = metal
    if "Alpha" in p.inputs:
        p.inputs["Alpha"].default_value = alpha
    if trans and "Transmission Weight" in p.inputs:
        p.inputs["Transmission Weight"].default_value = trans
        p.inputs["IOR"].default_value = 1.45
    if alpha < 1 or trans:
        m.blend_method = "BLEND"
        if hasattr(m, "shadow_method"):
            m.shadow_method = "HASHED"
    return m


def obj(name, bm, m=None, parent=None, loc=(0, 0, 0)):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    if m:
        me.materials.append(m)
    o = bpy.data.objects.new(name, me)
    col.objects.link(o)
    o.parent = parent
    o.location = loc
    return o


def lathe(profile, n=64):
    bm = bmesh.new()
    rings = []
    for r, z in profile:
        if r < 1e-5:
            rings.append([bm.verts.new((0, 0, z))])
        else:
            rings.append([bm.verts.new((r * cos(2 * pi * i / n), r * sin(2 * pi * i / n), z)) for i in range(n)])
    for a, b in zip(rings, rings[1:]):
        for i in range(n):
            j = (i + 1) % n
            if len(a) == 1:
                bm.faces.new((a[0], b[j], b[i]))
            elif len(b) == 1:
                bm.faces.new((a[i], a[j], b[0]))
            else:
                bm.faces.new((a[i], a[j], b[j], b[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


def cyl(r, h, r2=None, n=40):
    r2 = r if r2 is None else r2
    return lathe([(0, 0), (r, 0), (r2, h), (0, h)], n)


def sphere(r, scale=(1, 1, 1)):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=12, radius=r)
    bmesh.ops.scale(bm, vec=scale, verts=bm.verts)
    return bm


def show(o, on):
    o.hide_render = not on
    for c in o.children_recursive:
        c.hide_render = not on


def light(name, kind, loc, energy, color=(1, 1, 1), size=1.0, target=(0, 0, 0.6)):
    L = bpy.data.lights.new(name, kind)
    L.energy = energy
    L.color = color
    if kind == "AREA":
        L.size = size
    o = bpy.data.objects.new(name, L)
    col.objects.link(o)
    o.location = loc
    o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return o


# room
wood = mat("wood", (0.42, 0.24, 0.12), 0.55)
wall = mat("wall", (0.55, 0.72, 0.74), 0.8)
plastic = mat("plastic", (0.78, 0.90, 0.96), 0.12, alpha=0.48, trans=0.45)
water_m = mat("water", (0.25, 0.55, 0.85), 0.05, alpha=0.45, trans=0.6)
soil_m = mat("soil", (0.18, 0.10, 0.05), 0.9)
wick_m = mat("wick", (0.92, 0.90, 0.82), 0.7)
leaf_m = mat("leaf", (0.18, 0.48, 0.16), 0.45)
stem_m = mat("stem", (0.22, 0.40, 0.14), 0.6)
cap_m = mat("cap", (0.15, 0.45, 0.85), 0.35)
blade_m = mat("blade", (0.75, 0.76, 0.78), 0.25, metal=0.8)
handle_m = mat("handle", (0.12, 0.12, 0.13), 0.4)

bm = bmesh.new()
bmesh.ops.create_cube(bm, size=1)
bmesh.ops.scale(bm, vec=(8.0, 6.0, 0.06), verts=bm.verts)
floor = obj("floor", bm, wood, loc=(0, 0, -0.08))
bm = bmesh.new()
bmesh.ops.create_cube(bm, size=1)
bmesh.ops.scale(bm, vec=(6.5, 4.2, 0.08), verts=bm.verts)
table = obj("table", bm, wood, loc=(0, 0, -0.04))
bm = bmesh.new()
bmesh.ops.create_cube(bm, size=1)
bmesh.ops.scale(bm, vec=(8.0, 0.08, 4.4), verts=bm.verts)
backwall = obj("wall", bm, wall, loc=(0, 2.2, 2.1))

# bottle halves. Bottom origin at the base. Top origin at the cut.
R, H = 0.42, 1.40
NECK = 1.18
bottom = obj("bottom", lathe([(0, 0), (R * 0.92, 0), (R, 0.08), (R, H), (R * 0.98, H)], 64), plastic)
top = obj("top", lathe([(R * 0.90, 0), (R * 0.94, 0.04), (R * 0.92, 0.48), (0.22, 0.88), (0.16, 1.05), (0.16, NECK), (0, NECK)], 64), plastic)
cap = obj("cap", cyl(0.18, 0.12, n=32), cap_m, parent=top, loc=(0, 0, NECK - 0.02))
wick = obj("wick", cyl(0.045, 1.15, n=12), wick_m)
water = obj("water", cyl(R * 0.88, 0.62, n=48), water_m)
soil = obj("soil", cyl(R * 0.82, 0.38, n=48), soil_m)
plant = bpy.data.objects.new("plant", None)
col.objects.link(plant)
stem = obj("stem", cyl(0.03, 0.48, 0.02, n=12), stem_m, parent=plant)
for i, ang in enumerate((-0.9, -0.2, 0.5, 1.2, 1.9)):
    leaf = obj(f"leaf{i}", sphere(0.12, (1.9, 0.6, 0.24)), leaf_m, parent=plant, loc=(0.12 * cos(ang), 0.12 * sin(ang), 0.26 + 0.04 * i))
    leaf.rotation_euler = Euler((0.55, 0.15, ang), "XYZ")

knife = bpy.data.objects.new("knife", None)
col.objects.link(knife)
bm = bmesh.new()
bmesh.ops.create_cube(bm, size=1)
bmesh.ops.scale(bm, vec=(0.62, 0.018, 0.09), verts=bm.verts)
obj("blade", bm, blade_m, parent=knife, loc=(0.28, 0, 0))
bm = bmesh.new()
bmesh.ops.create_cube(bm, size=1)
bmesh.ops.scale(bm, vec=(0.22, 0.03, 0.05), verts=bm.verts)
obj("handle", bm, handle_m, parent=knife, loc=(-0.12, 0, 0))

key = light("key", "AREA", (2.4, -2.6, 3.2), 450, (1, 0.96, 0.9), 2.2)
fill = light("fill", "AREA", (-2.8, -1.4, 2.2), 160, (0.75, 0.85, 1), 2.6)
rim = light("rim", "AREA", (0.2, 2.4, 2.6), 220, (1, 1, 1), 1.8)

cam_data = bpy.data.cameras.new("cam")
cam_data.lens = 50
cam = bpy.data.objects.new("cam", cam_data)
col.objects.link(cam)
scene.camera = cam

world = bpy.data.worlds.new("world")
scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.62, 0.74, 0.76, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 0.45


def set_cam(az, el, dist, tgt, lens=50):
    a, e = math.radians(az), math.radians(el)
    cam.location = Vector(tgt) + Vector((sin(a) * cos(e), -cos(a) * cos(e), sin(e))) * dist
    cam.rotation_euler = (Vector(tgt) - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam_data.lens = lens


def cam_path(t):
    keys = [
        (0, 16, 10, 6.6, (0, 0, 1.25)),
        (B["hook"][1], 8, 12, 6.4, (0, 0, 1.30)),
        (B["cut"][1], 22, 12, 7.2, (0.35, 0, 1.05)),
        (B["wick"][1], -10, 14, 7.0, (0.45, 0, 1.05)),
        (B["fill"][1], 12, 12, 6.6, (0.15, 0, 1.05)),
        (B["plant"][1], -8, 11, 6.4, (0, 0, 1.20)),
        (B["reveal"][0] + 1.4, 14, 9, 6.0, (0, 0, 1.15)),
        (T["total"], 20, 8, 6.4, (0, 0, 1.10)),
    ]
    for a, b in zip(keys, keys[1:]):
        if t <= b[0]:
            k = ease(seg(t, a[0], b[0]))
            vals = [mix(x, y, k) for x, y in zip(a[1:], b[1:])]
            return vals
    return keys[-1][1:]


TEASE = (1.8, 3.3)


def update(t):
    if TEASE[0] <= t < TEASE[1]:
        update(T["total"] - 0.4)
        k = seg(t, *TEASE)
        set_cam(mix(10, 18, k), 9, mix(6.8, 6.2, k), (0, 0, 1.15), 52)
        return

    cut_k = ease(prog(t, "cut", 0.15, 0.85))
    bottom.location = (0, 0, 0)
    side = (1.20, 0, 0.08)
    if t < B["cut"][0]:
        top.location = (0, 0, H)
        top.rotation_euler = Euler((0, 0, 0), "XYZ")
    else:
        top.location = (mix(0, side[0], cut_k), 0, mix(H, side[2], cut_k))
        top.rotation_euler = Euler((0, 0, 0), "XYZ")

    show(knife, B["cut"][0] <= t < B["cut"][1])
    knife.location = (mix(-1.15, 0.15, ease(prog(t, "cut", 0.2, 0.75))), -0.62, H)
    knife.rotation_euler = Euler((0.15, 0, 0.1), "XYZ")

    wk = ease(prog(t, "wick", 0.1, 0.8))
    show(wick, t >= B["wick"][0])
    wick.rotation_euler = Euler((0, 0, 0), "XYZ")
    # wick is pushed through the cap of the separated top, then stays with the inverted neck
    if t < B["fill"][0] + (B["fill"][1] - B["fill"][0]) * 0.45:
        wick.location = (side[0], 0, mix(side[2] + NECK + 0.25, side[2] + 0.35, wk))
    else:
        wick.location = (0, 0, 0.18)
        wick.rotation_euler = Euler((0, 0, 0), "XYZ")

    fill_k = ease(prog(t, "fill", 0.05, 0.45))
    show(water, t >= B["fill"][0])
    water.location = (0, 0, 0.04)
    water.scale = (1, 1, max(0.02, fill_k))

    flip = ease(prog(t, "fill", 0.45, 0.95))
    seat = H + 0.08
    if t >= B["fill"][0]:
        top.rotation_euler = Euler((pi * flip, 0, 0), "XYZ")
        # inverted: cut faces up, neck hangs into the water
        top.location = (mix(side[0], 0, flip), 0, mix(side[2], seat, flip))
        if flip > 0.98:
            top.location = (0, 0, seat)
            top.rotation_euler = Euler((pi, 0, 0), "XYZ")
            wick.location = (0, 0, 0.18)

    plant_k = ease(prog(t, "plant", 0.0, 0.22))
    show(soil, t >= B["plant"][0])
    # soil sits inside the inverted top, below the upward-facing cut
    soil.location = (0, 0, seat - 0.40)
    soil.scale = (1, 1, max(0.02, plant_k))
    show(plant, t >= B["plant"][0] + (B["plant"][1] - B["plant"][0]) * 0.4)
    grow = ease(prog(t, "plant", 0.45, 0.9))
    plant.location = (0, 0, seat - 0.04)
    plant.scale = [max(0.02, back(grow))] * 3

    # reveal: water in the tank slowly drops as the wick drinks
    if t >= B["reveal"][0]:
        drop = ease(prog(t, "reveal", 0.15, 0.9))
        water.scale = (1, 1, mix(1.0, 0.62, drop))
        plant.scale = [1 + 0.04 * sin(t * 3)] * 3

    if t < B["wick"][0]:
        show(wick, False)
    if t < B["fill"][0]:
        show(water, False)
    if t < B["plant"][0]:
        show(soil, False)
        show(plant, False)

    az, el, dist, tgt = cam_path(t)
    set_cam(az, el, dist, tgt, 48)


r = scene.render
r.engine = "BLENDER_EEVEE"
r.resolution_x, r.resolution_y = 1080, 1920
r.resolution_percentage = int(opt("--pct", 100))
r.fps = FPS
r.image_settings.file_format = "JPEG"
r.image_settings.quality = 93
ee = scene.eevee
ee.taa_render_samples = int(opt("--samples", 16))
ee.use_raytracing = True
scene.view_settings.view_transform = "AgX"
try:
    scene.view_settings.look = "AgX - Punchy"
except TypeError:
    pass

total = round(T["total"] * FPS)
frames = [int(f) for f in opt("--frames", "").split(",") if f] or range(total)
fdir = OUT / opt("--dir", "frames")
fdir.mkdir(exist_ok=True)
for f in frames:
    path = fdir / f"{f:04d}.jpg"
    if path.exists() and "--frames" not in args:
        continue
    update(f / FPS)
    r.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    print("FRAME", f, flush=True)
