"""preview renders for the Mac mini version (bpy 5.3, Cycles). Writes raw PNGs + anchors JSON."""
import os as _os
HERE = _os.path.dirname(_os.path.abspath(__file__))      # scripts/preview
SCRIPTS = _os.path.dirname(HERE)                          # scripts
ROOT = _os.path.dirname(SCRIPTS)                          # 3d-macmini
WORK = _os.environ.get("MACMINI_WORK", "/tmp/companion_macmini_work")  # scratch for renders
import bpy, math, json, os, sys
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view

RM = _os.path.join(WORK, "render_meshes")
OLD = _os.path.join(HERE, "old_pos")
OUT = _os.path.join(WORK, "renders_raw"); os.makedirs(OUT, exist_ok=True)
which = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else ["compare", "cutaway", "rear", "exploded"]
S = 0.001

def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = 48
    sc.cycles.use_denoising = True
    sc.render.threads_mode = "FIXED"; sc.render.threads = 4
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "Medium High Contrast"
    sc.view_settings.exposure = -0.2
    w = bpy.data.worlds.new("W"); sc.world = w; w.use_nodes = True
    bg = w.node_tree.nodes["Background"]; bg.inputs[0].default_value = (0.93, 0.93, 0.92, 1); bg.inputs[1].default_value = 0.42
    return sc

MATS = {}
def mat(name, col, rough=0.5, metal=0.0, trans=0.0, emit=None, emit_s=0.0, alpha=1.0):
    if name in MATS:
        return MATS[name]
    m = bpy.data.materials.new(name); m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*col, 1)
    p.inputs["Roughness"].default_value = rough
    p.inputs["Metallic"].default_value = metal
    p.inputs["Transmission Weight"].default_value = trans
    if emit is not None:
        p.inputs["Emission Color"].default_value = (*emit, 1)
        p.inputs["Emission Strength"].default_value = emit_s
    if alpha < 1.0:
        p.inputs["Alpha"].default_value = alpha
    MATS[name] = m
    return m

def imp(path, material, loc=(0, 0, 0), name=None):
    before = set(bpy.data.objects)
    bpy.ops.wm.stl_import(filepath=path, global_scale=S)
    new = [ob for ob in bpy.data.objects if ob not in before]
    o = new[0]
    o.location = Vector(loc)
    if name: o.name = name
    o.data.materials.clear(); o.data.materials.append(material)
    for poly in o.data.polygons:
        poly.use_smooth = False
    # auto smooth-ish: keep flat (CAD look)
    return o

def floor(z=0.0, col=(0.84, 0.84, 0.83)):
    bpy.ops.mesh.primitive_plane_add(size=6, location=(0, 0, z - 0.0005))
    o = bpy.context.active_object
    o.data.materials.append(mat("Floor", col, 0.8))
    return o

def lights():
    def area(loc, rot, size, power, col=(1, 1, 1)):
        bpy.ops.object.light_add(type="AREA", location=loc, rotation=rot)
        L = bpy.context.active_object; L.data.size = size; L.data.energy = power; L.data.color = col
        return L
    area((0.5, -0.6, 0.9), (math.radians(40), 0, math.radians(35)), 0.9, 22)
    area((-0.7, -0.3, 0.6), (math.radians(60), 0, math.radians(-60)), 0.8, 9)
    area((0.0, 0.8, 0.7), (math.radians(-50), 0, math.radians(180)), 0.8, 8)

def camera(loc, target, lens=50, ortho=None, res=(1800, 1150)):
    sc = bpy.context.scene
    bpy.ops.object.camera_add(location=loc)
    c = bpy.context.active_object
    d = Vector(target) - Vector(loc)
    c.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    if ortho:
        c.data.type = "ORTHO"; c.data.ortho_scale = ortho
    else:
        c.data.lens = lens
    c.data.clip_start = 0.01; c.data.clip_end = 20
    sc.camera = c
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.resolution_percentage = 100
    return c

def anchors_of(points):
    sc = bpy.context.scene
    out = {}
    for k, p in points.items():
        co = world_to_camera_view(sc, sc.camera, Vector(p))
        out[k] = [co.x * sc.render.resolution_x, (1 - co.y) * sc.render.resolution_y]
    return out

def render(name, anchors=None):
    sc = bpy.context.scene
    sc.render.filepath = os.path.join(OUT, name + ".png")
    bpy.ops.render.render(write_still=True)
    if anchors:
        json.dump(anchors_of(anchors), open(os.path.join(OUT, name + ".json"), "w"), indent=1)
    print("rendered", name, flush=True)

PLA = lambda: mat("PLA_black", (0.055, 0.055, 0.058), 0.55)
ALU = lambda: mat("Alu", (0.60, 0.61, 0.63), 0.38, 1.0)
GLASS = lambda: mat("HalfMirror", (0.75, 0.82, 0.88), 0.04, 0.0, 0.92)
DISP = lambda: mat("AMOLED", (0.01, 0.01, 0.012), 0.15)
PCB = lambda: mat("PCB_blue", (0.03, 0.09, 0.33), 0.35)
STEEL = lambda: mat("Steel", (0.6, 0.6, 0.62), 0.3, 1.0)
GREENPCB = lambda: mat("PCB_green", (0.04, 0.22, 0.08), 0.4)
FOOT = lambda: mat("Foot", (0.03, 0.03, 0.03), 0.65)

def led_pipes(loc=(0, 0, 0)):
    # three separate light pipes coloured like the branch LEDs
    import bmesh
    cols = [((0.17, 1.0, 0.02), "LED_exec"), ((0.55, 0.25, 1.0), "LED_audit"), ((1.0, 1.0, 1.0), "LED_jud")]
    xs = (22.0, 42.0, 62.0)
    for (c, n), x in zip(cols, xs):
        bpy.ops.mesh.primitive_cube_add(size=1, location=(loc[0] + x * S, loc[1] + (-70 + 2.6) * S, loc[2] + 62.5 * S))
        o = bpy.context.active_object; o.scale = (5.7 * S, 5.0 * S, 5.7 * S)
        o.data.materials.append(mat(n, c, 0.3, emit=c, emit_s=1.3))

def new_assembly(cut=False, loc=(0, 0, 0), with_inside=True, exploded=None):
    e = exploded or {}
    def L(k):
        dx, dy, dz = e.get(k, (0, 0, 0))
        return (loc[0] + dx, loc[1] + dy, loc[2] + dz)
    sfx = "_cut" if cut else ""
    objs = {}
    objs["base"] = imp(f"{RM}/base{sfx}.stl", PLA(), L("base"), "core_base")
    objs["panel"] = imp(f"{RM}/panel{sfx}.stl", PLA(), L("panel"), "top_panel")
    objs["hood"] = imp(f"{RM}/hood{sfx}.stl", PLA(), L("hood"), "hood")
    objs["hoodback"] = imp(f"{RM}/hoodback{sfx}.stl", PLA(), L("hoodback"), "hood_back")
    objs["mirror"] = imp(f"{RM}/mirror.stl", GLASS(), L("mirror"), "half_mirror")
    if with_inside:
        objs["mini"] = imp(f"{RM}/mini_body.stl", ALU(), L("mini"), "mac_mini")
        imp(f"{RM}/mini_foot.stl", FOOT(), L("mini"), "mac_mini_foot")
        objs["disp"] = imp(f"{RM}/amoled_panel.stl", DISP(), L("disp"), "amoled")
        imp(f"{RM}/amoled_pcb.stl", PCB(), L("disp"), "amoled_pcb")
        imp(f"{RM}/amoled_hdmi.stl", STEEL(), L("disp"), "amoled_hdmi")
        imp(f"{RM}/fpc_adapter.stl", GREENPCB(), L("disp"), "fpc_adapter")
    if not cut:
        imp(f"{RM}/panel_screws.stl", STEEL(), L("panel"), "panel_screws")
    led_pipes(L("base"))
    return objs

def old_assembly(loc=(0, 0, 0)):
    imp(f"{OLD}/core_base_assembly_pos.stl", PLA(), loc, "old_base")
    imp(f"{OLD}/core_top_panel_AMOLED55_assembly_pos.stl", PLA(), loc, "old_panel")
    imp(f"{OLD}/hood_shell_assembly_pos.stl", PLA(), loc, "old_hood")
    imp(f"{OLD}/hood_back_plate_assembly_pos.stl", PLA(), loc, "old_hoodback")
    imp(f"{OLD}/half_mirror_assembly_pos.stl", GLASS(), loc, "old_mirror")
    # old LED height 38
    cols = [((0.17, 1.0, 0.02), "LED_exec"), ((0.55, 0.25, 1.0), "LED_audit"), ((1.0, 1.0, 1.0), "LED_jud")]
    for (c, n), x in zip(cols, (22.0, 42.0, 62.0)):
        bpy.ops.mesh.primitive_cube_add(size=1, location=(loc[0] + x * S, loc[1] + (-70 + 2.6) * S, loc[2] + 38.0 * S))
        o = bpy.context.active_object; o.scale = (5.7 * S, 5.0 * S, 5.7 * S)
        o.data.materials.append(mat(n, c, 0.3, emit=c, emit_s=1.3))

if "compare" in which:
    sc = reset(); MATS.clear(); floor(); lights()
    old_assembly((-0.115, 0, 0)); new_assembly(loc=(0.115, 0, 0))
    camera((0, -2.0, 0.085), (0, 0, 0.085), ortho=0.50, res=(2000, 1050))
    pts = {}
    for side, cx, H, B in (("old", -0.115, 148.0, 56.0), ("new", 0.115, 163.0, 71.0)):
        pts[f"{side}_left_bottom"] = (cx - 0.085, -0.07, 0.0)
        pts[f"{side}_right_bottom"] = (cx + 0.085, -0.07, 0.0)
        pts[f"{side}_right_top"] = (cx + 0.085, -0.07, H * S)
        pts[f"{side}_right_base"] = (cx + 0.085, -0.07, B * S)
        pts[f"{side}_left_top"] = (cx - 0.085, -0.07, H * S)
    render("compare_front", pts)

if "cutaway" in which:
    sc = reset(); MATS.clear(); floor(); lights()
    new_assembly(cut=True)
    camera((0.42, -0.50, 0.33), (0.0, 0.01, 0.068), lens=50, res=(1800, 1300))
    pts = {"mini": (0.03, -0.02, 0.040), "disp": (0.045, -0.015, 0.0655), "hdmi": (-0.012, 0.050, 0.057),
           "slot": (-0.003, 0.069, 0.060), "tongue": (-0.02, 0.0695, 0.0695), "stop": (0.006, -0.063, 0.010),
           "guide": (-0.066, -0.010, 0.012), "grille": (-0.03, -0.07, 0.035), "mirror": (0.0, 0.045, 0.105),
           "led": (0.04, -0.066, 0.0625), "foot": (0.04, 0.0, 0.004)}
    render("cutaway", pts)

if "rear" in which:
    sc = reset(); MATS.clear(); floor(); lights()
    new_assembly()
    camera((-0.33, 0.56, 0.22), (0.0, 0.03, 0.055), lens=50, res=(1800, 1300))
    pts = {"window": (0.0, 0.070, 0.030), "tongue": (0.03, 0.0705, 0.0695), "slot": (0.02, 0.0705, 0.060),
           "power_btn": (-0.050, 0.060, 0.0024), "ports": (0.0, 0.0675, 0.026),
           "rearscrew": (-0.0685, 0.0717, 0.062), "rearscrew2": (0.0685, 0.0717, 0.062), "topscrew": (-0.0775, -0.0625, 0.0727)}
    render("rear", pts)

if "section" in which:
    sc = reset(); MATS.clear(); floor(); lights()
    imp(f"{RM}/base_sec.stl", PLA(), (0, 0, 0), "core_base")
    imp(f"{RM}/panel_sec.stl", PLA(), (0, 0, 0), "top_panel")
    imp(f"{RM}/hood_sec.stl", PLA(), (0, 0, 0), "hood")
    imp(f"{RM}/hoodback_sec.stl", PLA(), (0, 0, 0), "hood_back")
    imp(f"{RM}/mirror_sec.stl", GLASS(), (0, 0, 0), "half_mirror")
    imp(f"{RM}/mini_sec.stl", ALU(), (0, 0, 0), "mac_mini")
    imp(f"{RM}/minifoot_sec.stl", FOOT(), (0, 0, 0), "mac_mini_foot")
    imp(f"{RM}/amoled_panel_sec.stl", DISP(), (0, 0, 0), "amoled")
    imp(f"{RM}/amoled_pcb_sec.stl", PCB(), (0, 0, 0), "amoled_pcb")
    imp(f"{RM}/amoled_hdmi_sec.stl", STEEL(), (0, 0, 0), "amoled_hdmi")
    imp(f"{RM}/fpc_adapter_sec.stl", GREENPCB(), (0, 0, 0), "fpc_adapter")
    imp(f"{RM}/panel_screws_sec.stl", STEEL(), (0, 0, 0), "panel_screws")
    imp(f"{RM}/leds_sec.stl", mat("LED_clear", (0.9, 0.95, 1.0), 0.2), (0, 0, 0), "leds")
    led_pipes((0, 0, 0))
    camera((-0.60, -0.16, 0.12), (0.0, 0.0, 0.080), lens=60, res=(2000, 1500))
    pts = {"mini": (-0.012, 0.0, 0.030), "mini_top": (-0.012, -0.03, 0.0524), "adapter": (-0.012, 0.055, 0.0555),
           "pcb": (-0.012, 0.0, 0.0632), "panel": (-0.012, -0.05, 0.0695), "tongue": (-0.012, 0.0685, 0.0695),
           "slot": (-0.012, 0.0685, 0.060), "mirror": (-0.012, 0.03, 0.11), "hood": (-0.012, -0.0285, 0.15),
           "floor": (-0.012, -0.0, 0.0012), "front": (-0.012, -0.0686, 0.03), "base_top": (-0.012, -0.0686, 0.071),
           "top": (-0.012, -0.03, 0.163), "ground": (-0.012, -0.0686, 0.0), "foot": (-0.012, 0.04, 0.003),
           "exhaust": (-0.012, 0.068, 0.004), "ledbar": (0.016, -0.062, 0.0615), "topscrew": (0.0775, -0.0625, 0.0727)}
    render("section", pts)

if "exploded" in which:
    sc = reset(); MATS.clear(); floor(); lights()
    ex = {"mini": (0, 0, 0.085), "disp": (0, 0, 0.150), "panel": (0, 0, 0.175), "mirror": (0, 0, 0.215),
          "hood": (0, 0, 0.240), "hoodback": (0, 0.07, 0.240)}
    new_assembly(exploded=ex)
    camera((0.50, -0.62, 0.42), (0.0, 0.0, 0.165), lens=50, res=(1700, 1900))
    pts = {"hoodback": (0.06, 0.13, 0.36), "hood": (0.085, -0.03, 0.34), "mirror": (0.075, 0.03, 0.335),
           "panel": (0.08, -0.04, 0.244), "disp": (0.07, -0.01, 0.21), "mini": (0.0635, -0.03, 0.105),
           "base": (0.085, -0.04, 0.035)}
    render("exploded", pts)
