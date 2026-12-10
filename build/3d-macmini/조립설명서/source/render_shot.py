"""Render one assembly-manual shot (Blender bpy module, Cycles CPU) with LEGO-style lines.

  MANUAL_WORK=<work folder> python3 render_shot.py <work folder>/shots/<key>.json

Mac mini edition: same method as the original manual; the folders come from MANUAL_WORK
(meshes in <work>/meshes, pictures to <work>/img) instead of fixed /tmp paths.

Lines come from the render passes (object index, depth, normal) at 2x resolution, drawn
in numpy and downsampled - new parts: real colours + bold black lines; earlier parts:
light grey "ghost" + thin grey lines. Writes <out>.png and <out>.json (2D arrow/label points)."""
import bpy, sys, os, json, math, fnmatch, time
import numpy as np
from mathutils import Vector, Matrix, Euler
from bpy_extras.object_utils import world_to_camera_view

T0 = time.time()
HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.environ.get("MANUAL_WORK", "/tmp/companion_manual_macmini")
SPEC = json.load(open(sys.argv[1]))
MESH = os.path.join(WORK, "meshes")
IDX = json.load(open(os.path.join(MESH, "index.json")))
OUT = SPEC["out"] if os.path.isabs(SPEC["out"]) else os.path.join(WORK, SPEC["out"])
os.makedirs(os.path.dirname(OUT), exist_ok=True)
RX, RY = SPEC.get("res", [1600, 1200])
SS = SPEC.get("ss", 2)
_K = float(os.environ.get("MANUAL_RES_SCALE", "1"))        # < 1: quick test renders
RX, RY = int(RX * _K), int(RY * _K)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = "CYCLES"
sc.cycles.device = "CPU"
sc.cycles.samples = SPEC.get("samples", 16) if _K >= 1 else max(4, SPEC.get("samples", 16) // 2)
sc.cycles.use_denoising = True
sc.cycles.max_bounces = 4
sc.cycles.diffuse_bounces = 2
sc.cycles.glossy_bounces = 2
sc.cycles.transmission_bounces = 4
sc.cycles.transparent_max_bounces = 8
sc.render.film_transparent = True
sc.render.resolution_x, sc.render.resolution_y = RX * SS, RY * SS
sc.render.resolution_percentage = 100
vl = sc.view_layers[0]
vl.use_pass_z = True
vl.use_pass_normal = True
vl.use_pass_object_index = True


def principled(name, color, rough=0.5, metal=0.0, alpha=1.0, emit=0.0, coat=0.0, spec=0.5):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes.get("Principled BSDF")
    def setin(k, v):
        if k in p.inputs:
            p.inputs[k].default_value = v
    setin("Base Color", (*color, 1.0)); setin("Roughness", rough); setin("Metallic", metal)
    setin("Alpha", alpha); setin("Coat Weight", coat); setin("Specular IOR Level", spec)
    if emit > 0:
        setin("Emission Color", (*color, 1.0)); setin("Emission Strength", emit)
    return m


def srgb2lin(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(((v + 0.055) / 1.055) ** 2.4 if v > 0.04045 else v / 12.92 for v in c)


MATS = {
    "print_dark": principled("print_dark", srgb2lin("#55555b"), 0.55),
    "print_white": principled("print_white", srgb2lin("#f4f4f1"), 0.5),
    "ghost": principled("ghost", srgb2lin("#e4e4e3"), 0.9, emit=0.0, spec=0.2),
    "mirror": principled("mirror", srgb2lin("#9fb4c0"), 0.08, metal=0.3, alpha=0.62),
    "acrylic": principled("acrylic", srgb2lin("#dcecf5"), 0.05, alpha=0.38),
    "lightpipe": principled("lightpipe", srgb2lin("#cfe4f0"), 0.35, alpha=0.92, emit=0.12),
    "rubber": principled("rubber", srgb2lin("#a9a9a4"), 0.85),
    "pcb_green": principled("pcb_green", srgb2lin("#1f7a3e"), 0.45),
    "pcb_blue": principled("pcb_blue", srgb2lin("#2456b0"), 0.45),
    "pcb_black": principled("pcb_black", srgb2lin("#2c2c2e"), 0.45),
    "pcb_black2": principled("pcb_black2", srgb2lin("#3a3a3c"), 0.45),
    "metal": principled("metal", srgb2lin("#cfcfd2"), 0.32, metal=0.85),
    "metal_dark": principled("metal_dark", srgb2lin("#6f7075"), 0.4, metal=0.7),
    "alu": principled("alu", srgb2lin("#9a9ca2"), 0.38, metal=0.8),
    "gold": principled("gold", srgb2lin("#d6aa3c"), 0.35, metal=0.9),
    "usb_blue": principled("usb_blue", srgb2lin("#1e5bd6"), 0.4),
    "plastic_black": principled("plastic_black", srgb2lin("#2e2e30"), 0.5),
    "plastic_dark": principled("plastic_dark", srgb2lin("#47474b"), 0.5),
    "plastic_white": principled("plastic_white", srgb2lin("#ececea"), 0.45),
    "button_white": principled("button_white", srgb2lin("#fbfbf8"), 0.25, coat=0.5),
    "mesh_grey": principled("mesh_grey", srgb2lin("#8c8c90"), 0.6, metal=0.4),
    "screen": principled("screen", srgb2lin("#141418"), 0.12, coat=1.0),
    "foam_white": principled("foam_white", srgb2lin("#f6f6f2"), 0.9),
    "sponge": principled("sponge", srgb2lin("#8e8e88"), 0.95),
    "flock": principled("flock", srgb2lin("#18181a"), 1.0, spec=0.0),
    "relay_blue": principled("relay_blue", srgb2lin("#2f6fe0"), 0.4),
    "term_green": principled("term_green", srgb2lin("#2a9d5a"), 0.45),
    "ziptie": principled("ziptie", srgb2lin("#f2f2ee"), 0.5),
    "led_green": principled("led_green", srgb2lin("#2cff05"), 0.2, emit=0.6, alpha=0.95),
    "led_purple": principled("led_purple", srgb2lin("#bf00ff"), 0.2, emit=0.6, alpha=0.95),
    "led_white": principled("led_white", srgb2lin("#f4f6f8"), 0.2, alpha=0.85),
    "led_red": principled("led_red", srgb2lin("#ff2a1a"), 0.2, emit=0.5, alpha=0.95),
    "glow_green": principled("glow_green", srgb2lin("#2cff05"), 0.3, emit=3.0),
    "glow_purple": principled("glow_purple", srgb2lin("#bf00ff"), 0.3, emit=3.0),
    "glow_white": principled("glow_white", srgb2lin("#ffffff"), 0.3, emit=2.2),
    # Mac mini edition
    "mini_silver": principled("mini_silver", srgb2lin("#c6c8cd"), 0.42, metal=0.35),
    "ribbon": principled("ribbon", srgb2lin("#f1efe6"), 0.5),
    "cable_black": principled("cable_black", srgb2lin("#333336"), 0.5),
    "cable_white": principled("cable_white", srgb2lin("#f2f2ee"), 0.45),
    "cable_blue": principled("cable_blue", srgb2lin("#2f7fe0"), 0.45),
    "cable_grey": principled("cable_grey", srgb2lin("#8d8f96"), 0.5),
    "wire_red": principled("wire_red", srgb2lin("#d8362b"), 0.45),
    "router_yellow": principled("router_yellow", srgb2lin("#f2c230"), 0.45),
    "face": None,
}
MATS["ghost"].node_tree.nodes["Principled BSDF"].inputs["Emission Color"].default_value = (*srgb2lin("#e4e4e3"), 1)
MATS["ghost"].node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 0.35


def face_material(path):
    m = bpy.data.materials.new("face")
    m.use_nodes = True
    nt = m.node_tree
    p = nt.nodes.get("Principled BSDF")
    p.inputs["Base Color"].default_value = (0.01, 0.01, 0.012, 1)
    p.inputs["Roughness"].default_value = 0.12
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(path)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], tex.inputs["Vector"])
    if SPEC.get("face_flip_v"):
        mp.inputs["Scale"].default_value[1] = -1.0
        mp.inputs["Location"].default_value[1] = 1.0
    nt.links.new(tex.outputs["Color"], p.inputs["Emission Color"])
    p.inputs["Emission Strength"].default_value = SPEC.get("face_strength", 2.5)
    return m


# ------------------------------------------------------------------ objects
items = SPEC["items"]
xf = SPEC.get("xform")
if xf:
    piv = Vector(xf.get("pivot", [0, 0, 0]))
    R = Euler([math.radians(a) for a in xf["rot"]], "XYZ").to_matrix().to_4x4()
    M = Matrix.Translation(piv) @ R @ Matrix.Translation(-piv)
else:
    M = Matrix.Identity(4)

objs, new_ids, fit_objs, ctx_ids = [], set(), [], set()
pid = 0
for it in items:
    names = []
    for pat in it["names"]:
        names += sorted([n for n in IDX if fnmatch.fnmatch(n, pat)])
    state = it.get("state", "new")
    if state == "hidden":
        continue
    off = Vector(it.get("offset", [0, 0, 0]))
    L = Matrix.Translation(off)
    if "rot" in it:
        pv = Vector(it.get("pivot", [0, 0, 0]))
        Rl = Euler([math.radians(a) for a in it["rot"]], "XYZ").to_matrix().to_4x4()
        L = Matrix.Translation(off) @ Matrix.Translation(pv) @ Rl @ Matrix.Translation(-pv)
    for n in names:
        bpy.ops.wm.stl_import(filepath=os.path.join(MESH, n + ".stl"))
        ob = bpy.context.selected_objects[0]
        ob.name = n
        sm = bool(IDX[n].get("smooth"))
        for poly in ob.data.polygons:
            poly.use_smooth = sm
        ob.data.materials.clear()
        mat = it.get("mat", IDX[n]["mat"])
        if state == "old":
            mat = "ghost"
            ob.visible_shadow = False
        if mat == "face":
            fp = SPEC["face_image"]
            ob.data.materials.append(face_material(fp if os.path.isabs(fp) else os.path.join(HERE, fp)))
            # planar UVs not needed: generated coords span the bbox
        else:
            ob.data.materials.append(MATS[mat])
        ob.matrix_world = M @ L
        pid += 1
        ob.pass_index = pid
        if state == "new":
            new_ids.add(pid)
        if state == "ctx":
            ctx_ids.add(pid)
        if it.get("fit", True):
            fit_objs.append(ob)
        objs.append(ob)

# ------------------------------------------------------------------ world, lights
world = bpy.data.worlds.new("W"); sc.world = world
bg = world.node_tree.nodes["Background"]
bg.inputs[0].default_value = (1, 1, 1, 1)
bg.inputs[1].default_value = SPEC.get("world", 0.85)


def sun(rot, strength, angle):
    d = bpy.data.lights.new("sun", "SUN"); d.energy = strength; d.angle = math.radians(angle)
    o = bpy.data.objects.new("sun", d); sc.collection.objects.link(o)
    o.rotation_euler = [math.radians(a) for a in rot]
    return o


az = math.radians(SPEC["cam"].get("az", -30))
el = math.radians(SPEC["cam"].get("el", 32))
sun((40, 0, math.degrees(az) - 35), SPEC.get("sun", 2.2), 12)

# ------------------------------------------------------------------ camera (ortho, auto fit)
cdir = Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)))
cam_d = bpy.data.cameras.new("cam")
cam_d.type = "ORTHO"
cam_d.sensor_fit = "HORIZONTAL"
cam_d.clip_start = 1
cam_d.clip_end = 20000
cam = bpy.data.objects.new("cam", cam_d); sc.collection.objects.link(cam)
sc.camera = cam
fwd = -cdir
right = fwd.cross(Vector((0, 0, 1))).normalized()
up = right.cross(fwd).normalized()
pts = []
for ob in fit_objs:
    me = ob.data
    co = np.empty(len(me.vertices) * 3, dtype=np.float64)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    mw = np.array(ob.matrix_world)
    w = co @ mw[:3, :3].T + mw[:3, 3]
    pts.append(w)
extra = SPEC["cam"].get("extra_fit", [])
if extra:
    pts.append(np.array([list(M @ Vector(p)) for p in extra]))
fb = SPEC["cam"].get("fit_box")
if fb:
    x0, y0, z0, x1, y1, z1 = fb
    pts = [np.array([list(M @ Vector((x, y, z))) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)])]
P_ = np.concatenate(pts)
r_ = np.array(right); u_ = np.array(up); f_ = np.array(fwd)
pr, pu, pf = P_ @ r_, P_ @ u_, P_ @ f_
pad = SPEC["cam"].get("pad", 0.06)
w = pr.max() - pr.min(); h = pu.max() - pu.min()
aspect = RX / RY
scale = max(w, h * aspect) * (1 + 2 * pad)
if "scale" in SPEC["cam"]:
    scale = SPEC["cam"]["scale"]
cr, cu = (pr.max() + pr.min()) / 2, (pu.max() + pu.min()) / 2
cr += SPEC["cam"].get("shift_r", 0.0) * scale
cu += SPEC["cam"].get("shift_u", 0.0) * scale
center = Vector(r_ * cr + u_ * cu + f_ * (pf.min() - 3000))
cam.location = center
cam.rotation_euler = fwd.to_track_quat("-Z", "Y").to_euler()
cam_d.ortho_scale = scale

# ------------------------------------------------------------------ render
exr = OUT + "_raw.exr"
try:
    sc.render.image_settings.media_type = "MULTI_LAYER_IMAGE"
except Exception:
    pass
sc.render.image_settings.file_format = "OPEN_EXR_MULTILAYER"
sc.render.image_settings.color_depth = "32"
sc.render.filepath = exr
bpy.ops.render.render(write_still=True)
T1 = time.time()

# ------------------------------------------------------------------ lines
import OpenEXR
from scipy import ndimage
from PIL import Image

CH = {}
with OpenEXR.File(exr) as f:
    for part in f.parts:
        for k, v in part.channels.items():
            CH[k] = np.asarray(v.pixels, dtype=np.float32)
rgba = CH["ViewLayer.Combined"]
nrm = np.dstack([CH["ViewLayer.Normal." + c] for c in "XYZ"])
dep = CH["ViewLayer.Depth.Z"]
ido = np.rint(CH["ViewLayer.Object Index.X"]).astype(np.int32)
if dep.ndim == 3:
    dep = dep[..., 0]
if ido.ndim == 3:
    ido = ido[..., 0]

H, W_ = ido.shape
alpha = rgba[..., 3]
ido[alpha < 0.02] = 0
dep = np.where(ido == 0, 1e6, dep)
is_new = np.isin(ido, list(new_ids)) if new_ids else np.zeros_like(ido, bool)
is_ctx = np.isin(ido, list(ctx_ids)) if ctx_ids else np.zeros_like(ido, bool)

e_id_new = np.zeros((H, W_), bool); e_id_old = np.zeros((H, W_), bool)
e_in_new = np.zeros((H, W_), bool); e_in_old = np.zeros((H, W_), bool)
thr_d = SPEC.get("depth_thr", 1.2) * (scale / (RX * SS)) / 0.11   # scale with pixel size
cos_n = math.cos(math.radians(SPEC.get("crease_deg", 28)))
for axis in (0, 1):
    sl_a = (slice(None, -1), slice(None)) if axis == 0 else (slice(None), slice(None, -1))
    sl_b = (slice(1, None), slice(None)) if axis == 0 else (slice(None), slice(1, None))
    a_id, b_id = ido[sl_a], ido[sl_b]
    diff = a_id != b_id
    newpair = is_new[sl_a] | is_new[sl_b]
    tgt_new = np.zeros((H, W_), bool); tgt_old = np.zeros((H, W_), bool)
    tgt_new[sl_a] = diff & newpair
    tgt_old[sl_a] = diff & ~newpair
    e_id_new |= tgt_new; e_id_old |= tgt_old
    # same-object creases (normal) and steps (depth, second difference)
    same = (~diff) & (a_id > 0)
    dn = (nrm[sl_a] * nrm[sl_b]).sum(-1)
    crease = same & (dn < cos_n)
    e = np.zeros((H, W_), bool); e[sl_a] = crease
    e_in_new |= e & is_new; e_in_old |= e & ~is_new & (ido > 0)
    # depth step
    if axis == 0:
        d2 = np.abs(dep[2:, :] - 2 * dep[1:-1, :] + dep[:-2, :]); same3 = (ido[2:, :] == ido[1:-1, :]) & (ido[1:-1, :] == ido[:-2, :]) & (ido[1:-1, :] > 0)
        e = np.zeros((H, W_), bool); e[1:-1, :] = (d2 > thr_d) & same3
    else:
        d2 = np.abs(dep[:, 2:] - 2 * dep[:, 1:-1] + dep[:, :-2]); same3 = (ido[:, 2:] == ido[:, 1:-1]) & (ido[:, 1:-1] == ido[:, :-2]) & (ido[:, 1:-1] > 0)
        e = np.zeros((H, W_), bool); e[:, 1:-1] = (d2 > thr_d) & same3
    e_in_new |= e & is_new; e_in_old |= e & ~is_new & (ido > 0)


def disk(r):
    y, x = np.ogrid[-math.ceil(r):math.ceil(r) + 1, -math.ceil(r):math.ceil(r) + 1]
    return (x * x + y * y) <= r * r + 0.25


sw = SS / 2.0
L_old = ndimage.binary_dilation(e_id_old | e_in_old, structure=disk(0.75 * sw))
L_new_in = ndimage.binary_dilation(e_in_new, structure=disk(1.3 * sw))
L_new = ndimage.binary_dilation(e_id_new, structure=disk(2.2 * sw))

lin = np.clip(rgba[..., :3], 0, None)
srgb = np.where(lin <= 0.0031308, lin * 12.92, 1.055 * np.power(lin, 1 / 2.4) - 0.055)
srgb = np.clip(srgb * SPEC.get("gain", 1.0), 0, 1)
bgc = np.array(SPEC.get("bg", [1.0, 1.0, 1.0]), np.float32)
a3 = np.clip(alpha, 0, 1)[..., None]
img = srgb * a3 + bgc * (1 - a3)
col_old = np.array([0.62, 0.62, 0.62], np.float32)
col_new = np.array([0.07, 0.07, 0.07], np.float32)
img[L_old] = col_old
if ctx_ids:
    L_ctx = L_old & ndimage.binary_dilation(is_ctx, structure=disk(1.0))
    img[L_ctx] = np.array([0.16, 0.16, 0.17], np.float32)
img[L_new_in] = col_new
img[L_new] = col_new
out = Image.fromarray((img * 255 + 0.5).astype(np.uint8), "RGB")
if SS > 1:
    out = out.reduce(SS)
out.save(OUT + ".png")
# alpha mask of the drawing (for tight cropping in the layout)
mask = (a3[..., 0] > 0.02) | L_new | L_old
mimg = Image.fromarray((mask * 255).astype(np.uint8), "L")
if SS > 1:
    mimg = mimg.reduce(SS)
bbox = mimg.getbbox()

# ------------------------------------------------------------------ 2D points
def proj(p):
    v = M @ Vector(p)
    c = world_to_camera_view(sc, cam, v)
    return [c.x * RX, (1 - c.y) * RY]

res = {"res": [RX, RY], "bbox": bbox, "arrows": [], "labels": [], "render_s": round(T1 - T0, 1), "total_s": round(time.time() - T0, 1)}
for a in SPEC.get("arrows", []):
    res["arrows"].append({**a, "a2": proj(a["a"]), "b2": proj(a["b"])})
for l in SPEC.get("labels", []):
    res["labels"].append({**l, "p2": proj(l["p"])})
json.dump(res, open(OUT + ".json", "w"), indent=1)
os.remove(exr)
print("done", OUT, res["render_s"], res["total_s"])
