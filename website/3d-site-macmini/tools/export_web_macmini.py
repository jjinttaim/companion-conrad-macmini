"""Export the CompAnIon concept .blend, MAC MINI version, to a web-ready GLB.
(tools/export_web.py of the original 3D site, with the three Mac mini changes marked below)
- normal state, assembled
- booleans/bevels applied, text and curves turned into meshes
- cutters, anchors, studio, cameras and lights removed
- adds Holo_Face: the plane where the half mirror makes the face appear (the web page draws the face on it)
"""
import bpy, sys
from mathutils import Vector

SRC = sys.argv[sys.argv.index("--") + 1]
OUT = sys.argv[sys.argv.index("--") + 2]
bpy.ops.wm.open_mainfile(filepath=SRC)
D = bpy.data


def emit(name, s):
    m = D.materials.get(name)
    if not m or not m.node_tree:
        return
    for n in m.node_tree.nodes:
        if n.type == "BSDF_PRINCIPLED":
            n.inputs["Emission Strength"].default_value = s


# normal state, assembled
for n, s in (("LED_Executive", 1.5), ("LED_Audit", 1.5), ("LED_Judiciary", 1.25), ("LED_CameraPower", 1.25),
             ("LED_Blocked", 0.0), ("Button_Cap", 0.0), ("LED_Camera_Status", 0.8)):
    emit(n, s)
for ob in D.objects:
    if "explode" in ob.keys() and "base_loc" in ob.keys():
        ob.location = Vector(ob["base_loc"])

# Mac mini version: the small router has its own collection
KEEP = ("AI_Core", "Judge_Box", "Target_Camera", "IoT_Router", "Demo_Plate", "Cables")
keep = set()
for cn in KEEP:
    for o in D.collections[cn].all_objects:
        if not o.hide_render:
            keep.add(o.name)
root = D.objects["COMPANION_ROOT (mm)"]
keep.add(root.name)

# apply modifiers (booleans need the cutters, so do this before deleting them)
for name in sorted(keep):
    o = D.objects[name]
    if o.type == "MESH" and len(o.modifiers):
        dg = bpy.context.evaluated_depsgraph_get()
        me = D.meshes.new_from_object(o.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
        o.modifiers.clear()
        o.data = me

# text and curves -> meshes
for name in sorted(keep):
    o = D.objects.get(name)
    if o is None or o.type not in ("FONT", "CURVE"):
        continue
    dg = bpy.context.evaluated_depsgraph_get()
    me = D.meshes.new_from_object(o.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
    if len(me.materials) == 0:
        for slot in o.material_slots:
            if slot.material:
                me.materials.append(slot.material)
    nob = D.objects.new(name + "__m", me)
    for c in o.users_collection:
        c.objects.link(nob)
    nob.parent = o.parent
    nob.matrix_parent_inverse = o.matrix_parent_inverse.copy()
    nob.matrix_basis = o.matrix_basis.copy()
    for ch in list(o.children):
        ch.parent = nob
    D.objects.remove(o, do_unlink=True)
    nob.name = name

# everything else goes
for o in list(D.objects):
    if o.name not in keep:
        D.objects.remove(o, do_unlink=True)

# Pepper's ghost: the reflection of the display (centre 0,27,67.4 under a 45 degree mirror through 0,19,115.5)
# appears as an upright image at about y=67, z=107.5 in AI_CORE space. Place it just in front of
# the black liner on the back wall (y=65.9) so the web viewer can see it.
# Mac mini version: the screen is the 5.5 inch AMOLED (121.76 x 68.70 mm active) and everything above the
# base is 15 mm higher (base 71 mm instead of 56).
core = D.objects["AI_CORE"]
w, h, y, zc = 121.76, 68.70, 64.4, 107.5
me = D.meshes.new("Holo_Face")
me.from_pydata([(-w / 2, y, zc - h / 2), (w / 2, y, zc - h / 2), (w / 2, y, zc + h / 2), (-w / 2, y, zc + h / 2)], [], [(0, 1, 2, 3)])
uv = me.uv_layers.new(name="UVMap")
for li, (u, v) in zip(range(4), ((0, 0), (1, 0), (1, 1), (0, 1))):
    uv.data[li].uv = (u, v)
hm = D.materials.new("Holo_Face_Mat")
hm.use_nodes = True
p = next(n for n in hm.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
p.inputs["Base Color"].default_value = (0, 0, 0, 1)
p.inputs["Emission Color"].default_value = (1, 1, 1, 1)
p.inputs["Emission Strength"].default_value = 1.0
me.materials.append(hm)
holo = D.objects.new("Holo_Face", me)
D.collections["AI_Core"].objects.link(holo)
holo.parent = core

# simple stand-ins for shaders glTF can't carry (the page restyles these by name anyway)
for mname, alpha in (("HalfMirror_Acrylic", 0.22), ("Clear_Acrylic", 0.12)):
    m = D.materials.get(mname)
    if not m:
        continue
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    pb = nt.nodes.new("ShaderNodeBsdfPrincipled")
    pb.inputs["Base Color"].default_value = (0.55, 0.56, 0.58, 1)
    pb.inputs["Roughness"].default_value = 0.04
    pb.inputs["Alpha"].default_value = alpha
    nt.links.new(pb.outputs["BSDF"], out.inputs["Surface"])
    try:
        m.surface_render_method = "BLENDED"
    except Exception:
        pass
# Mac mini version: the AMOLED screen material
m = D.materials.get("Screen_AMOLED_5.5inch")
assert m is not None, "screen material not found"
if m:
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    pb = nt.nodes.new("ShaderNodeBsdfPrincipled")
    pb.inputs["Base Color"].default_value = (0.004, 0.004, 0.004, 1)
    pb.inputs["Roughness"].default_value = 0.12
    nt.links.new(pb.outputs["BSDF"], out.inputs["Surface"])

props = bpy.ops.export_scene.gltf.get_rna_type().properties.keys()
want = dict(filepath=OUT, export_format="GLB", use_selection=False, export_apply=False, export_extras=True,
            export_yup=True, export_cameras=False, export_lights=False, export_texcoords=True, export_normals=True,
            export_materials="EXPORT", export_image_format="AUTO", export_animations=False, export_skins=False,
            export_morph=False)
args = {k: v for k, v in want.items() if k in props}
print("skipped export args:", [k for k in want if k not in props])
bpy.ops.export_scene.gltf(**args)
print("exported", OUT, "objects", len(D.objects))
