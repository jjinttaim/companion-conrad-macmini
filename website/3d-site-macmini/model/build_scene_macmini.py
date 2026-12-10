"""Build the CompAnIon concept scene, MAC MINI version, in Blender (bpy). All sizes in millimetres.

Usage: python3 -I build_scene_macmini.py -- <tex_dir> <font_dir> <out.blend> <scripts_dir>

This is build/3d-amoled/scripts/build_scene.py (the concept model with the 5.5 inch AMOLED) with the
AI core changed to the Mac mini version, using the numbers of the printed parts in build/3d-macmini
(core base revision 2, top panel revision 3):
  * core base 56 -> 71 mm tall; an Apple Mac mini (M4, 2024: 127 x 127 x 50 mm) stands on its floor
    under the display instead of a Raspberry Pi 5 with its cooler. Hood, half mirror, display and
    top panel are the same parts, 15 mm higher. AI core 170 x 140 x 163 mm.
  * rear wall: one window, 116 mm wide, that shows the Mac mini's back (all its ports). The Pi's LAN,
    USB and USB-C openings and the rear vents are gone.
  * front: the three branch LEDs sit above the Mac mini (z 62.5, x 22 / 42 / 62); the old speaker
    grille is a taller air-intake grille (the Mac mini has its own speaker, the USB speaker is gone).
  * the LED holder hangs from the top panel; the panel is held by two screws from the top (front
    corners) and two from the rear, so the lid lifts off and the Mac mini drops straight in.
  * display sockets face the rear (the display is turned 180 degrees).
  * a small travel router (GL.iNet GL-MT300N-V2 size, 58 x 58 x 25 mm) stands behind the core's left
    corner; one LAN cable links it to the Mac mini. It carries the IoT-only Wi-Fi.
  * the USB link from the judge box ends in a Thunderbolt (USB-C) port on the Mac mini's back.
Not drawn: the leads that run off the plate (Mac mini power cord, the router's WAN and power leads)
and the display cables behind the core. The Mac mini's port shapes and its plan corner radius are
illustrative, not measured. Judge box, camera and demo plate are unchanged.
"""
import math
import os
import sys

import bpy  # noqa: I001  (bpy must be imported before bmesh)
import bmesh
from mathutils import Matrix, Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
TEX = argv[0] if len(argv) > 0 else "/tmp/cm/tex"
FONTS = argv[1] if len(argv) > 1 else "/tmp/cm/fonts"
OUT = argv[2] if len(argv) > 2 else "/tmp/cm/out/CompAnIon_concept_macmini.blend"
SCRIPTS = argv[3] if len(argv) > 3 else os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPTS)

D = bpy.data
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = "METRIC"
scene.unit_settings.length_unit = "MILLIMETERS"
R = math.radians

# ------------------------------------------------------------------ collections
COL = {}


def collection(name, parent=None):
    c = D.collections.new(name)
    (parent or scene.collection).children.link(c)
    COL[name] = c
    return c


for n in ("AI_Core", "Judge_Box", "Target_Camera", "IoT_Router", "Demo_Plate", "Cables", "Cutters", "Anchors", "Studio"):
    collection(n)

# ------------------------------------------------------------------ colour helpers


def lin(c):
    c = c / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def rgb(h, a=1.0):
    h = h.lstrip("#")
    return (lin(int(h[0:2], 16)), lin(int(h[2:4], 16)), lin(int(h[4:6], 16)), a)


# ------------------------------------------------------------------ materials


def _new_mat(name):
    m = D.materials.new(name)
    try:
        m.use_nodes = True
    except Exception:
        pass
    return m


def _principled(m):
    nt = m.node_tree
    p = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
    if out is None:
        out = nt.nodes.new("ShaderNodeOutputMaterial")
    if p is None:
        p = nt.nodes.new("ShaderNodeBsdfPrincipled")
        nt.links.new(p.outputs["BSDF"], out.inputs["Surface"])
    return nt, p, out


def setin(node, key, val):
    if key in node.inputs:
        node.inputs[key].default_value = val


def mat(name, color, rough=0.5, metal=0.0, coat=0.0, emit=None, estr=0.0, spec=None, sss=0.0):
    m = _new_mat(name)
    nt, p, out = _principled(m)
    setin(p, "Base Color", rgb(color))
    setin(p, "Roughness", rough)
    setin(p, "Metallic", metal)
    if coat:
        setin(p, "Coat Weight", coat)
        setin(p, "Coat Roughness", 0.04)
    if emit:
        setin(p, "Emission Color", rgb(emit))
        setin(p, "Emission Strength", estr)
    if spec is not None:
        setin(p, "Specular IOR Level", spec)
    if sss:
        setin(p, "Subsurface Weight", sss)
        setin(p, "Subsurface Radius", (2.0, 2.0, 2.0))
        setin(p, "Subsurface Scale", 0.002)
    m.diffuse_color = rgb(color)
    m.roughness = rough
    return m


def image(name):
    path = os.path.join(TEX, name)
    return D.images.load(path, check_existing=True)


def mat_tex(name, tex, rough=0.5, metal=0.0, coat=0.0):
    m = _new_mat(name)
    nt, p, out = _principled(m)
    t = nt.nodes.new("ShaderNodeTexImage")
    t.image = image(tex)
    nt.links.new(t.outputs["Color"], p.inputs["Base Color"])
    setin(p, "Roughness", rough)
    setin(p, "Metallic", metal)
    if coat:
        setin(p, "Coat Weight", coat)
    return m


def mat_screen(name, tex, strength):
    """Display panel: emission from the face image, masked by viewing angle.
    The mask stands in for a privacy (louver) film: light leaves the panel straight up into the
    half mirror, while a person looking at the panel from a low angle sees black."""
    m = _new_mat(name)
    nt, p, out = _principled(m)
    t = nt.nodes.new("ShaderNodeTexImage")
    t.name = "ScreenImage"
    t.image = image(tex)
    setin(p, "Base Color", (0, 0, 0, 1))
    setin(p, "Roughness", 0.1)
    setin(p, "Specular IOR Level", 0.3)
    nt.links.new(t.outputs["Color"], p.inputs["Emission Color"])
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.5
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = 0.20
    mr.inputs["From Max"].default_value = 0.42
    mr.inputs["To Min"].default_value = 1.0
    mr.inputs["To Max"].default_value = 0.0
    mr.clamp = True
    mul = nt.nodes.new("ShaderNodeMath")
    mul.name = "ScreenStrength"
    mul.operation = "MULTIPLY"
    mul.inputs[1].default_value = strength
    nt.links.new(lw.outputs["Facing"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], mul.inputs[0])
    nt.links.new(mul.outputs["Value"], p.inputs["Emission Strength"])
    m.diffuse_color = (0.02, 0.02, 0.02, 1)
    return m


def mat_mix_clear(name, trans_color, gloss_fac=None, ior=1.49, gloss_rough=0.0):
    """Thin transparent sheet that still lets shadow rays through (Transparent + Glossy mix).
    gloss_fac=None uses Fresnel (clear acrylic), a number gives a fixed reflectance (half mirror)."""
    m = _new_mat(name)
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    tr.inputs["Color"].default_value = trans_color
    gl = nt.nodes.new("ShaderNodeBsdfGlossy")
    gl.inputs["Roughness"].default_value = gloss_rough
    gl.inputs["Color"].default_value = (1, 1, 1, 1)
    mix = nt.nodes.new("ShaderNodeMixShader")
    if gloss_fac is None:
        fr = nt.nodes.new("ShaderNodeFresnel")
        fr.inputs["IOR"].default_value = ior
        nt.links.new(fr.outputs["Fac"], mix.inputs[0])
    else:
        mix.inputs[0].default_value = gloss_fac
    nt.links.new(tr.outputs[0], mix.inputs[1])
    nt.links.new(gl.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    m.diffuse_color = (0.6, 0.65, 0.7, 0.3)
    m.blend_method = "BLEND" if hasattr(m, "blend_method") else None
    return m


M = {}
M["black"] = mat("PLA_Black_Matte", "#141414", rough=0.74, spec=0.22)
M["charcoal"] = mat("PLA_Charcoal_2D2D2D", "#2D2D2D", rough=0.72, spec=0.25)
M["plate"] = mat("Plate_Charcoal_2D2D2D", "#2D2D2D", rough=0.72, spec=0.3)
M["ink"] = mat("Print_Ink_F2F2F2", "#F2F2F2", rough=0.5)
M["muted"] = mat("Print_Muted_A6A6A6", "#A6A6A6", rough=0.5)
M["print_exec"] = mat("Print_Exec_2CFF05", "#2CFF05", rough=0.45)
M["print_black"] = mat("Print_Black", "#050505", rough=0.5)
M["cell_white"] = mat("Cell_Judge_F2F2F2", "#F2F2F2", rough=0.45)
M["cell_exec"] = mat("Cell_Exec_2CFF05", "#2CFF05", rough=0.45)
M["cell_audit"] = mat("Cell_Audit_BF00FF", "#BF00FF", rough=0.45)
M["led_exec"] = mat("LED_Executive", "#1a4d10", rough=0.25, emit="#2CFF05", estr=1.5)
M["led_audit"] = mat("LED_Audit", "#3a0a4d", rough=0.25, emit="#BF00FF", estr=1.5)
M["led_judge"] = mat("LED_Judiciary", "#bdbdbd", rough=0.25, emit="#F2F2F2", estr=1.25)
M["led_power"] = mat("LED_CameraPower", "#bdbdbd", rough=0.25, emit="#F2F2F2", estr=1.25)
M["led_block"] = mat("LED_Blocked", "#4a1414", rough=0.25, emit="#FF4D4D", estr=0.0)
M["led_cam"] = mat("LED_Camera_Status", "#0d1a0d", rough=0.25, emit="#9cff8a", estr=1.5)
M["led_eth_g"] = mat("LED_Ethernet_Green", "#103010", rough=0.3, emit="#3dff3d", estr=1.2)
M["led_eth_a"] = mat("LED_Ethernet_Amber", "#302010", rough=0.3, emit="#ffb030", estr=0.8)
M["screen"] = mat_screen("Screen_AMOLED_5.5inch", "screen_calm.png", 3.4)
image("screen_blocked.png").use_fake_user = True  # only used by set_state("blocked"); keep it in the file
M["halfmirror"] = mat_mix_clear("HalfMirror_Acrylic", (0.5, 0.5, 0.52, 1), gloss_fac=0.42)
M["acrylic"] = mat_mix_clear("Clear_Acrylic", (0.95, 0.96, 0.97, 1), gloss_fac=None, ior=1.49, gloss_rough=0.02)
M["steel"] = mat("Steel_Stainless", "#c9cacc", rough=0.28, metal=1.0)
M["steel_dark"] = mat("Steel_BlackOxide", "#2a2a2a", rough=0.4, metal=1.0)
M["alu"] = mat("Aluminium_Anodised", "#b9bbbf", rough=0.32, metal=1.0)
M["pcb_green"] = mat("PCB_Green", "#1b5a2e", rough=0.32, spec=0.6)
M["pcb_black"] = mat("PCB_Black", "#151515", rough=0.3, spec=0.6)
M["pcb_blue"] = mat("PCB_Blue", "#16367c", rough=0.32, spec=0.6)
M["pcb_led"] = mat("PCB_LEDBoard", "#1b5a2e", rough=0.32)
M["relay_blue"] = mat("Relay_Blue", "#2457d0", rough=0.5)
M["relay_top"] = mat_tex("Relay_Top_Label", "relay_top.png", rough=0.5)
M["terminal_blue"] = mat("Terminal_Blue", "#2a68d8", rough=0.45)
M["gold"] = mat("Gold_Pins", "#e2b24c", rough=0.22, metal=1.0)
M["plastic_black"] = mat("Plastic_Black", "#0d0d0d", rough=0.4)
M["plastic_white"] = mat("Plastic_White", "#efefef", rough=0.38)
M["plastic_beige"] = mat("Plastic_Beige", "#e7dcc2", rough=0.45)
M["nylon"] = mat("Nylon_White", "#e9e6dc", rough=0.55)
M["brass"] = mat("Brass", "#c2a85a", rough=0.3, metal=1.0)
M["chip"] = mat("IC_Black", "#1a1a1a", rough=0.45)
M["usb_blue"] = mat("USB3_Tongue_Blue", "#1f5fd6", rough=0.4)
M["hole"] = mat("Opening_Dark", "#020202", rough=0.9)
M["button_cap"] = mat("Button_Cap", "#ececea", rough=0.38, emit="#ffffff", estr=0.0, sss=0.3)
M["button_white"] = mat("Button_Flange_White", "#e8e8e6", rough=0.45)
M["cam_white"] = mat("Camera_White", "#e6e6e4", rough=0.4, spec=0.45)
M["cam_face"] = mat("Camera_Face_GlossBlack", "#040404", rough=0.05, coat=1.0)
M["lens"] = mat("Lens_Glass", "#06080e", rough=0.02, coat=1.0, spec=0.8)
M["rubber"] = mat("Rubber_Black", "#0a0a0a", rough=0.92, spec=0.2)
M["cable_black"] = mat("Cable_Black", "#121212", rough=0.45)
M["cable_white"] = mat("Cable_White", "#ececea", rough=0.42)
M["wire_grey"] = mat("Wire_Grey", "#7a7a7a", rough=0.45)
M["wire_white"] = mat("Wire_White", "#e6e6e6", rough=0.45)
M["wire_black"] = mat("Wire_Black", "#111111", rough=0.45)
M["seal_strip"] = mat_tex("Seal_Strip", "seal_strip.png", rough=0.35)
M["seal_dot"] = mat_tex("Seal_Dot", "seal_dot.png", rough=0.35)
M["wroom"] = mat_tex("ESP32_Module_Top", "wroom.png", rough=0.5, metal=0.5)
M["shield"] = mat("Module_Shield_Metal", "#b4b6ba", rough=0.5, metal=1.0)
M["perfboard"] = mat_tex("Perfboard", "perfboard.png", rough=0.55)
M["backdrop"] = mat("Studio_Backdrop", "#2b2b2b", rough=0.85, spec=0.2)
M["silk"] = mat("Silkscreen_White", "#e8e8e8", rough=0.5)
# Mac mini version
M["mini_alu"] = mat("MacMini_Aluminium", "#d2d3d6", rough=0.4, metal=0.9)
M["router_yellow"] = mat("Router_Yellow", "#e3b100", rough=0.55, spec=0.35)
M["router_white"] = mat("Router_White", "#ecece8", rough=0.5)
M["cable_grey"] = mat("Cable_Grey", "#8a8a8a", rough=0.45)
M["led_epoxy"] = mat("LED_Epoxy_Clear", "#d8dcd8", rough=0.2)
M["led_status"] = mat("LED_Router_Status", "#10301a", rough=0.3, emit="#7dff9a", estr=0.9)

# ------------------------------------------------------------------ geometry helpers


def empty(name, parent=None, loc=(0, 0, 0), rot=(0, 0, 0), coll=None, explode=None, size=10):
    ob = D.objects.new(name, None)
    ob.empty_display_size = size
    ob.empty_display_type = "PLAIN_AXES"
    (coll or scene.collection).objects.link(ob)
    ob.parent = parent
    ob.location = Vector(loc)
    ob.rotation_euler = [R(a) for a in rot]
    if explode is not None:
        ob["explode"] = list(explode)
        ob["base_loc"] = list(loc)
    return ob


def link(ob, parent, loc, rot, coll):
    coll.objects.link(ob)
    ob.parent = parent
    ob.location = Vector(loc)
    ob.rotation_euler = [R(a) for a in rot]
    return ob


def obj(name, bm, parent, coll, mats, loc=(0, 0, 0), rot=(0, 0, 0), smooth=False, sharp=None):
    me = D.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for m_ in (mats if isinstance(mats, (list, tuple)) else [mats]):
        me.materials.append(m_)
    if smooth:
        me.shade_smooth()
        if sharp is not None:
            me.set_sharp_from_angle(angle=R(sharp))
    ob = D.objects.new(name, me)
    return link(ob, parent, loc, rot, coll)


def bm_box(sx, sy, sz, c=(0, 0, 0), bm=None, mat_index=0):
    own = bm is None
    if own:
        bm = bmesh.new()
    res = bmesh.ops.create_cube(bm, size=1.0)
    verts = res["verts"]
    for v in verts:
        v.co = Vector((v.co.x * sx + c[0], v.co.y * sy + c[1], v.co.z * sz + c[2]))
    if mat_index:
        faces = {f for v in verts for f in v.link_faces}
        for f in faces:
            f.material_index = mat_index
    return bm


def bm_cyl(r, h, c=(0, 0, 0), seg=48, r2=None, bm=None, axis="Z", mat_index=0):
    own = bm is None
    if own:
        bm = bmesh.new()
    rot = Matrix.Identity(4)
    if axis == "X":
        rot = Matrix.Rotation(R(90), 4, "Y")
    elif axis == "Y":
        rot = Matrix.Rotation(R(90), 4, "X")
    mtx = Matrix.Translation(c) @ rot
    res = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=seg, radius1=r,
                                radius2=(r if r2 is None else r2), depth=h, matrix=mtx)
    if mat_index:
        faces = {f for v in res["verts"] for f in v.link_faces}
        for f in faces:
            f.material_index = mat_index
    return bm


def bevel_edges(bm, pred, offset, segments=1, profile=0.5):
    bm.edges.ensure_lookup_table()
    edges = [e for e in bm.edges if pred(e)]
    if edges:
        bmesh.ops.bevel(bm, geom=edges, offset=offset, offset_type="OFFSET", segments=segments,
                        profile=profile, affect="EDGES", clamp_overlap=True)


def e_axis(e, axis):
    a, b = e.verts[0].co, e.verts[1].co
    d = b - a
    idx = {"X": 0, "Y": 1, "Z": 2}[axis]
    others = [i for i in range(3) if i != idx]
    return abs(d[idx]) > 1e-6 and all(abs(d[i]) < 1e-6 for i in others)


def mod_weighted_normal(ob):
    """keep big flat faces flat on smooth-shaded rounded boxes (Mac mini, router)"""
    m = ob.modifiers.new("WeightedNormal", "WEIGHTED_NORMAL")
    m.keep_sharp = True
    m.weight = 100
    return m


def mod_bevel(ob, width, seg=1, angle=30.0):
    m = ob.modifiers.new("Chamfer", "BEVEL")
    m.width = width
    m.segments = seg
    m.limit_method = "ANGLE"
    m.angle_limit = R(angle)
    return m


CUT_COLS = {}


def cutter_col(name):
    if name not in CUT_COLS:
        CUT_COLS[name] = collection(name, COL["Cutters"])
    return CUT_COLS[name]


def mod_bool(ob, colname):
    m = ob.modifiers.new("Cut_" + colname, "BOOLEAN")
    m.operation = "DIFFERENCE"
    m.operand_type = "COLLECTION"
    m.collection = cutter_col(colname)
    try:
        m.solver = "EXACT"
    except Exception:
        pass
    return m


def cutter(colname, bm, parent, loc=(0, 0, 0), rot=(0, 0, 0), name="cut"):
    me = D.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = D.objects.new(name, me)
    link(ob, parent, loc, rot, cutter_col(colname))
    ob.hide_render = True
    ob.display_type = "WIRE"
    return ob


def plane(name, sx, sy, parent, coll, material, loc=(0, 0, 0), rot=(0, 0, 0), uv=(0, 0, 1, 1), uv_rot=0):
    bm = bmesh.new()
    pts = [(-sx / 2, -sy / 2), (sx / 2, -sy / 2), (sx / 2, sy / 2), (-sx / 2, sy / 2)]
    vs = [bm.verts.new((x, y, 0)) for x, y in pts]
    f = bm.faces.new(vs)
    layer = bm.loops.layers.uv.new("UVMap")
    u0, v0, u1, v1 = uv
    corners = [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
    corners = corners[uv_rot:] + corners[:uv_rot]
    for loop, c in zip(f.loops, corners):
        loop[layer].uv = c
    return obj(name, bm, parent, coll, material, loc, rot)


def disc(name, r, parent, coll, material, loc=(0, 0, 0), rot=(0, 0, 0), seg=48):
    bm = bmesh.new()
    vs = [bm.verts.new((r * math.cos(2 * math.pi * i / seg), r * math.sin(2 * math.pi * i / seg), 0)) for i in range(seg)]
    f = bm.faces.new(vs)
    layer = bm.loops.layers.uv.new("UVMap")
    for loop in f.loops:
        co = loop.vert.co
        loop[layer].uv = (co.x / (2 * r) + 0.5, co.y / (2 * r) + 0.5)
    return obj(name, bm, parent, coll, material, loc, rot)


def arc_strip(bm, cx, cy, r, w, a0, a1, seg=24, z=0.0):
    inner, outer = r - w / 2, r + w / 2
    vi, vo = [], []
    for i in range(seg + 1):
        a = R(a0 + (a1 - a0) * i / seg)
        vi.append(bm.verts.new((cx + inner * math.cos(a), cy + inner * math.sin(a), z)))
        vo.append(bm.verts.new((cx + outer * math.cos(a), cy + outer * math.sin(a), z)))
    for i in range(seg):
        bm.faces.new((vi[i], vi[i + 1], vo[i + 1], vo[i]))


FONT = {
    "sans_sb": D.fonts.load(os.path.join(FONTS, "IBMPlexSans-SemiBold.ttf")),
    "sans_b": D.fonts.load(os.path.join(FONTS, "IBMPlexSans-Bold.ttf")),
    "mono": D.fonts.load(os.path.join(FONTS, "IBMPlexMono-Medium.ttf")),
    "mono_sb": D.fonts.load(os.path.join(FONTS, "IBMPlexMono-SemiBold.ttf")),
}

FRONT, REAR, LEFT, RIGHT, TOP = (90, 0, 0), (90, 0, 180), (90, 0, -90), (90, 0, 90), (0, 0, 0)


def text(name, body, size, parent, coll, material, loc, rot=TOP, font="mono", align="CENTER",
         valign="CENTER", spacing=1.0, extrude=0.0, mats=None, char_mats=None):
    cu = D.curves.new(name, "FONT")
    cu.body = body
    cu.font = FONT[font]
    cu.size = size
    cu.align_x = align
    cu.align_y = valign
    cu.space_character = spacing
    cu.extrude = extrude
    cu.materials.append(material)
    if mats:
        for m_ in mats:
            cu.materials.append(m_)
    if char_mats:
        for i, mi in char_mats.items():
            cu.body_format[i].material_index = mi
    ob = D.objects.new(name, cu)
    return link(ob, parent, loc, rot, coll)


def anchor(name, parent, loc, label, side="R", views=("exploded",)):
    ob = empty("ANCHOR_" + name, parent, loc, coll=COL["Anchors"], size=4)
    ob["label"] = label
    ob["side"] = side
    ob["views"] = ",".join(views)
    ob.hide_render = True
    return ob


# shared meshes -----------------------------------------------------------------

def mesh_from_bm(name, bm, mats):
    me = D.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for m_ in mats:
        me.materials.append(m_)
    return me


def make_screw_mesh(r=2.8, h=1.5, name="Screw_ButtonHead_M3"):
    bm = bm_cyl(r, h, c=(0, 0, h / 2), seg=32)
    bevel_edges(bm, lambda e: all(abs(v.co.z - h) < 1e-6 for v in e.verts), min(0.6, h * 0.45), segments=2)
    bm_cyl(r * 0.42, 0.25, c=(0, 0, h + 0.05), seg=6, bm=bm, mat_index=1)
    me = mesh_from_bm(name, bm, [M["steel"], M["hole"]])
    me.shade_smooth()
    me.set_sharp_from_angle(angle=R(40))
    return me


SCREW_M3 = make_screw_mesh()
SCREW_M25 = make_screw_mesh(2.3, 1.2, "Screw_ButtonHead_M2_5")
SCREW_FLAT = make_screw_mesh(2.0, 0.3, "Screw_Flat_M2")


def screw(mesh, parent, coll, loc, rot=TOP, name="Screw"):
    ob = D.objects.new(name, mesh)
    return link(ob, parent, loc, rot, coll)


def make_foot_mesh(r=6.0, h=2.5, name="Rubber_Foot"):
    bm = bm_cyl(r, h, c=(0, 0, -h / 2), seg=32)
    bevel_edges(bm, lambda e: all(abs(v.co.z + h) < 1e-6 for v in e.verts), 0.8, segments=2)
    me = mesh_from_bm(name, bm, [M["rubber"]])
    me.shade_smooth()
    me.set_sharp_from_angle(angle=R(40))
    return me


FOOT = make_foot_mesh()
FOOT_BIG = make_foot_mesh(9.0, 3.0, "Rubber_Foot_Plate")

# ------------------------------------------------------------------ root & layout
ROOT = empty("COMPANION_ROOT (mm)", None, (0, 0, 0), size=100)
ROOT.scale = (0.001, 0.001, 0.001)

CORE_O = (-160.0, 10.0, 12.5)
JUDGE_O = (55.0, -20.0, 12.5)
CAM_O = (215.0, 55.0, 10.0)
CAM_ROT = -25.0

# =================================================================== AI CORE (Mac mini version)
# Same numbers as the printed parts in build/3d-macmini (core base revision 2, top panel revision 3).
BH = 71.0                     # base height (was 56): the Mac mini is 50 mm tall and stands under the display
DZ = BH - 56.0                # 15: everything above the base moves up by this much
FLOOR = 3.0                   # floor thickness of the concept shell
MINI_W, MINI_D, MINI_H = 127.0, 127.0, 50.0   # Apple Mac mini (M4, 2024): 5.0 x 5.0 x 2.0 in
MINI_R = 16.0                 # plan corner radius: NOT measured, assumed (same value as the print dummy)
MINI_Y1 = 67.0                # back face flush with the inside of the rear wall
MINI_Y0 = MINI_Y1 - MINI_D    # -60
MINI_YC = (MINI_Y0 + MINI_Y1) / 2
MINI_Z0 = FLOOR
MINI_TOP = MINI_Z0 + MINI_H   # 53
LED_X = (22.0, 42.0, 62.0)    # EXECUTIVE / AUDIT / JUDICIARY (was 6, 32, 58)
LED_Z = 62.5                  # above the Mac mini (was 38)
LABEL_Z = LED_Z - 8.0         # 54.5
RWIN_HX = 58.0                # rear window x = -58 .. 58 (narrower than the Mac mini: it cannot slide out)
# illustrative rear ports of the Mac mini, left to right seen from BEHIND: power, LAN, HDMI, Thunderbolt x 3
# (x in core coordinates, so +x is on the left when you stand behind it). Not measured.
MINI_PORT_Z = MINI_Z0 + 25.0
MINI_PWR_X, MINI_LAN_X, MINI_HDMI_X = 40.0, 22.0, 2.5
MINI_TB_X = (-17.0, -30.0, -43.0)

C = COL["AI_Core"]
core = empty("AI_CORE", ROOT, CORE_O, coll=C, size=30)
g_shell = empty("CORE_BaseShell", core, coll=C)
g_mini = empty("CORE_MacMini", core, coll=C, explode=(0, 0, 80))
g_disp = empty("CORE_Display", core, coll=C, explode=(0, 0, 98))
g_top = empty("CORE_TopPanel", core, coll=C, explode=(0, 0, 122))
g_glass = empty("CORE_HalfMirror", core, coll=C, explode=(0, 0, 138))
g_hood = empty("CORE_Hood", core, coll=C, explode=(0, 0, 245))

# --- base shell 170 x 140 x 71
bm = bm_box(170, 140, BH, (0, 0, BH / 2))
shell = obj("Core_Base_Shell", bm, g_shell, C, M["black"])
mod_bool(shell, "CUT_core_shell")
mod_bevel(shell, 0.7)
CC = "CUT_core_shell"
cutter(CC, bm_box(164, 134, BH + 4, (0, 0, FLOOR + (BH + 4) / 2)), g_shell, name="cav")
for i in range(13):  # front air-intake grille (the Mac mini pulls air in at the front and sides of its foot)
    cutter(CC, bm_box(2.2, 8, 47, (-28 + (i - 6) * 4.4, -70, 32.5)), g_shell, name=f"grille{i}")
for x in LED_X:  # branch LED windows
    cutter(CC, bm_box(6.2, 8, 6.2, (x, -70, LED_Z)), g_shell, name=f"led{int(x)}")
# rear window: the whole back of the Mac mini, cut from the floor up to the top of the wall
# (the top panel's rear tab closes the top 3 mm)
cutter(CC, bm_box(2 * RWIN_HX, 8, BH + 2 - FLOOR, (0, 70, (FLOOR + BH + 2) / 2)), g_shell, name="rear_window")
for sx in (-85, 85):  # low intake slots on the front half of both side walls
    for i in range(12):
        cutter(CC, bm_box(8, 2.4, 30, (sx, -50 + i * 5.0, 25)), g_shell, name=f"svent{sx}_{i}")

# feet
for x in (-70, 70):
    for y in (-55, 55):
        link(D.objects.new("Core_Foot", FOOT), g_shell, (x, y, 0), TOP, C)

# front printing
LABELS = (("EXECUTIVE", LED_X[0]), ("AUDIT", LED_X[1]), ("JUDICIARY", LED_X[2]))
for lab, x in LABELS:
    text("Core_Label_" + lab, lab, 3.0, g_shell, C, M["muted"], (x, -70.06, LABEL_Z), FRONT, font="mono_sb")
text("Core_Wordmark", "CompAnIon", 10.0, g_shell, C, M["ink"], (32, -70.06, 14.0), FRONT, font="sans_b",
     spacing=0.98, mats=[M["print_exec"]], char_mats={4: 1, 6: 1})
# light pipes glued into the front wall (the LEDs themselves hang from the top panel)
for (lab, x), mm in zip(LABELS, (M["led_exec"], M["led_audit"], M["led_judge"])):
    obj("LED_Pipe_" + lab, bm_box(5.8, 4.2, 5.8, (x, -68.25, LED_Z)), g_shell, C, mm)
# the two panel screws that go in from the rear (M3 x 10, through the wall posts beside the window)
for sx in (-68.5, 68.5):
    screw(SCREW_M3, g_shell, C, (sx, 70, 62), (-90, 0, 0), name="Core_Rear_Screw")
anchor("leds", g_shell, (62, -70, LED_Z), "Branch LEDs: Executive, Audit, Judiciary", "R")
anchor("base", g_shell, (85, -30, 25), "Base 71 mm: intake grille (front), Mac mini window (rear)", "R")

# --- Apple Mac mini (M4, 2024) standing on the floor, back face at the rear window
b = bm_box(MINI_W, MINI_D, MINI_H - 4.0, (0, MINI_YC, MINI_Z0 + 4.0 + (MINI_H - 4.0) / 2))
bevel_edges(b, lambda e: e_axis(e, "Z"), MINI_R, segments=12)
bevel_edges(b, lambda e: all(abs(v.co.z - MINI_TOP) < 1e-4 for v in e.verts), 2.0, segments=5)
bevel_edges(b, lambda e: all(abs(v.co.z - (MINI_Z0 + 4.0)) < 1e-4 for v in e.verts), 1.0, segments=2)
mini = obj("MacMini_Body", b, g_mini, C, M["mini_alu"], smooth=True, sharp=40)
mod_weighted_normal(mini)
# round foot with the air path (in at the front and sides, out at the rear)
obj("MacMini_Foot", bm_cyl(56.0, 4.4, (0, MINI_YC, MINI_Z0 + 2.2), seg=72), g_mini, C, M["plastic_black"], smooth=True, sharp=40)
# rear ports (illustrative)
yb = MINI_Y1 + 0.05
obj("MacMini_Port_Power", bm_cyl(7.0, 0.4, (MINI_PWR_X, yb, MINI_PORT_Z - 1.0), seg=40, axis="Y"), g_mini, C, M["hole"])
obj("MacMini_Port_Power_Pin", bm_cyl(4.6, 0.5, (MINI_PWR_X, yb + 0.05, MINI_PORT_Z - 1.0), seg=32, axis="Y"), g_mini, C, M["plastic_black"])
obj("MacMini_Port_LAN", bm_box(16.0, 0.4, 13.5, (MINI_LAN_X, yb, MINI_PORT_Z - 0.25)), g_mini, C, M["hole"])
obj("MacMini_Port_HDMI", bm_box(15.0, 0.4, 6.0, (MINI_HDMI_X, yb, MINI_PORT_Z)), g_mini, C, M["hole"])
for i, x in enumerate(MINI_TB_X):
    b = bm_box(9.0, 0.4, 3.4, (0, 0, 0))
    bevel_edges(b, lambda e: e_axis(e, "Y"), 1.5, segments=4)
    obj(f"MacMini_Port_TB{i + 1}", b, g_mini, C, M["hole"], loc=(x, yb, MINI_PORT_Z))
# front: two USB-C ports, headphone jack, status light (illustrative)
yf = MINI_Y0 - 0.05
for i, x in enumerate((-40.0, -26.0)):
    b = bm_box(9.0, 0.4, 3.4, (0, 0, 0))
    bevel_edges(b, lambda e: e_axis(e, "Y"), 1.5, segments=4)
    obj(f"MacMini_Front_USB-C{i + 1}", b, g_mini, C, M["hole"], loc=(x, yf, MINI_PORT_Z))
obj("MacMini_Front_Jack", bm_cyl(1.9, 0.4, (-12.0, yf, MINI_PORT_Z), seg=24, axis="Y"), g_mini, C, M["hole"])
obj("MacMini_Front_Light", bm_cyl(0.7, 0.4, (48.0, yf, MINI_PORT_Z), seg=16, axis="Y"), g_mini, C, M["plastic_white"])
anchor("macmini", g_mini, (-63.5, 0, 30), "Apple Mac mini (M4): runs the central AI and the auditor", "L")

# --- top panel (deck + screen window), now at z 68 .. 71
bm = bm_box(163.6, 133.6, 3, (0, 0, BH - 1.5))
top = obj("Core_Top_Panel", bm, g_top, C, M["black"])
mod_bool(top, "CUT_core_top")
mod_bevel(top, 0.5)
cutter("CUT_core_top", bm_box(124, 70.4, 6, (0, 27, BH - 1.5)), g_top, name="screen_window")
for x in (-77.5, 77.5):  # two M3 x 12 from the top at the front corners
    screw(SCREW_M3, g_top, C, (x, -62.5, BH), name="Core_Top_Screw")
# rear tab: closes the top 3 mm of the base's rear window, flush with the outside of the wall
obj("Core_Top_Panel_RearTab", bm_box(2 * RWIN_HX - 0.6, 3.6, 3, (0, 68.2, BH - 1.5)), g_top, C, M["black"])
# LED holder bar under the front edge (comes down behind the front wall with the panel) + the three 5 mm LEDs
obj("Core_LED_Holder", bm_box(52.0, 7.4, 11.0, (42.0, -60.9, BH - 3.0 - 5.0)), g_top, C, M["black"])
for x in LED_X:
    obj("Core_LED_5mm", bm_cyl(2.9, 1.0, (x, -56.9, LED_Z), seg=24, axis="Y"), g_top, C, M["led_epoxy"])
    bm = bmesh.new()
    for dx in (-1.27, 1.27):
        bm_box(0.5, 6.0, 0.5, (x + dx, -53.4, LED_Z), bm=bm)
    obj("Core_LED_Legs", bm, g_top, C, M["steel"])

# --- display (Waveshare 5.5inch HDMI AMOLED, WS-16103): outline 140.40 x 74.76 mm, corners r4,
#     active 121.76 x 68.70 mm (9.32 / 3.03 mm borders), AMOLED + PCB 4.8 mm thick, 1920 x 1080 landscape.
#     Mac mini version: the display is turned 180 degrees, so the sockets on the back of its PCB sit
#     along the REAR long edge and the plugs go in from behind, through the opening above the Mac mini.
def amoled_box(sx, sy, sz, c, r):
    b = bm_box(sx, sy, sz, c)
    bevel_edges(b, lambda e: e_axis(e, "Z"), r, segments=4)
    return b


obj("Display_PCB_Blue", amoled_box(132.0, 71.5, 1.6, (-0.7, 26.7, 48.4 + DZ), 2.0), g_disp, C, M["pcb_blue"])
obj("Display_AMOLED_Panel", amoled_box(140.4, 74.76, 1.7, (0, 27, 50.85 + DZ), 4.0), g_disp, C, M["pcb_black"])
obj("Display_Glass", amoled_box(140.4, 74.76, 0.7, (0, 27, 52.05 + DZ), 4.0), g_disp, C, M["cam_face"])
plane("Display_Active_122x69", 121.76, 68.70, g_disp, C, M["screen"], (0, 27, 52.42 + DZ))
# back side parts (hang below the PCB): full-size HDMI, power micro USB, audio jack, touch micro USB
obj("Display_HDMI_Socket", bm_box(15.0, 12.7, 6.2, (-12.0, 49.75, 44.5 + DZ)), g_disp, C, M["steel"])
obj("Display_microUSB_Power", bm_box(7.5, 5.5, 3.0, (-32.0, 51.6, 46.1 + DZ)), g_disp, C, M["steel"])
obj("Display_Audio_Jack", bm_box(6.0, 12.0, 5.0, (10.6, 49.0, 45.1 + DZ)), g_disp, C, M["plastic_black"])
obj("Display_microUSB_Touch", bm_box(5.5, 7.5, 3.0, (44.2, 8.0, 46.1 + DZ)), g_disp, C, M["steel"])
# held against the underside of the top panel by a black VHB foam-tape frame around the window
bm = bm_box(139, 74, 0.55, (0, 27, 52.7 + DZ))
obj("Display_VHB_Tape", bm, g_disp, C, M["rubber"])
mod_bool(D.objects["Display_VHB_Tape"], "CUT_vhb")
cutter("CUT_vhb", bm_box(125, 71, 2.0, (0, 27, 52.7 + DZ)), g_disp, name="vhb_inner")

# --- hood (Pepper's ghost box): outer 170 x 100 x 92, top corners r12 like the logo screen
bm = bm_box(170, 100, 92, (0, 20, 102 + DZ))
bevel_edges(bm, lambda e: e_axis(e, "Y") and all(abs(v.co.z - (148 + DZ)) < 1e-4 for v in e.verts), 12.0, segments=8)
hood = obj("Core_Hood", bm, g_hood, C, M["black"])
mod_bool(hood, "CUT_core_hood")
mod_bevel(hood, 0.8)
cutter("CUT_core_hood", bm_box(162, 92, 94, (0, 20, 97 + DZ)), g_hood, name="hood_cavity")
b = bm_box(144, 12, 72, (0, 0, 0))
bevel_edges(b, lambda e: e_axis(e, "Y"), 6.0, segments=6)
cutter("CUT_core_hood", b, g_hood, loc=(0, -30, 102 + DZ), name="hood_window")
for sx, rot in ((-85, LEFT), (85, RIGHT)):
    for y in (-18, 58):
        screw(SCREW_M3, g_hood, C, (sx, y, 63 + DZ), (0, -90 if sx < 0 else 90, 0), name="Hood_Screw")
# glass guide rails (groove each side of the half mirror)
gdir = Vector((0, -1, 1)).normalized()
gn = Vector((0, 1, 1)).normalized()
gmid = Vector((0, 19, 100.5 + DZ))
for sx in (-79.5, 79.5):
    for side in (-1, 1):
        c = gmid + gn * (side * 1.9)
        obj("Hood_Glass_Rail", bm_box(3, 116, 2.4, (0, 0, 0)), g_hood, C, M["charcoal"],
            loc=(sx, c.y, c.z), rot=(-45, 0, 0))
anchor("hood", g_hood, (85, 30, 130 + DZ), "Hood: black PLA, top corners r12 like the logo screen", "R")
# rating label on the back of the hood (the base's rear wall is now the Mac mini's window)
plane("Core_Rating_Label", 50, 9, g_hood, C, M["charcoal"], (36, 70.04, BH + 12.0), (90, 0, 180))
text("Core_Rating_1", "CompAnIon AI CORE  CA-01M", 2.0, g_hood, C, M["ink"], (36, 70.08, BH + 13.8), REAR)
text("Core_Rating_2", "MAC MINI INSIDE  100-240V AC", 1.7, g_hood, C, M["muted"], (36, 70.08, BH + 10.1), REAR)

# black flocking liner inside the hood (absorbs stray light so only the reflection shows)
M_flock = mat("Flocking_Black_Velvet", "#030303", rough=1.0, spec=0.05)
plane("Hood_Flock_Back", 161, 87, g_hood, C, M_flock, (0, 65.9, 100.5 + DZ), (90, 0, 0))
plane("Hood_Flock_Top", 161, 91, g_hood, C, M_flock, (0, 20, 143.9 + DZ), (180, 0, 0))
for sx in (-80.9, 80.9):
    plane("Hood_Flock_Side", 91, 87, g_hood, C, M_flock, (sx, 20, 100.5 + DZ), (90, 0, 90 if sx < 0 else -90))

# --- half mirror acrylic (45 degrees)
plane("HalfMirror_Acrylic_160x123", 160, 122.6, g_glass, C, M["halfmirror"], (0, 19, 100.5 + DZ), (-45, 0, 0))
anchor("glass", g_glass, (80, 19, 100.5 + DZ), "Half-mirror acrylic at 45 degrees", "R")
anchor("display", g_disp, (60, 27, 50 + DZ), "5.5-inch HDMI AMOLED lying face up (+ privacy film)", "R")
anchor("toppanel", g_top, (-82, 40, BH), "Top panel: screen window, LED holder under the front edge", "L")

# =================================================================== JUDGE BOX
J = COL["Judge_Box"]
judge = empty("JUDGE_BOX", ROOT, JUDGE_O, coll=J, size=30)
g_js = empty("JUDGE_Shell", judge, coll=J)
g_jl = empty("JUDGE_Lid", judge, coll=J, explode=(0, 0, 165))
g_jc = empty("JUDGE_Carrier", judge, coll=J, explode=(0, 0, 100))
g_jr = empty("JUDGE_Relay", judge, coll=J, explode=(0, 0, 40))

bm = bm_box(160, 100, 52, (0, 0, 26))
bevel_edges(bm, lambda e: e_axis(e, "Z"), 6.0, segments=1)
jshell = obj("Judge_Shell", bm, g_js, J, M["black"])
mod_bool(jshell, "CUT_judge_shell")
mod_bevel(jshell, 0.8)
b = bm_box(154, 94, 56, (0, 0, 31))
bevel_edges(b, lambda e: e_axis(e, "Z"), 8.0, segments=1)
cutter("CUT_judge_shell", b, g_js, name="jcav")
cutter("CUT_judge_shell", bm_box(6.2, 8, 6.2, (-62, -50, 33)), g_js, name="ind_power")
cutter("CUT_judge_shell", bm_box(6.2, 8, 6.2, (-62, -50, 21)), g_js, name="ind_block")
b = bm_box(9.6, 8, 3.8, (0, 0, 0))
bevel_edges(b, lambda e: e_axis(e, "Y"), 1.7, segments=4)
cutter("CUT_judge_shell", b, g_js, loc=(-50, 50, 26), name="usbc")
for x in (0, 40):
    cutter("CUT_judge_shell", bm_cyl(5.6, 8, (x, 50, 26), seg=40, axis="Y"), g_js, name=f"dc{x}")
for x in (-66, 66):
    for y in (-38, 38):
        link(D.objects.new("Judge_Foot", FOOT), g_js, (x, y, 0), TOP, J)
# indicator light pipes
obj("Judge_Ind_CameraPower", bm_box(5.8, 4.2, 5.8, (-62, -48.25, 33)), g_js, J, M["led_power"])
obj("Judge_Ind_Blocked", bm_box(5.8, 4.2, 5.8, (-62, -48.25, 21)), g_js, J, M["led_block"])
text("Judge_Label_CameraPower", "CAMERA POWER", 2.8, g_js, J, M["muted"], (-56.5, -50.06, 33), FRONT, align="LEFT")
text("Judge_Label_Blocked", "BLOCKED", 2.8, g_js, J, M["muted"], (-56.5, -50.06, 21), FRONT, align="LEFT")
# BranchTag style print: white cell + black word, grey sub label
plane("Judge_Tag_Cell", 31, 9, g_js, J, M["cell_white"], (25, -50.04, 27), (90, 0, 0))
text("Judge_Tag_Word", "JUDICIARY", 4.4, g_js, J, M["print_black"], (25, -50.1, 26.9), FRONT, font="sans_b")
text("Judge_Tag_Sub", "Judge Chip", 4.0, g_js, J, M["muted"], (43.5, -50.06, 27), FRONT, font="sans_sb", align="LEFT")
# rear ports: USB-C panel mount, DC in, DC out
b = bm_box(16, 1.6, 9.2, (0, 0, 0))
bevel_edges(b, lambda e: e_axis(e, "Y"), 2.5, segments=4)
obj("Judge_USB-C_Bezel", b, g_js, J, M["plastic_black"], loc=(-50, 50.8, 26))
b = bm_box(8.9, 2.0, 3.2, (0, 0, 0))
bevel_edges(b, lambda e: e_axis(e, "Y"), 1.4, segments=4)
obj("Judge_USB-C_Port", b, g_js, J, M["steel"], loc=(-50, 51.0, 26))
obj("Judge_USB-C_Hole", bm_box(7.2, 0.3, 1.6, (-50, 52.05, 26)), g_js, J, M["hole"])
for x, nm in ((0, "DC_IN"), (40, "DC_OUT")):
    obj(f"Judge_{nm}_Nut", bm_cyl(7.0, 2.0, (x, 51.0, 26), seg=6, axis="Y"), g_js, J, M["steel"])
    obj(f"Judge_{nm}_Barrel", bm_cyl(4.2, 2.6, (x, 51.4, 26), seg=32, axis="Y"), g_js, J, M["plastic_black"])
    obj(f"Judge_{nm}_Hole", bm_cyl(3.1, 0.3, (x, 52.75, 26), seg=32, axis="Y"), g_js, J, M["hole"])
    obj(f"Judge_{nm}_Pin", bm_cyl(1.0, 1.0, (x, 52.6, 26), seg=16, axis="Y"), g_js, J, M["steel"])
text("Judge_Rear_CORELINK", "CORE LINK", 2.6, g_js, J, M["ink"], (-50, 50.06, 35.5), REAR, font="mono_sb")
text("Judge_Rear_9VIN", "9V IN", 2.6, g_js, J, M["ink"], (0, 50.06, 35.5), REAR, font="mono_sb")
text("Judge_Rear_CAMOUT", "CAMERA OUT", 2.6, g_js, J, M["ink"], (40, 50.06, 35.5), REAR, font="mono_sb")
# printed power path with a switch symbol between 9V IN and CAMERA OUT
bm = bmesh.new()
for x0_, x1_ in ((8.5, 15.0), (25.0, 31.5)):
    bm_box(x1_ - x0_, 0.05, 0.6, ((x0_ + x1_) / 2, 0, 0), bm=bm)
lever = bm_box(10.6, 0.05, 0.6, (0, 0, 0))
bmesh.ops.rotate(lever, verts=lever.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(R(-20), 3, "Y"))
for v in lever.verts:
    v.co += Vector((20.0, 0, 1.8))
obj("Judge_Rear_Switch_Lever", lever, g_js, J, M["ink"], loc=(0, 50.07, 26), rot=(0, 0, 180))
obj("Judge_Rear_PowerPath", bm, g_js, J, M["ink"], loc=(0, 50.07, 26), rot=(0, 0, 180))
obj("Judge_Rear_Switch_Dot", bm_cyl(0.9, 0.05, (0, 0, 0), seg=16, axis="Y"), g_js, J, M["ink"], loc=(-25.0, 50.07, 26))
text("Judge_Rear_RELAY", "RELAY", 1.8, g_js, J, M["muted"], (20, 50.06, 21.5), REAR)
anchor("jrear", g_js, (-50, 50, 26), "Rear: USB-C to the Mac mini, 9V in, camera 9V out", "L")

# --- lid
bm = bm_box(160, 100, 3, (0, 0, 53.5))
bevel_edges(bm, lambda e: e_axis(e, "Z"), 6.0, segments=1)
lid = obj("Judge_Lid", bm, g_jl, J, M["black"])
mod_bool(lid, "CUT_judge_lid")
mod_bevel(lid, 1.0)
cutter("CUT_judge_lid", bm_cyl(15, 8, (45, 0, 53.5), seg=48), g_jl, name="button_hole")
cutter("CUT_judge_lid", bm_box(60, 46, 8, (-38, 3, 53.5)), g_jl, name="window")
cutter("CUT_judge_lid", bm_box(72.4, 58.4, 2.2, (-38, 3, 54.9)), g_jl, name="window_recess")
for x in (-72, 72):
    for y in (-42, 42):
        screw(SCREW_M3, g_jl, J, (x, y, 55), name="Lid_Screw")
b = bm_box(72, 58, 2, (0, 0, 0))
bevel_edges(b, lambda e: True, 0.35, segments=1)
obj("Judge_Window_Acrylic", b, g_jl, J, M["acrylic"], loc=(-38, 3, 54.8))
for i, (x, y) in enumerate(((-70.5, -22), (-5.5, -22), (-70.5, 28), (-5.5, 28))):
    screw(SCREW_FLAT, g_jl, J, (x, y, 55.65), name="Window_Screw")
    if i < 2:
        disc("Seal_Dot", 4.5, g_jl, J, M["seal_dot"], (x, y, 56.0))
# fold-over seal strip across the lid seam (top part on lid, front part on the shell)
plane("Seal_Strip_Top", 40, 7, g_jl, J, M["seal_strip"], (-38, -46.3, 55.03), uv=(0, 0.65, 1, 1.0))
plane("Seal_Strip_Front", 40, 12.6, g_js, J, M["seal_strip"], (-38, -50.05, 48.3), (90, 0, 0), uv=(0, 0, 1, 0.65))
# approve button (60 mm arcade button, white)
b = bm_cyl(31, 3, (0, 0, 1.5), seg=64)
bevel_edges(b, lambda e: all(abs(v.co.z - 3) < 1e-6 for v in e.verts) and e.calc_length() < 4, 1.0, segments=3)
obj("Approve_Button_Flange", b, g_jl, J, M["button_white"], loc=(45, 0, 55), smooth=True, sharp=50)
b = bm_cyl(26.5, 10.7, (0, 0, 5.35), seg=64)
res = bmesh.ops.poke(b, faces=[f for f in b.faces if f.normal.z > 0.9])
for v in res["verts"]:
    v.co.z += 1.5
bevel_edges(b, lambda e: all(abs(v.co.z - 10.7) < 1e-4 for v in e.verts) and e.calc_length() < 4, 2.5, segments=4)
obj("Approve_Button_Cap", b, g_jl, J, M["button_cap"], loc=(45, 0, 58), smooth=True, sharp=60)
obj("Approve_Button_Nut", bm_cyl(17, 4, (45, 0, 50), seg=12), g_jl, J, M["button_white"])
obj("Approve_Button_Body", bm_cyl(12.5, 30, (45, 0, 33), seg=40), g_jl, J, M["button_white"], smooth=True, sharp=50)
obj("Approve_Button_Microswitch", bm_box(20, 11, 16, (45, 0, 11.6)), g_jl, J, M["plastic_black"])
text("Judge_Lid_APPROVE", "APPROVE", 5.0, g_jl, J, M["ink"], (45, -40.0, 55.02), font="sans_sb", spacing=1.15)
text("Judge_Lid_JUDGECHIP", "JUDGE CHIP", 4.2, g_jl, J, M["ink"], (-38, 38.6, 55.02), font="sans_sb", spacing=1.08)
text("Judge_Lid_LOCKED", "LOCKED  SECURE BOOT + FLASH ENCRYPTION", 2.1, g_jl, J, M["muted"], (-38, -31.6, 55.02))
bm = bmesh.new()
for r_ in (5, 9, 13):
    arc_strip(bm, 62, 36, r_, 1.1, 0, 90, z=0)
obj("Judge_Lid_RadioArcs", bm, g_jl, J, M["muted"], loc=(0, 0, 55.03))
obj("Judge_Lid_RadioDot", bm_cyl(1.2, 0.05, (62, 36, 55.03), seg=24), g_jl, J, M["muted"])
anchor("lid", g_jl, (78, -20, 56), "Lid: sealed window + 60 mm approve button", "R")

# --- relay module (4 channel, 77 x 54 mm) on the floor
RX = 1.5  # relay module shifted right so it clears the left wall (cavity x = -77)
obj("Relay_PCB", bm_box(77, 54, 1.6, (-39.5 + RX, -12, 9.0)), g_jr, J, M["pcb_blue"])
for x in (-75 + RX, -4 + RX):
    for y in (-36, 12):
        obj("Relay_Standoff", bm_cyl(2.5, 5.2, (x, y, 5.6), seg=6), g_jr, J, M["nylon"])
for i, x in enumerate((-69.0 + RX, -50.5 + RX, -32.0 + RX, -13.5 + RX)):
    obj(f"Relay_{i + 1}", bm_box(15.5, 19, 15.3, (x, -16, 17.45)), g_jr, J, M["relay_blue"])
    plane(f"Relay_{i + 1}_Top", 15.5, 19, g_jr, J, M["relay_top"], (x, -16, 25.11), uv_rot=1)
    obj(f"Relay_{i + 1}_Terminal", bm_box(15, 7.5, 10, (x, -34.5, 14.8)), g_jr, J, M["terminal_blue"])
    for k in (-5, 0, 5):
        obj("Terminal_Screw", bm_cyl(1.5, 0.6, (x + k, -34.0, 20.1), seg=16), g_jr, J, M["steel"])
        obj("Terminal_Mouth", bm_box(3.0, 0.3, 3.0, (x + k, -38.3, 12.5)), g_jr, J, M["hole"])
    obj(f"Relay_{i + 1}_Opto", bm_box(4.6, 6.5, 3.5, (x, 4, 11.55)), g_jr, J, M["plastic_white"])
obj("Relay_Header_Base", bm_box(15.24, 2.54, 2.5, (-48.6 + RX, 12, 11.05)), g_jr, J, M["plastic_black"])
bm = bmesh.new()
for k in range(6):
    bm_box(0.64, 0.64, 8.0, (-48.6 + RX + (k - 2.5) * 2.54, 12, 14.0), bm=bm)
obj("Relay_Header_Pins", bm, g_jr, J, M["gold"])
anchor("relay", g_jr, (-78, -16, 18), "4-channel relay on the camera 9V line", "L")

# --- carrier perfboard with ESP32-S3 judge chip and ATECC608
obj("Carrier_Perfboard", bm_box(78, 56, 1.6, (-37, 3, 34.4)), g_jc, J, M["pcb_green"])
plane("Carrier_Perfboard_Top", 78, 56, g_jc, J, M["perfboard"], (-37, 3, 35.21))
for x, y, z0 in ((-73.5, -3, 9.8), (-4, -3, 9.8), (-73.5, 28, 3.0), (-4, 28, 3.0)):
    h = 33.6 - z0
    obj("Carrier_Standoff", bm_cyl(2.5, h, (x, y, z0 + h / 2), seg=6), g_jc, J, M["nylon"])
    screw(SCREW_M25, g_jc, J, (x, y, 35.2), name="Carrier_Screw")
for yy in (12 - 11.43, 12 + 11.43):
    obj("ESP32_FemaleHeader", bm_box(55.9, 2.54, 8.5, (-38, yy, 39.45)), g_jc, J, M["plastic_black"])
    obj("ESP32_MaleHeader_Spacer", bm_box(55.9, 2.54, 2.5, (-38, yy, 44.95)), g_jc, J, M["plastic_black"])
obj("ESP32_PCB", bm_box(70, 28, 1.6, (-38, 12, 47.0)), g_jc, J, M["pcb_black"])
bm = bmesh.new()
for yy in (12 - 11.43, 12 + 11.43):
    for k in range(22):
        bm_cyl(0.7, 0.5, (-38 + (k - 10.5) * 2.54, yy, 48.05), seg=10, bm=bm)
obj("ESP32_SolderJoints", bm, g_jc, J, M["steel"])
obj("ESP32_WROOM_Can", bm_box(25.5, 18, 3.1, (-61.25, 12, 49.35)), g_jc, J, M["shield"])
plane("ESP32_WROOM_Top", 25.5, 18, g_jc, J, M["wroom"], (-61.25, 12, 50.92), uv_rot=3)
b = bm_box(7.4, 8.9, 3.2, (0, 0, 0))
bevel_edges(b, lambda e: e_axis(e, "X"), 1.4, segments=4)
for yy in (5.5, 18.5):
    bb = b.copy()
    obj("ESP32_USB-C", bb, g_jc, J, M["steel"], loc=(-5.5, yy, 49.4))
    obj("ESP32_USB-C_Hole", bm_box(0.3, 7.2, 1.6, (-1.75, yy, 49.4)), g_jc, J, M["hole"])
b.free()
for yy in (0.6, 23.4):
    obj("ESP32_Button", bm_box(3.6, 4.6, 1.6, (-13.5, yy, 48.6)), g_jc, J, M["plastic_black"])
    obj("ESP32_Button_Actuator", bm_cyl(0.9, 0.5, (-13.5, yy, 49.6), seg=16), g_jc, J, M["plastic_beige"])
obj("ESP32_RGB_LED", bm_box(3.5, 3.5, 1.5, (-42, 21.5, 48.55)), g_jc, J, M["plastic_white"])
obj("ESP32_LDO", bm_box(6.5, 3.5, 1.6, (-31, 5.0, 48.6)), g_jc, J, M["chip"])
obj("ESP32_USB_UART", bm_box(4.0, 4.0, 0.9, (-19, 12, 48.25)), g_jc, J, M["chip"])
text("ESP32_Silk", "ESP32-S3", 2.2, g_jc, J, M["silk"], (-33, 15.5, 47.82), font="mono_sb")
# ATECC608 breakout (25.4 x 17.8 mm)
obj("ATECC_Header_Spacer", bm_box(10.2, 2.54, 2.5, (-38, -21.5, 36.45)), g_jc, J, M["plastic_black"])
obj("ATECC_PCB", bm_box(25.4, 17.8, 1.6, (-38, -15, 38.5)), g_jc, J, M["pcb_black"])
obj("ATECC_Chip", bm_box(3.0, 3.0, 0.8, (-38, -14, 39.7)), g_jc, J, M["chip"])
for x in (-48.5, -27.5):
    obj("ATECC_STEMMA_QT", bm_box(4.3, 6.0, 2.9, (x, -14, 40.75)), g_jc, J, M["plastic_white"])
text("ATECC_Silk", "ATECC608", 1.6, g_jc, J, M["silk"], (-38, -9.0, 39.32), font="mono_sb")
anchor("carrier", g_jc, (-78, 12, 47), "ESP32-S3 judge chip + ATECC608 key chip", "L")

# =================================================================== TARGET CAMERA (Tapo C200 size)
K = COL["Target_Camera"]
cam_asm = empty("TARGET_CAMERA", ROOT, CAM_O, (0, 0, CAM_ROT), coll=K, size=30)
b = bm_cyl(43, 11, (0, 0, 5.5), seg=96)
bevel_edges(b, lambda e: all(abs(v.co.z - 11) < 1e-6 for v in e.verts) and e.calc_length() < 4, 3.0, segments=4)
bevel_edges(b, lambda e: all(abs(v.co.z) < 1e-6 for v in e.verts) and e.calc_length() < 4, 1.2, segments=2)
obj("Camera_Base", b, cam_asm, K, M["cam_white"], smooth=True, sharp=50)
b = bm_cyl(37.5, 49, (0, 0, 35.5), seg=96, r2=36.5)
bevel_edges(b, lambda e: all(abs(v.co.z - 60) < 1e-6 for v in e.verts) and e.calc_length() < 4, 2.5, segments=3)
obj("Camera_Body", b, cam_asm, K, M["cam_white"], smooth=True, sharp=50)
head = empty("Camera_Head", cam_asm, (0, 0, 82.7), (7, 0, 0), coll=K)
b = bmesh.new()
bmesh.ops.create_uvsphere(b, u_segments=96, v_segments=48, radius=35.0)
res = bmesh.ops.bisect_plane(b, geom=b.verts[:] + b.edges[:] + b.faces[:], plane_co=(0, -27, 0), plane_no=(0, -1, 0), clear_outer=True)
edges = [e for e in b.edges if e.is_boundary]
fill = bmesh.ops.edgeloop_fill(b, edges=edges)
for f in fill["faces"]:
    f.material_index = 1
obj("Camera_Head_Shell", b, head, K, [M["cam_white"], M["cam_face"]], smooth=True, sharp=30)
obj("Camera_Lens_Ring", bm_cyl(7.6, 1.0, (0, -27.3, -1.0), seg=48, axis="Y"), head, K, M["steel_dark"], smooth=True, sharp=40)
obj("Camera_Lens_Glass", bm_cyl(5.8, 1.2, (0, -27.5, -1.0), seg=48, axis="Y"), head, K, M["lens"], smooth=True, sharp=40)
obj("Camera_Light_Sensor", bm_cyl(1.3, 0.2, (0, -27.05, 12.0), seg=24, axis="Y"), head, K, M["steel_dark"])
obj("Camera_Status_LED", bm_cyl(1.0, 0.2, (-9.0, -27.05, 12.0), seg=24, axis="Y"), head, K, M["led_cam"])
obj("Camera_Mic", bm_cyl(0.6, 0.2, (9.0, -27.05, 12.0), seg=16, axis="Y"), head, K, M["hole"])
bm = bmesh.new()
for row in range(3):
    for col in range(-3, 4):
        a = R(90 + col * 5.5)
        x, y = 37.3 * math.cos(a), 37.3 * math.sin(a)
        bm_cyl(0.8, 0.6, (x, y, 30 + row * 4), seg=12, axis="Y", bm=bm)
obj("Camera_Speaker_Holes", bm, cam_asm, K, M["hole"])
anchor("camera", cam_asm, (43, 0, 60), "Target IP camera (Tapo C200 size)", "R", views=("exploded",))

# =================================================================== DEMO PLATE
P = COL["Demo_Plate"]
gp = empty("DEMO_PLATE", ROOT, coll=P, size=30)
obj("Demo_Plate_600x320", bm_box(600, 320, 10, (0, 0, 5)), gp, P, M["plate"])
mod_bevel(D.objects["Demo_Plate_600x320"], 1.5)
for x in (-275, 275):
    for y in (-135, 135):
        link(D.objects.new("Plate_Foot", FOOT_BIG), gp, (x, y, 0), TOP, P)


def corner_marks(name, x0, x1, y0, y1, off=7, leg=10, w=0.8):
    bm = bmesh.new()
    for cx, sx in ((x0 - off, 1), (x1 + off, -1)):
        for cy, sy in ((y0 - off, 1), (y1 + off, -1)):
            bm_box(leg, w, 0.05, (cx + sx * leg / 2, cy + sy * w / 2, 0), bm=bm)
            bm_box(w, leg, 0.05, (cx + sx * w / 2, cy + sy * leg / 2, 0), bm=bm)
    obj(name, bm, gp, P, M["muted"], loc=(0, 0, 10.03))


corner_marks("Plate_Marks_Core", -245, -75, -60, 80)
corner_marks("Plate_Marks_Judge", -25, 135, -70, 30)
corner_marks("Plate_Marks_Camera", 172, 258, 12, 98)


def plate_label(x0, num, title, sub, cells):
    cx = x0
    for cm in cells:
        plane("Plate_Cell", 6, 6, gp, P, cm, (cx + 3, -126, 10.03))
        cx += 7
    if cells:
        cx += 3
    text("Plate_Title_" + num, f"{num}  {title}", 7.0, gp, P, M["ink"], (cx, -126, 10.03), font="sans_sb", align="LEFT")
    text("Plate_Sub_" + num, sub, 3.6, gp, P, M["muted"], (x0, -139, 10.03), font="mono", align="LEFT")


plate_label(-245, "01", "AI CORE", "EXECUTIVE AI + AUDIT AI", [M["cell_exec"], M["cell_audit"]])
plate_label(-25, "02", "JUDGE BOX", "JUDGE CHIP + APPROVAL BUTTON", [M["cell_white"]])
plate_label(172, "03", "TARGET CAMERA", "POWER LINE RUNS THROUGH THE JUDGE", [])
text("Plate_Edge_Text", "CompAnIon   SEPARATION-OF-POWERS AI   PROTOTYPE V1", 3.4, gp, P, M["muted"],
     (-288, -160.06, 5.0), FRONT, align="LEFT")

# =================================================================== IOT ROUTER (Mac mini version)
# Small travel router that carries the IoT-only Wi-Fi (GL.iNet GL-MT300N-V2 size: 58 x 58 x 25 mm).
# It stands behind the left rear corner of the core; its socket side faces +x, toward the Mac mini's back.
# Sockets left to right when you face that side: micro USB power, LAN, WAN (illustrative, not measured).
RT = COL["IoT_Router"]
ROUTER_O = (-254.0, 124.0, 10.0)
RT_H = 25.0
RT_LAN = (29.0, -3.0, 0.6 + 9.6)      # socket centres on the +x face (router coordinates)
RT_WAN = (29.0, 15.0, 0.6 + 9.6)
RT_USB = (29.0, -20.0, 0.6 + 6.0)
router = empty("IOT_ROUTER", ROOT, ROUTER_O, coll=RT, size=20)
b = bm_box(58, 58, RT_H, (0, 0, 0.6 + RT_H / 2))
bevel_edges(b, lambda e: e_axis(e, "Z"), 7.0, segments=8)
bevel_edges(b, lambda e: all(abs(v.co.z - (0.6 + RT_H)) < 1e-4 for v in e.verts), 2.0, segments=4)
bevel_edges(b, lambda e: all(abs(v.co.z - 0.6) < 1e-4 for v in e.verts), 1.0, segments=2)
rbody = obj("Router_Body", b, router, RT, M["router_yellow"], smooth=True, sharp=40)
mod_weighted_normal(rbody)
for x in (-21, 21):
    for y in (-21, 21):
        obj("Router_Foot", bm_cyl(4.0, 0.7, (x, y, 0.35), seg=24), router, RT, M["rubber"])
for nm, (px, py, pz) in (("LAN", RT_LAN), ("WAN", RT_WAN)):
    obj(f"Router_{nm}_Socket", bm_box(0.4, 16.0, 13.5, (px + 0.05, py, pz)), router, RT, M["hole"])
obj("Router_USB_Power_Socket", bm_box(0.4, 7.6, 3.0, (RT_USB[0] + 0.05, RT_USB[1], RT_USB[2])), router, RT, M["hole"])
for i, y in enumerate((-9.0, 0.0, 9.0)):  # three status lights on the top, front edge
    obj("Router_Status_Light", bm_cyl(0.9, 0.3, (y, -22.0, 0.6 + RT_H + 0.02), seg=16), router, RT, M["led_status"] if i == 0 else M["plastic_white"])
# team label on the lid, in the style of the device's own prints. The label is a thin plate that stands 0.4 mm
# proud of the lid (and sinks 0.1 mm into it), not a flat print: the lid's top is one many-cornered face that
# exports as long thin triangles, and on the web page a print lying 0.03 mm above such a face flickered.
RT_TAG = 0.6 + RT_H + 0.4             # top of the label plate
obj("Router_Label", bm_box(44, 12, 0.5, (0, 2.0, RT_TAG - 0.25)), router, RT, M["charcoal"])
text("Router_Label_1", "IOT WI-FI", 4.4, router, RT, M["ink"], (0, 3.9, RT_TAG + 0.04), font="sans_sb", spacing=1.08)
text("Router_Label_2", "SMART DEVICES ONLY", 2.0, router, RT, M["muted"], (0, -1.3, RT_TAG + 0.04))
anchor("router", router, (0, -29, 14), "Small router: Wi-Fi for the smart devices only", "L")

# =================================================================== CABLES
W = COL["Cables"]
gc = empty("CABLES", ROOT, coll=W, size=20)


def cable(name, pts, radius, material, parent=gc, coll=W, start_dir=None, end_dir=None, tension=0.36):
    """Bezier cable through pts (mm).

    Handles are set by hand instead of AUTO: each handle's height is kept between the
    heights of its two points (monotone in z per segment), so a cable lying on the plate
    can never sag into it. start_dir / end_dir force the direction the cable leaves or
    enters a plug (straight out of the connector, like a real strain relief)."""
    P_ = [Vector(p) for p in pts]
    n = len(P_)
    cu = D.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = radius
    cu.bevel_resolution = 4
    cu.resolution_u = 24
    cu.use_fill_caps = True
    sp = cu.splines.new("BEZIER")
    sp.bezier_points.add(n - 1)
    for i, bp in enumerate(sp.bezier_points):
        p = P_[i]
        prv = P_[i - 1] if i > 0 else None
        nxt = P_[i + 1] if i < n - 1 else None
        if prv is None:
            d = Vector(start_dir) if start_dir else nxt - p
        elif nxt is None:
            d = Vector(end_dir) if end_dir else p - prv
        else:
            d = nxt - prv
        d = d.normalized()
        l_left = (p - prv).length * tension if prv is not None else 0.0
        l_right = (nxt - p).length * tension if nxt is not None else 0.0
        dz = d.z
        if prv is not None and nxt is not None:
            if (nxt.z - p.z) * (p.z - prv.z) <= 0:  # local low/high point or flat run: level handles
                dz = 0.0
            else:
                lim = min(abs(nxt.z - p.z) / l_right, abs(p.z - prv.z) / l_left)
                dz = max(-lim, min(lim, dz))
        elif nxt is not None:
            lim = abs(nxt.z - p.z) / l_right
            dz = max(-lim, min(lim, dz)) if (nxt.z - p.z) * dz > 0 else 0.0
        else:
            lim = abs(p.z - prv.z) / l_left
            dz = max(-lim, min(lim, dz)) if (p.z - prv.z) * dz > 0 else 0.0
        h = Vector((d.x, d.y, dz))
        bp.co = p
        bp.handle_left_type = "FREE"
        bp.handle_right_type = "FREE"
        bp.handle_left = p - h * (l_left if prv is not None else l_right)
        bp.handle_right = p + h * (l_right if nxt is not None else l_left)
    cu.materials.append(material)
    ob = D.objects.new(name, cu)
    return link(ob, parent, (0, 0, 0), TOP, coll)


def plug_box(name, size, center, material, parent=gc, coll=W, bevel=1.2):
    b = bm_box(*size, (0, 0, 0))
    bevel_edges(b, lambda e: True, bevel, segments=2)
    return obj(name, b, parent, coll, material, loc=center, smooth=True, sharp=40)


def plug_barrel(name, center, axis_dir, material, length=18, r=4.6, parent=gc, coll=W):
    d = Vector(axis_dir).normalized()
    rot = d.to_track_quat("Z", "Y").to_euler()
    b = bm_cyl(r, length, (0, 0, 0), seg=32)
    bm_cyl(r * 0.62, 7, (0, 0, length / 2 + 3.5), seg=24, r2=r * 0.45, bm=b)
    ob = obj(name, b, parent, coll, material, loc=center, smooth=True, sharp=40)
    ob.rotation_euler = rot
    return ob


def world_pt(asm_origin, local, rot_z=0.0):
    a = R(rot_z)
    x, y, z = local
    return (asm_origin[0] + x * math.cos(a) - y * math.sin(a), asm_origin[1] + x * math.sin(a) + y * math.cos(a), asm_origin[2] + z)


ZC = 10.0  # plate top
# USB link: judge box USB-C -> a Thunderbolt (USB-C) port on the Mac mini's back
jx, jy, jz = world_pt(JUDGE_O, (-50, 50, 26))
plug_box("Plug_USB-C_Judge", (12, 22, 6.6), (jx, jy + 11.6, jz), M["cable_black"])
cx_, cy_, cz_ = world_pt(CORE_O, (MINI_TB_X[0], MINI_Y1, MINI_PORT_Z))
plug_box("Plug_USB-C_Core", (12, 22, 6.6), (cx_, cy_ + 11.6, cz_), M["cable_black"])
usb_pts = [(jx, jy + 22.6, jz), (jx, jy + 32, jz - 8), (jx - 6, jy + 52, ZC + 2.2), (-30, 112, ZC + 1.8),
           (-120, 121, ZC + 1.8), (cx_ + 16, cy_ + 50, ZC + 2.2), (cx_ + 2, cy_ + 37, cz_ - 14.0), (cx_, cy_ + 22.6, cz_)]
cable("Cable_USB_JudgeLink", usb_pts, 1.8, M["cable_black"], start_dir=(0, 1, 0), end_dir=(0, -1, 0))
# camera 9V: judge CAMERA OUT -> camera base rear
ox, oy, oz = world_pt(JUDGE_O, (40, 50, 26))
plug_barrel("Plug_DC_JudgeOut", (ox, oy + 10.5, oz), (0, -1, 0), M["cable_white"])
kx, ky, kz = world_pt(CAM_O, (0, 43.5, 5.5), CAM_ROT)
kd = Vector(world_pt((0, 0, 0), (0, 1, 0), CAM_ROT)).normalized()
plug_barrel("Plug_DC_Camera", (kx + kd.x * 9, ky + kd.y * 9, kz), (-kd.x, -kd.y, 0), M["cable_white"], length=16, r=4.0)
cam_end = (kx + kd.x * 21, ky + kd.y * 21, kz)
cam_pts = [(ox, oy + 23, oz), (ox, oy + 32, oz - 9), (ox + 12, oy + 55, ZC + 1.8), (160, 120, ZC + 1.6),
           (cam_end[0] - 8, cam_end[1] + 16, ZC + 2.0), cam_end]
cable("Cable_DC9V_Camera", cam_pts, 1.6, M["cable_white"], start_dir=(0, 1, 0), end_dir=(-kd.x, -kd.y, 0))
# 9V adapter -> judge 9V IN (comes in from behind the plate)
ix, iy, iz = world_pt(JUDGE_O, (0, 50, 26))
plug_barrel("Plug_DC_JudgeIn", (ix, iy + 10.5, iz), (0, -1, 0), M["cable_white"])
# drapes over the back edge of the plate (y = 160) and runs off on the table (z = -3)
in_pts = [(ix, iy + 23, iz), (ix, iy + 32, iz - 9), (ix - 4, iy + 55, ZC + 1.8), (40, 150, ZC + 1.6),
          (39, 159.2, ZC + 1.6), (38.4, 161.9, ZC - 1.2), (37.6, 162.3, ZC - 7.0), (35, 170, -1.4),
          (30, 230, -1.4), (10, 520, -1.4)]
cable("Cable_DC9V_Adapter", in_pts, 1.6, M["cable_white"], start_dir=(0, 1, 0))
# LAN: Mac mini (rear) -> the router's LAN socket. A short patch cable that hangs between the two plugs.
ex, ey, ez = world_pt(CORE_O, (MINI_LAN_X, MINI_Y1, MINI_PORT_Z - 0.25))
plug_box("Plug_RJ45_Core", (12, 24, 9), (ex, ey + 12.6, ez), M["cable_grey"], bevel=1.0)
rx_, ry_, rz_ = world_pt(ROUTER_O, RT_LAN)
plug_box("Plug_RJ45_Router", (24, 12, 9), (rx_ + 12.6, ry_, rz_), M["cable_grey"], bevel=1.0)
lan_pts = [(ex, ey + 24.6, ez), (ex - 9, ey + 41, ez - 5.0), ((ex + rx_ + 24.6) / 2 - 4, ry_ + 12, (ez + rz_) / 2),
           (rx_ + 38, ry_ + 3, rz_ + 2.0), (rx_ + 24.6, ry_, rz_)]
cable("Cable_LAN_Router", lan_pts, 2.6, M["cable_grey"], start_dir=(0, 1, 0), end_dir=(-1, 0, 0))
# cable clips on the plate
for (x, y), d in (((-30, 112), (-90, 9)), ((-120, 121), (-90, 9)), ((160, 120), (60, 30))):
    ang = math.degrees(math.atan2(d[1], d[0]))
    clip = empty("Cable_Clip", gc, (x, y, ZC), (0, 0, ang), coll=W)
    b = bm_box(8, 11, 5.0, (0, 0, 2.5))
    bevel_edges(b, lambda e: e_axis(e, "X") and all(v.co.z > 4.9 for v in e.verts), 2.0, segments=4)
    obj("Cable_Clip_Body", b, clip, W, M["charcoal"], smooth=True, sharp=40)
    for sy in (-7.5, 7.5):
        obj("Cable_Clip_Tab", bm_box(8, 4, 1.2, (0, sy, 0.6)), clip, W, M["charcoal"])
        screw(SCREW_M25, clip, W, (0, sy, 1.2), name="Cable_Clip_Screw")

# =================================================================== STUDIO
S = COL["Studio"]


def cyclorama(name, width=6.0, depth_front=3.0, back=0.75, radius=0.6, height=3.0, z0=-0.003):
    prof = []
    for i in range(11):
        prof.append((-depth_front + i * (depth_front + back) / 10.0, z0))
    for i in range(1, 17):
        a = R(-90 + 90 * i / 16)
        prof.append((back + radius * math.cos(a), z0 + radius + radius * math.sin(a)))
    prof.append((back + radius, height))
    bm = bmesh.new()
    rows = []
    for x in (-width / 2, width / 2):
        rows.append([bm.verts.new((x, y, z)) for y, z in prof])
    for i in range(len(prof) - 1):
        bm.faces.new((rows[0][i], rows[1][i], rows[1][i + 1], rows[0][i + 1]))
    me = D.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(M["backdrop"])
    me.shade_smooth()
    ob = D.objects.new(name, me)
    S.objects.link(ob)
    return ob


cyclorama("Studio_Cyclorama")


def look_at(ob, target):
    d = Vector(target) - ob.location
    ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def area(name, loc, target, size, power, size_y=None, color=(1, 1, 1)):
    ld = D.lights.new(name, "AREA")
    ld.energy = power
    ld.color = color
    if size_y:
        ld.shape = "RECTANGLE"
        ld.size = size
        ld.size_y = size_y
    else:
        ld.size = size
    ob = D.objects.new(name, ld)
    S.objects.link(ob)
    ob.location = Vector(loc)
    look_at(ob, target)
    ob["base_energy"] = power
    return ob


area("Light_Key", (-0.75, -0.85, 1.0), (0, 0, 0.05), 0.9, 62, size_y=0.6)
area("Light_Fill", (1.0, -0.65, 0.45), (0, 0, 0.05), 1.2, 18)
area("Light_Rim", (0.35, 0.95, 0.75), (0, 0, 0.05), 1.0, 110, size_y=0.3)
area("Light_Top", (0.0, 0.1, 1.3), (0, 0, 0.0), 1.4, 5)

world = D.worlds.new("Studio_World")
scene.world = world
try:
    world.use_nodes = True
except Exception:
    pass
bg = next((n for n in world.node_tree.nodes if n.type == "BACKGROUND"), None)
if bg is None:
    bg = world.node_tree.nodes.new("ShaderNodeBackground")
    out = next((n for n in world.node_tree.nodes if n.type == "OUTPUT_WORLD"), None) or world.node_tree.nodes.new("ShaderNodeOutputWorld")
    world.node_tree.links.new(bg.outputs[0], out.inputs[0])
bg.inputs[0].default_value = (0.03, 0.03, 0.03, 1)
bg.inputs[1].default_value = 1.0


def camera(name, loc, target, lens=50, ortho=None, dof=None, shift=(0, 0)):
    cd = D.cameras.new(name)
    cd.lens = lens
    cd.sensor_width = 36
    cd.clip_start = 0.01
    cd.clip_end = 20
    if ortho:
        cd.type = "ORTHO"
        cd.ortho_scale = ortho
    if dof:
        cd.dof.use_dof = True
        cd.dof.focus_distance = (Vector(dof[0]) - Vector(loc)).length
        cd.dof.aperture_fstop = dof[1]
    cd.shift_x, cd.shift_y = shift
    ob = D.objects.new(name, cd)
    S.objects.link(ob)
    ob.location = Vector(loc)
    look_at(ob, target)
    return ob


camera("CAM_Hero", (-0.42, -0.84, 0.36), (0.01, 0.01, 0.05), lens=50)
camera("CAM_Front_Hologram", (-0.16, -0.60, 0.143), (-0.16, 0.03, 0.115), lens=90,
       dof=((-0.16, 0.077, 0.115), 8.0))
camera("CAM_Judge_Closeup", (0.165, -0.175, 0.36), (0.035, -0.012, 0.058), lens=55,
       dof=((0.035, -0.015, 0.066), 8.0))
camera("CAM_Rear", (0.30, 0.80, 0.40), (-0.03, 0.04, 0.035), lens=48)
camera("CAM_Top_Ortho", (0.0, 0.0, 1.2), (0.0, 0.0, 0.0), ortho=0.70)
camera("CAM_Exploded", (-0.54, -0.86, 0.54), (-0.06, 0.0, 0.19), lens=50)
camera("CAM_Front_Wide", (0.03, -0.92, 0.215), (0.03, 0.0, 0.07), lens=46)
scene.camera = D.objects["CAM_Hero"]

# =================================================================== render settings
scene.render.engine = "CYCLES"
cy = scene.cycles
cy.device = "CPU"
cy.samples = 160
cy.use_adaptive_sampling = True
cy.adaptive_threshold = 0.015
cy.use_denoising = True
try:
    cy.denoiser = "OPENIMAGEDENOISE"
except Exception:
    pass
cy.max_bounces = 8
cy.transparent_max_bounces = 16
cy.blur_glossy = 0.6
cy.sample_clamp_indirect = 8.0
cy.caustics_reflective = False
cy.caustics_refractive = False
scene.render.resolution_x = 1920
scene.render.resolution_y = 1200
scene.render.resolution_percentage = 100
scene.render.film_transparent = False
scene.render.use_persistent_data = True
try:
    # Standard keeps the neon branch colours saturated (AgX turns them pastel)
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "Medium High Contrast"
    scene.view_settings.exposure = -0.65
except Exception:
    pass
scene.render.image_settings.file_format = "PNG"

# viewport niceties for the person opening the file
for col_name in CUT_COLS:
    for ob in CUT_COLS[col_name].objects:
        ob.hide_set(True)

# store base locations for every exploded group (already stored on creation)
import cm_states  # noqa: E402

cm_states.set_state("normal")
cm_states.set_exploded(0.0)

# embed the state script and a README in the .blend
txt = D.texts.new("cm_states.py")
txt.write(open(os.path.join(SCRIPTS, "cm_states.py")).read())
readme = D.texts.new("README_CompAnIon.txt")
readme.write(
    "CompAnIon concept model, MAC MINI version (Blender, millimetres; COMPANION_ROOT scales mm to m).\n"
    "The AI core holds an Apple Mac mini (M4) instead of a Raspberry Pi 5: base 71 mm, core 170 x 140 x 163 mm.\n"
    "Collections: AI_Core, Judge_Box, Target_Camera, IoT_Router, Demo_Plate, Cables, Cutters (boolean cutters, hidden).\n"
    "Cameras: CAM_Hero, CAM_Front_Hologram, CAM_Judge_Closeup, CAM_Rear, CAM_Top_Ortho, CAM_Exploded, CAM_Front_Wide.\n"
    "To switch states: open the text 'cm_states.py' in the Text Editor, set STATE ('normal' or 'blocked')\n"
    "and EXPLODED (0.0 to 1.0) at the bottom, then Run Script (Alt+P).\n"
    "Enclosure sizes are proposals, not decided by the team yet.\n"
    "The hologram screen is a Waveshare 5.5inch HDMI AMOLED (140.4 x 74.76 mm).\n"
    "Mac mini port shapes and its plan corner radius are illustrative, not measured.\n"
)

for im in D.images:
    try:
        im.pack()
    except Exception as ex:
        print("pack image failed", im.name, ex)
for f in D.fonts:
    try:
        f.pack()
    except Exception as ex:
        print("pack font failed", f.name, ex)

os.makedirs(os.path.dirname(OUT), exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=OUT, compress=True)
print("SAVED", OUT, "objects:", len(D.objects))
