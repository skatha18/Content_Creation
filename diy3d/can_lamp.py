"""Blender scene: soup can -> star lamp.

blender -b -P diy3d/can_lamp.py -- <outdir> [--frames 10,200] [--pct 100]
"""
import json
import math
import random
import sys
from math import cos, pi, sin
from pathlib import Path

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

args = sys.argv[sys.argv.index("--") + 1:]
OUT = Path(args[0]).resolve()


def opt(name, default):
    return args[args.index(name) + 1] if name in args else default


T = json.loads((OUT / "timing.json").read_text())
FPS = T["fps"]
B = {b["id"]: (b["start"], b["start"] + b["length"]) for b in T["beats"]}
rng = random.Random(7)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
col = scene.collection


# ---------------------------------------------------------------- helpers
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


def mat(name, color, rough=0.5, metal=0.0, emit=None, strength=0.0, coat=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*color, 1)
    p.inputs["Roughness"].default_value = rough
    p.inputs["Metallic"].default_value = metal
    p.inputs["Coat Weight"].default_value = coat
    if emit:
        p.inputs["Emission Color"].default_value = (*emit, 1)
        p.inputs["Emission Strength"].default_value = strength
    return m


def bsdf(m):
    return m.node_tree.nodes["Principled BSDF"]


def glow(name, color, strength):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    e = nt.nodes.new("ShaderNodeEmission")
    e.inputs[0].default_value = (*color, 1)
    e.inputs[1].default_value = strength
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(e.outputs[0], o.inputs[0])
    return m


def obj(name, bm, m=None, parent=None, smooth=True, loc=(0, 0, 0)):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    if m:
        me.materials.append(m)
    o = bpy.data.objects.new(name, me)
    col.objects.link(o)
    o.parent = parent
    o.location = loc
    return o


def empty(name, parent=None, loc=(0, 0, 0)):
    o = bpy.data.objects.new(name, None)
    col.objects.link(o)
    o.parent = parent
    o.location = loc
    return o


def lathe(profile, n=96):
    """Revolve a list of (r, z) around Z."""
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


def box(size, bevel=0.02, seg_=3):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    if bevel:
        bmesh.ops.bevel(bm, geom=bm.edges[:], offset=bevel, segments=seg_, profile=0.5, affect="EDGES")
    return bm


def sphere(r, scale=(1, 1, 1), u=24, v=12):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=u, v_segments=v, radius=r)
    bmesh.ops.scale(bm, vec=scale, verts=bm.verts)
    return bm


def cyl(r, h, r2=None, n=48, bev=0.0):
    r2 = r if r2 is None else r2
    if bev:
        return lathe([(0, 0), (r - bev, 0), (r, bev), (r2, h - bev), (r2 - bev, h), (0, h)], n)
    return lathe([(0, 0), (r, 0), (r2, h), (0, h)], n)


def show(o, on):
    o.hide_render = not on
    for c in o.children_recursive:
        c.hide_render = not on


def light(name, kind, loc, energy, color=(1, 1, 1), size=1.0, target=(0, 0, 0.5)):
    L = bpy.data.lights.new(name, kind)
    L.energy = energy
    L.color = color
    if kind == "AREA":
        L.size = size
    else:
        L.shadow_soft_size = size
    o = bpy.data.objects.new(name, L)
    col.objects.link(o)
    o.location = loc
    o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return o


# ---------------------------------------------------------------- room
def wood():
    m = mat("wood", (0.4, 0.2, 0.1), 0.5)
    nt = m.node_tree
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (0.6, 9, 1)
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 2.5
    nz.inputs["Detail"].default_value = 6
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.3
    ramp.color_ramp.elements[0].color = (0.26, 0.11, 0.04, 1)
    ramp.color_ramp.elements[1].position = 0.7
    ramp.color_ramp.elements[1].color = (0.52, 0.27, 0.11, 1)
    nt.links.new(tc.outputs["Object"], mp.inputs[0])
    nt.links.new(mp.outputs[0], nz.inputs[0])
    nt.links.new(nz.outputs[0], ramp.inputs[0])
    nt.links.new(ramp.outputs[0], bsdf(m).inputs["Base Color"])
    return m


WALL_Y, WALL_X = 2.2, -3.0
wall = mat("wall", (0.20, 0.42, 0.42), 0.85)
obj("wallB", box((30, 0.2, 20), 0), wall, loc=(0, WALL_Y + 0.1, 5), smooth=False)
obj("wallL", box((0.2, 30, 20), 0), wall, loc=(WALL_X - 0.1, 0, 5), smooth=False)
obj("table", box((14, 8, 0.3), 0.03), wood(), loc=(WALL_X + 7, WALL_Y - 4, -0.15), smooth=False)
obj("floor", box((30, 30, 0.2), 0), mat("floor", (0.15, 0.1, 0.08), 0.7), loc=(0, 0, -5), smooth=False)

# background props
pot = mat("pot", (0.85, 0.8, 0.72), 0.5)
leaf = mat("leaf", (0.08, 0.32, 0.1), 0.5)
props = empty("props", loc=(-1.9, 1.3, 0))
obj("pot", lathe([(0, 0), (0.28, 0), (0.36, 0.55), (0.38, 0.56), (0.38, 0.66), (0.33, 0.66), (0.32, 0.6), (0, 0.6)]), pot, props)
for i in range(11):
    a = i * 2.4
    lf = obj("leaf", sphere(0.3, (0.35, 0.12, 1.3)), leaf, props, loc=(0.15 * cos(a), 0.15 * sin(a), 0.95 + 0.05 * (i % 3)))
    lf.rotation_euler = Euler((0.5 + 0.2 * (i % 2), 0, a - pi / 2 + pi))
books = empty("books", loc=(2.6, 1.4, 0))
for i, c in enumerate([(0.75, 0.45, 0.1), (0.8, 0.75, 0.65), (0.15, 0.2, 0.4)]):
    b = obj("book", box((1.1 - i * 0.1, 0.8, 0.16), 0.015), mat(f"bk{i}", c, 0.6), books, loc=(0, 0, 0.08 + i * 0.16), smooth=False)
    b.rotation_euler.z = 0.2 - i * 0.18
mug = obj("mug", lathe([(0, 0), (0.2, 0), (0.22, 0.03), (0.22, 0.45), (0.19, 0.45), (0.19, 0.05), (0, 0.05)]), mat("mug", (0.9, 0.55, 0.15), 0.3, coat=0.5), books, loc=(0, 0, 0.48))

# ---------------------------------------------------------------- can
R, H = 0.5, 1.35
can = empty("can")  # pivot at can centre
body = empty("body", can, (0, 0, -H / 2))

canmat = mat("can", (0.8, 0.8, 0.82), 0.28, 1.0)
nt = canmat.node_tree
p = bsdf(canmat)
tc = nt.nodes.new("ShaderNodeTexCoord")
sep = nt.nodes.new("ShaderNodeSeparateXYZ")
nt.links.new(tc.outputs["Object"], sep.inputs[0])
nz = nt.nodes.new("ShaderNodeTexNoise")
nz.inputs["Scale"].default_value = 6
nt.links.new(tc.outputs["Object"], nz.inputs[0])
add = nt.nodes.new("ShaderNodeMath")
add.operation = "MULTIPLY_ADD"
add.inputs[1].default_value = 0.25
nt.links.new(nz.outputs[0], add.inputs[0])
nt.links.new(sep.outputs[2], add.inputs[2])
paint = nt.nodes.new("ShaderNodeMapRange")
paint.inputs[3].default_value = 1
paint.inputs[4].default_value = 0
nt.links.new(add.outputs[0], paint.inputs[0])


def mixsock(kind, a, b, target):
    n = nt.nodes.new("ShaderNodeMix")
    n.data_type = kind
    ia, ib, io = (6, 7, 2) if kind == "RGBA" else (2, 3, 0)
    n.inputs[ia].default_value = a
    n.inputs[ib].default_value = b
    nt.links.new(paint.outputs[0], n.inputs[0])
    nt.links.new(n.outputs[io], p.inputs[target])


mixsock("RGBA", (0.78, 0.79, 0.82, 1), (0.02, 0.05, 0.22, 1), "Base Color")
mixsock("FLOAT", 1.0, 0.0, "Metallic")
mixsock("FLOAT", 0.3, 0.45, "Roughness")

prof = [(0, 0.02), (R - 0.03, 0.02), (R - 0.01, 0), (R + 0.015, 0.01), (R + 0.015, 0.05), (R, 0.07)]
for k in range(1, 60):
    z = 0.07 + (H - 0.14) * k / 60
    prof.append((R + 0.004 * sin(k * 0.9), z))
prof += [(R, H - 0.07), (R + 0.015, H - 0.05), (R + 0.015, H), (R - 0.015, H), (R - 0.02, 0.06), (0, 0.06)]
obj("canmesh", lathe(prof, 128), canmat, body)

# label
LN = 96
lab_mat = mat("label", (1, 1, 1), 0.55)
img = lab_mat.node_tree.nodes.new("ShaderNodeTexImage")
img.image = bpy.data.images.load(str(OUT / "label.png"))
lab_mat.node_tree.links.new(img.outputs[0], bsdf(lab_mat).inputs["Base Color"])
bm = bmesh.new()
uv = bm.loops.layers.uv.new()
vs = [(bm.verts.new((0, 0, 0)), bm.verts.new((0, 0, 1))) for _ in range(LN + 1)]
for i in range(LN):
    f = bm.faces.new((vs[i][0], vs[i + 1][0], vs[i + 1][1], vs[i][1]))
    for l, (u, v) in zip(f.loops, [(i, 0), (i + 1, 0), (i + 1, 1), (i, 1)]):
        l[uv].uv = (u / LN, v)
label = obj("label", bm, lab_mat, body)
LZ0, LZ1, LR = 0.14, H - 0.14, R + 0.012
A0 = -pi / 2 - pi / 2  # so u=0.25 faces the camera (-Y)


def set_label(k, fly):
    """k: fraction peeled. Peeled part leaves tangentially and curls."""
    me = label.data
    cut = k * LN
    ang_c = A0 + 2 * pi * cut / LN
    pc = Vector((LR * cos(ang_c), LR * sin(ang_c)))
    tang = Vector((sin(ang_c), -cos(ang_c)))  # backwards along the wrap
    out = Vector((cos(ang_c), sin(ang_c)))
    step = 2 * pi * LR / LN
    pos = {}
    cur, d = pc.copy(), tang.copy()
    for i in range(int(cut), -1, -1):
        pos[i] = cur.copy()
        rot = 0.035 if (cut - i) > 6 else 0.12
        # curl outward
        c, s = cos(-rot), sin(-rot)
        d = Vector((d.x * c - d.y * s, d.x * s + d.y * c))
        cur = cur + d * step + out * 0.004
    for i in range(LN + 1):
        if i in pos and k > 0:
            q = pos[i]
        else:
            a = A0 + 2 * pi * i / LN
            q = Vector((LR * cos(a), LR * sin(a)))
        q = q + Vector((2.5, -1.0)) * fly
        me.vertices[2 * i].co = (q.x, q.y, LZ0 + fly * 1.5)
        me.vertices[2 * i + 1].co = (q.x, q.y, LZ1 + fly * 1.5)
    me.update()


# water / ice
wmat = mat("water", (0.15, 0.5, 0.85), 0.08, coat=1.0)
water = obj("water", cyl(R - 0.022, 1.0, n=64), wmat, body, loc=(0, 0, 0.07))
stream = obj("stream", cyl(0.045, 6, n=24), wmat)
cubes = []
imat = mat("ice", (0.75, 0.9, 1.0), 0.15, coat=1.0, emit=(0.5, 0.75, 1), strength=0.15)
for i in range(14):
    c = obj("flake", sphere(0.035, u=8, v=6), glow("fl", (0.8, 0.93, 1), 3))
    cubes.append((c, rng.uniform(0, 2 * pi), rng.uniform(0.65, 1.0), rng.uniform(0, 1.6)))

# holes
hole_mat = mat("hole", (0.01, 0.01, 0.01), 0.9, emit=(1.0, 0.72, 0.3), strength=0)
holes = []
NH = 110
for i in range(NH):
    while True:
        a, z = rng.uniform(0, 2 * pi), rng.uniform(0.15, H - 0.15)
        if all(math.hypot(((a - a2 + pi) % (2 * pi) - pi) * R, z - z2) > 0.12 for _, a2, z2 in holes):
            break
    r = rng.choice([0.014, 0.018, 0.022, 0.028])
    bm = bmesh.new()
    bmesh.ops.create_circle(bm, cap_ends=True, segments=12, radius=r)
    o = obj("hole", bm, hole_mat, body, smooth=False, loc=((R + 0.007) * cos(a), (R + 0.007) * sin(a), z))
    o.rotation_euler = Euler((pi / 2, 0, a + pi / 2))
    o.visible_shadow = False
    holes.append((o, a, z))
# order holes by angle so the front fills as the can turns
order = sorted(range(NH), key=lambda i: (-(holes[i][1] + pi / 2)) % (2 * pi))

# nail + hammer
steel = mat("steel", (0.6, 0.62, 0.66), 0.25, 1.0)
nail = empty("nail")
n1 = obj("nailm", lathe([(0, 0), (0.018, 0.06), (0.018, 0.4), (0.05, 0.4), (0.05, 0.42), (0, 0.42)], 16), steel, nail)
hammer = empty("hammer")
handle = obj("handle", cyl(0.045, 1.1, 0.055, 24), mat("handle", (0.7, 0.42, 0.18), 0.5), hammer, loc=(0, 0, 0))
head = obj("head", box((0.16, 0.5, 0.17), 0.03), mat("hm", (0.25, 0.26, 0.3), 0.35, 1.0), hammer, loc=(0, 0, 1.1), smooth=False)
grip = obj("grip", cyl(0.065, 0.4, n=24, bev=0.01), mat("grip", (0.85, 0.15, 0.1), 0.5), hammer)

# spray can
spray = empty("spray")
obj("sb", cyl(0.17, 0.75, bev=0.02), mat("sb", (0.03, 0.08, 0.35), 0.3, coat=0.6), spray)
obj("sband", cyl(0.173, 0.25), mat("sband", (0.95, 0.95, 0.95), 0.4), spray, loc=(0, 0, 0.25))
obj("stop", lathe([(0.16, 0.75), (0.12, 0.83), (0.06, 0.86), (0, 0.86)]), steel, spray)
obj("noz", cyl(0.05, 0.1), mat("noz", (0.95, 0.95, 0.95)), spray, loc=(0, 0, 0.85))
mist_m = mat("mist", (0.1, 0.2, 0.7), 0.8)
mist = [obj("mist", sphere(0.02, u=8, v=4), mist_m) for _ in range(60)]
mist_seed = [(rng.random(), rng.uniform(-1, 1), rng.uniform(-1, 1)) for _ in mist]

# tea light
tea = empty("tea")
obj("teab", cyl(0.24, 0.2, bev=0.02), mat("tea", (0.92, 0.9, 0.86), 0.4), tea)
flame_m = glow("flame", (1.0, 0.5, 0.1), 4)
flame = obj("flame", lathe([(0, 0), (0.04, 0.03), (0.05, 0.08), (0.03, 0.15), (0, 0.22)], 24), flame_m, tea, loc=(0, 0, 0.2))
teal = light("teal", "POINT", (0, 0, 0.45), 0, (1, 0.65, 0.3), 0.05)
teal.parent = tea

# ---------------------------------------------------------------- stars on walls
def star_mat(name, color):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.surface_render_method = "BLENDED"
    nt = m.node_tree
    nt.nodes.clear()
    tc = nt.nodes.new("ShaderNodeTexCoord")
    g = nt.nodes.new("ShaderNodeTexGradient")
    g.gradient_type = "SPHERICAL"
    nt.links.new(tc.outputs["Object"], g.inputs[0])
    pw = nt.nodes.new("ShaderNodeMath")
    pw.operation = "POWER"
    pw.inputs[1].default_value = 2.2
    nt.links.new(g.outputs[1], pw.inputs[0])
    gain = nt.nodes.new("ShaderNodeMath")
    gain.operation = "MULTIPLY"
    gain.inputs[1].default_value = 0
    nt.links.new(pw.outputs[0], gain.inputs[0])
    e = nt.nodes.new("ShaderNodeEmission")
    e.inputs[0].default_value = (*color, 1)
    nt.links.new(gain.outputs[0], e.inputs[1])
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    ad = nt.nodes.new("ShaderNodeAddShader")
    nt.links.new(tr.outputs[0], ad.inputs[0])
    nt.links.new(e.outputs[0], ad.inputs[1])
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(ad.outputs[0], o.inputs[0])
    return m, gain


smats = [star_mat("s1", (1.0, 0.75, 0.4)), star_mat("s2", (1.0, 0.85, 0.6)), star_mat("s3", (1.0, 0.68, 0.35))]
quad = []
for m, _ in smats:
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=1)
    me = bpy.data.meshes.new("q")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(m)
    quad.append(me)

SRC = Vector((0, 0, 0.3))
stars = []
for i in range(600):
    # bias toward the visible walls
    az = rng.uniform(0.05, pi * 1.25)
    el = rng.uniform(0.08, 1.35)
    d = Vector((cos(az) * cos(el), sin(az) * cos(el), sin(el)))
    tb = (WALL_Y - 0.01 - SRC.y) / d.y if d.y > 1e-3 else 1e9
    tl = (WALL_X + 0.01 - SRC.x) / d.x if d.x < -1e-3 else 1e9
    t_ = min(tb, tl)
    if t_ > 14:
        continue
    hit = SRC + d * t_
    o = bpy.data.objects.new("star", quad[i % 3])
    col.objects.link(o)
    o.location = hit
    o.rotation_euler = (pi / 2, 0, 0) if tb < tl else (pi / 2, 0, pi / 2)
    o.visible_shadow = False
    size = rng.uniform(0.035, 0.08) * (0.6 + t_ * 0.2) * (2.0 if i % 23 == 0 else 1)
    stars.append((o, size, el))

# ---------------------------------------------------------------- lights & camera
world = bpy.data.worlds.new("w")
scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes["Background"]
bg.inputs[0].default_value = (0.9, 0.92, 1.0, 1)

key = light("key", "AREA", (3.5, -4, 5.5), 900, (1, 0.93, 0.85), 4)
fill = light("fill", "AREA", (-2.5, -4.5, 2), 250, (0.85, 0.9, 1), 4)
rim = light("rim", "AREA", (4.5, 0.5, 4.5), 300, (1, 1, 1), 2)
spill = light("spill", "POINT", (0, 0.2, 1.9), 0, (1, 0.62, 0.3), 0.4)
moon = light("moon", "AREA", (3, -4, 4), 0, (0.4, 0.5, 1.0), 5)
BASE = [(key, 900), (fill, 250), (rim, 300)]

cam_d = bpy.data.cameras.new("cam")
cam_d.sensor_fit = "VERTICAL"
cam_d.sensor_height = 36
cam_d.lens = 50
cam_d.dof.use_dof = True
cam = bpy.data.objects.new("cam", cam_d)
col.objects.link(cam)
scene.camera = cam


def set_cam(az, el, dist, target, fstop=4.0):
    az, el = math.radians(az), math.radians(el)
    tgt = Vector(target)
    cam.location = tgt + dist * Vector((sin(az) * cos(el), -cos(az) * cos(el), sin(el)))
    cam.rotation_euler = (tgt - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam_d.dof.focus_distance = dist
    cam_d.dof.aperture_fstop = fstop


def cam_path(t):
    # (time, az, el, dist, target)
    K = [
        (0, -18, 12, 6.0, (0, 0, 0.6)),
        (B["hook"][1], 8, 14, 5.4, (0, 0, 0.6)),
        (B["peel"][1], 14, 18, 5.6, (0, 0, 0.6)),
        (B["freeze"][0] + 0.8, 10, 38, 5.4, (0, 0, 0.8)),
        (B["freeze"][1], 4, 30, 5.4, (0, 0, 0.75)),
        (B["punch"][0] + 0.6, 62, 16, 6.2, (0, -0.5, 0.45)),
        (B["punch"][1], 52, 14, 6.2, (0, -0.5, 0.45)),
        (B["paint"][0] + 0.6, 0, 14, 6.6, (0.55, 0, 0.7)),
        (B["paint"][1], -6, 14, 6.6, (0.55, 0, 0.7)),
        (B["light"][0] + 0.6, -10, 14, 7.6, (0, 0, 1.35)),
        (B["light"][1], -4, 14, 6.0, (0, 0, 0.8)),
        (B["reveal"][0] + 1.2, 0, 10, 5.6, (0, 0, 0.7)),
        (B["reveal"][0] + 4.5, 22, 6, 9.5, (-0.4, 0.5, 2.0)),
        (T["total"], 28, 6, 10.5, (-0.5, 0.5, 2.1)),
    ]
    for a, b in zip(K, K[1:]):
        if t <= b[0]:
            k = ease(seg(t, a[0], b[0]))
            return [mix(x, y, k) for x, y in zip(a[1:], b[1:])]
    return K[-1][1:]


TEASE = (2.0, 3.7)


def update(t):
    if TEASE[0] <= t < TEASE[1]:
        k = seg(t, *TEASE)
        update(T["total"] - 0.5)
        set_cam(mix(10, 20, k), 8, mix(8.5, 7.5, k), (-0.3, 0.4, 1.7), 11)
        return
    # can placement
    lift, flip, spin, x = 0.0, 0.0, 0.0, 0.0
    s = 1.0
    if t < B["hook"][1]:
        k = prog(t, "hook", 0, 0.15)
        s = 0.85 + 0.15 * back(k)
        spin = 0.25 * sin(t * 1.5)
        hop = prog(t, "hook", 0.45, 0.62)
        lift = 0.35 * sin(pi * hop)
        spin += 2 * pi * ease(hop) - 0.25 * sin(t * 1.5) * ease(prog(t, "hook", 0.8, 1))

    # label
    pk = ease(prog(t, "peel", 0.0, 0.75))
    fly = ease(prog(t, "peel", 0.6, 1.0))
    label.hide_render = t >= B["peel"][1]
    if not label.hide_render:
        set_label(pk, fly)

    # water
    fillk = ease(prog(t, "freeze", 0.08, 0.5))
    ice = ease(prog(t, "freeze", 0.55, 0.8))
    water.hide_render = fillk <= 0.01 or t > B["paint"][0] + 0.6
    water.scale = (1, 1, max(0.01, (H - 0.17) * fillk))
    wp = bsdf(wmat)
    wp.inputs["Base Color"].default_value = (*mix((0.1, 0.42, 0.85), (0.7, 0.88, 1.0), ice), 1)
    wp.inputs["Roughness"].default_value = mix(0.06, 0.45, ice)
    stream.hide_render = not (0.05 < prog(t, "freeze") < 0.5)
    stream.location = (0.1, 0, 0.1 + (H - 0.2) * fillk)
    fk = prog(t, "freeze", 0.5, 1.0)
    for i, (c, a, r, z) in enumerate(cubes):
        c.hide_render = not (0 < fk < 1)
        aa = a + fk * 2
        c.location = (r * cos(aa), r * sin(aa), z + 0.6 - fk * 0.6)
        c.scale = [max(0.01, sin(pi * fk)) * 1.2] * 3

    # punching
    hk = prog(t, "punch", 0.12, 0.9)
    if t >= B["punch"][0]:
        spin = 2 * pi * hk
    for n, i in enumerate(order):
        holes[i][0].hide_render = hk <= n / NH
    tool_in = ease(prog(t, "punch", 0.0, 0.12)) * (1 - ease(prog(t, "punch", 0.9, 1.0)))
    show(nail, tool_in > 0.01)
    show(hammer, tool_in > 0.01)
    if tool_in > 0.01:
        idx = order[min(NH - 1, int(hk * NH))]
        z = 0.95 + 0.2 * sin(t * 3.1)
        hit = abs(sin(t * pi * 5))
        off = (1 - tool_in) * 3
        nail.location = (off, -R + 0.03 - 0.03 * hit, z)
        nail.rotation_euler = (pi / 2, 0, 0)
        # hammer pivot below, head swings toward the nail
        hammer.location = (off + 0.0, -R - 0.62, z - 0.95)
        hammer.scale = [0.86] * 3
        hammer.rotation_euler = (math.radians(18 * hit), 0, 0)

    # paint
    ptk = ease(prog(t, "paint", 0.25, 0.85))
    lvl = mix(-0.2, H + 0.4, ptk)
    paint.inputs[1].default_value = lvl - 0.06
    paint.inputs[2].default_value = lvl + 0.06
    if t >= B["paint"][0]:
        spin = 2 * pi + 3 * pi * ease(prog(t, "paint", 0.1, 1.0))
    sin_ = ease(prog(t, "paint", 0.1, 0.25)) * (1 - ease(prog(t, "paint", 0.85, 1.0)))
    show(spray, sin_ > 0.01)
    sz = clamp(lvl, 0.2, H) - 0.9
    spray.location = (1.55 + (1 - sin_) * 3, -0.2, max(0.0, sz) + 0.05)
    spray.rotation_euler = (0, math.radians(-12), 0)
    noz = spray.location + Vector((-0.22, 0, 0.9))
    for m_, (ph, u, v) in zip(mist, mist_seed):
        m_.hide_render = not (0 < ptk < 1)
        q = (ph + t * 3) % 1
        tgt = Vector((R * 0.9, u * 0.35, clamp(lvl, 0.1, H) + v * 0.15))
        m_.location = noz.lerp(tgt, q)
        m_.scale = [0.6 + q] * 3

    # tea light + flip
    tk = prog(t, "light", 0.15, 0.4)
    show(tea, tk > 0)
    tea.location = (0, 0, 0)
    tea.scale = [max(0.01, back(tk))] * 3
    on = t > B["light"][0] + (B["light"][1] - B["light"][0]) * 0.4
    flame.hide_render = not on
    up = ease(prog(t, "light", 0.0, 0.3))
    fl = ease(prog(t, "light", 0.4, 0.75))
    down = ease(prog(t, "light", 0.72, 0.95))
    if t >= B["light"][0]:
        lift = 0.95 * up * (1 - down) + 0.1 * sin(pi * fl)
        x = -0.0
        flip = pi * fl
    teal.data.energy = 25 if on and down < 0.9 else 0

    can.location = (x, 0, H / 2 * s + lift)
    can.rotation_euler = Euler((0, flip, spin), "ZYX")
    can.scale = [s] * 3

    # reveal
    dark = ease(prog(t, "reveal", 0.04, 0.14))
    st = ease(prog(t, "reveal", 0.12, 0.4))
    glowk = (0.6 * down if t < B["reveal"][0] else 0.6 + 0.4 * dark)
    bsdf(hole_mat).inputs["Emission Strength"].default_value = 14 * glowk
    for L, e in BASE:
        L.data.energy = e * (1 - dark)
    bg.inputs[1].default_value = mix(0.5, 0.06, dark)
    spill.data.energy = 25 * st
    moon.data.energy = 140 * dark
    for i, (_, g) in enumerate(smats):
        g.inputs[1].default_value = 16 * st * (0.85 + 0.15 * sin(t * 3 + i * 2))
    for o, size, el in stars:
        k = back(seg(st, el / 1.35 * 0.6, el / 1.35 * 0.6 + 0.4))
        o.hide_render = k <= 0.01
        o.scale = [max(size * k, 0.001)] * 3

    az, el, dist, tgt = cam_path(t)
    set_cam(az, el, dist, Vector(tgt) - Vector((0, 0, 0.06 * dist * (1 - dark))), mix(2.8, 11, dark))


# ---------------------------------------------------------------- render
r = scene.render
r.engine = "BLENDER_EEVEE"
r.resolution_x, r.resolution_y = 1080, 1920
r.resolution_percentage = int(opt("--pct", 100))
r.fps = FPS
r.image_settings.file_format = "JPEG"
r.image_settings.quality = 93
ee = scene.eevee
ee.taa_render_samples = int(opt("--samples", 24))
ee.use_raytracing = True
ee.use_fast_gi = True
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
