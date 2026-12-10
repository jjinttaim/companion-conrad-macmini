"""CompAnIon prototype: switch the scene between states and the exploded view.

In Blender: open this text in the Text Editor, change STATE / EXPLODED at the bottom,
then Run Script (Alt+P). From another script: import cm_states and call
    set_state("normal")   # camera powered, judge idle, calm face
    set_state("blocked")  # judge chip cut the camera power, red BLOCKED light, approve button lit
    set_exploded(1.0)     # 0.0 = assembled, 1.0 = exploded
"""
import bpy
from mathutils import Vector

LED_ON = {
    "LED_Executive": 1.5,
    "LED_Audit": 1.5,
    "LED_Judiciary": 1.25,
}


def _emit(mat_name, strength):
    m = bpy.data.materials.get(mat_name)
    if not m:
        return
    for n in m.node_tree.nodes:
        if n.type == "BSDF_PRINCIPLED":
            n.inputs["Emission Strength"].default_value = strength
        if n.name == "ScreenStrength":
            n.inputs[1].default_value = strength


def set_state(state="normal"):
    blocked = state == "blocked"
    for name, s in LED_ON.items():
        _emit(name, s)
    _emit("LED_CameraPower", 0.0 if blocked else 1.25)
    _emit("LED_Blocked", 1.6 if blocked else 0.0)
    _emit("Button_Cap", 1.0 if blocked else 0.0)  # LED inside the approve button: lit = waiting for a person
    _emit("LED_Camera_Status", 0.0 if blocked else 0.8)
    scr = bpy.data.materials.get("Screen_AMOLED_5.5inch")
    if scr:
        node = scr.node_tree.nodes.get("ScreenImage")
        img = bpy.data.images.get("screen_blocked.png" if blocked else "screen_calm.png")
        if node and img:
            node.image = img
    bpy.context.scene["cm_state"] = state


def set_exploded(t=1.0):
    for ob in bpy.data.objects:
        if "explode" in ob.keys() and "base_loc" in ob.keys():
            ob.location = Vector(ob["base_loc"]) + t * Vector(ob["explode"])
    hide = t > 0.001
    col = bpy.data.collections.get("Cables")
    if col:
        names = [o.name for o in col.all_objects]  # copy first: changing visibility rebuilds the cache
        for n in names:
            o = bpy.data.objects[n]
            if o.hide_render != hide:
                o.hide_render = hide
    bpy.context.scene["cm_exploded"] = t


if __name__ == "__main__":
    # ---- edit these two lines, then Run Script (Alt+P) ----
    STATE = "blocked"   # "normal" or "blocked"
    EXPLODED = 0.0      # 0.0 = assembled ... 1.0 = exploded
    set_state(STATE)
    set_exploded(EXPLODED)
