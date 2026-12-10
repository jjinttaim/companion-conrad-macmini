"""Render views of the CompAnIon prototype .blend.

python3 -I render_views.py -- <file.blend> <out_dir> <scripts_dir> <pct> <samples> view[,view...]
view names: hero, front_holo, judge, rear, top, exploded, wide_normal, wide_blocked, hero_blocked
"""
import json
import os
import sys

import bpy  # noqa: I001
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
BLEND, OUT, SCRIPTS, PCT, SAMPLES, VIEWS = argv[0], argv[1], argv[2], int(argv[3]), int(argv[4]), argv[5].split(",")
sys.path.insert(0, SCRIPTS)
bpy.ops.wm.open_mainfile(filepath=BLEND)
import cm_states  # noqa: E402

scene = bpy.context.scene
D = bpy.data
os.makedirs(OUT, exist_ok=True)

VIEWS_CFG = {
    #  name: camera, state, exploded, light scale, (w, h)
    "hero": ("CAM_Hero", "normal", 0.0, 1.0, (1920, 1200)),
    "hero_blocked": ("CAM_Hero", "blocked", 0.0, 1.0, (1920, 1200)),
    "front_holo": ("CAM_Front_Hologram", "normal", 0.0, 0.32, (1600, 1200)),
    "front_holo_blocked": ("CAM_Front_Hologram", "blocked", 0.0, 0.32, (1600, 1200)),
    "judge": ("CAM_Judge_Closeup", "normal", 0.0, 0.9, (1920, 1200)),
    "rear": ("CAM_Rear", "normal", 0.0, 1.0, (1920, 1200)),
    "top": ("CAM_Top_Ortho", "normal", 0.0, 0.9, (1920, 1080)),
    "exploded": ("CAM_Exploded", "normal", 1.0, 1.0, (1600, 1400)),
    "wide_normal": ("CAM_Front_Wide", "normal", 0.0, 0.55, (1920, 1080)),
    "wide_blocked": ("CAM_Front_Wide", "blocked", 0.0, 0.55, (1920, 1080)),
}


# per-view trims on top of the light scale: where the rim light faces the camera
# (rear view) it blows the white camera out, and from the exploded angle it turns the
# raised black hood top into a white sheet.
LIGHT_TRIM = {
    "exploded": {"Light_Rim": 0.3},
    "rear": {"Light_Rim": 0.3},
    "top": {"Light_Key": 0.6, "Light_Top": 0.3},  # the white camera dome faces straight up into these
    "judge": {"Light_Key": 0.6, "Light_Top": 0.3},  # same for the white approve button
}


def set_lights(scale, trim=None):
    trim = trim or {}
    for ob in D.objects:
        if ob.type == "LIGHT" and "base_energy" in ob.keys():
            ob.data.energy = ob["base_energy"] * scale * trim.get(ob.name, 1.0)


def anchors_2d(cam, w, h, view):
    bpy.context.view_layer.update()
    out = {}
    for ob in D.objects:
        if ob.name.startswith("ANCHOR_") and view in ob.get("views", ""):
            co = world_to_camera_view(scene, cam, ob.matrix_world.translation)
            out[ob.name[7:]] = {"x": co.x * w, "y": (1 - co.y) * h, "label": ob["label"], "side": ob["side"]}
    return out


def points_2d(cam, w, h, pts):
    bpy.context.view_layer.update()
    res = {}
    for k, p in pts.items():
        co = world_to_camera_view(scene, cam, Vector(p))
        res[k] = [co.x * w, (1 - co.y) * h]
    return res


scene.cycles.samples = SAMPLES
scene.render.resolution_percentage = PCT
for v in VIEWS:
    cam_name, state, expl, lscale, (w, h) = VIEWS_CFG[v]
    cam = D.objects[cam_name]
    scene.camera = cam
    scene.render.resolution_x, scene.render.resolution_y = w, h
    cm_states.set_state(state)
    cm_states.set_exploded(expl)
    cam_parts = [o.name for o in D.collections["Target_Camera"].all_objects]  # copy names first
    for n in cam_parts:  # the exploded view leaves the camera out to keep the two boxes readable
        D.objects[n].hide_render = (v == "exploded")
    set_lights(lscale, LIGHT_TRIM.get(v))
    path = os.path.join(OUT, f"{v}.png")
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    rw, rh = w * PCT / 100, h * PCT / 100
    meta = {"view": v, "w": rw, "h": rh, "anchors": anchors_2d(cam, rw, rh, "exploded" if v == "exploded" else v)}
    if v == "top":
        mm = 0.001
        pts = {
            "plate_tl": (-300 * mm, 160 * mm, 0.01), "plate_tr": (300 * mm, 160 * mm, 0.01),
            "plate_bl": (-300 * mm, -160 * mm, 0.01), "plate_br": (300 * mm, -160 * mm, 0.01),
            "core_bl": (-245 * mm, -60 * mm, 0.16), "core_br": (-75 * mm, -60 * mm, 0.16),
            "core_tl": (-245 * mm, 80 * mm, 0.16),
            "judge_bl": (-25 * mm, -70 * mm, 0.07), "judge_br": (135 * mm, -70 * mm, 0.07),
            "judge_tr": (135 * mm, 30 * mm, 0.07),
            "cam_c": (215 * mm, 55 * mm, 0.13), "cam_r": (258 * mm, 55 * mm, 0.13),
        }
        meta["points"] = points_2d(cam, rw, rh, pts)
    with open(os.path.join(OUT, f"{v}.json"), "w") as f:
        json.dump(meta, f, indent=1)
    print("RENDERED", path, flush=True)

cm_states.set_state("normal")
cm_states.set_exploded(0.0)
set_lights(1.0)
