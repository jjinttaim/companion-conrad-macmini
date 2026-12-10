"""meshes for the preview renders (assembly position): cutaway halves, detailed Mac mini dummy"""
import os as _os
HERE = _os.path.dirname(_os.path.abspath(__file__))      # scripts/preview
SCRIPTS = _os.path.dirname(HERE)                          # scripts
ROOT = _os.path.dirname(SCRIPTS)                          # 3d-macmini
WORK = _os.environ.get("MACMINI_WORK", "/tmp/companion_macmini_work")  # scratch for renders
import sys, importlib.util, os
sys.argv = ["x", _os.path.join(WORK, "out_tmp"), _os.path.join(SCRIPTS, "fonts")]
spec = importlib.util.spec_from_file_location("mm", _os.path.join(SCRIPTS, "companion_print_macmini.py"))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
import cadquery as cq
V = cq.Vector
OUT = _os.path.join(WORK, "render_meshes"); os.makedirs(OUT, exist_ok=True)

def exp(s, n, tol=0.04):
    cq.exporters.export(cq.Workplane().add(s), os.path.join(OUT, n + ".stl"), tolerance=tol, angularTolerance=0.15)

base = m.core_base(); panel = m.core_top_panel(m.AMOLED); hood = m.hood_shell(); back = m.hood_back()
for n, s in (("base", base), ("panel", panel), ("hood", hood), ("hoodback", back)):
    exp(s, n)
    keep = m.box(-200, 0.0, -200, 200, -10, 300)          # keep x < 0 (cutaway: right half removed)
    exp(s.intersect(keep).clean(), n + "_cut")
exp(m.half_mirror(), "mirror")

# Mac mini dummy for renders (plan corner radius NOT measured: 16 mm assumed)
yc = (m.MINI_Y0 + m.MINI_Y1) / 2
body = (cq.Workplane("XY").workplane(offset=m.MINI_Z0 + 4.0).center(0, yc)
        .rect(m.MINI_W, m.MINI_D).extrude(m.MINI_H - 4.0).edges("|Z").fillet(m.MINI_R_PLAN)
        .faces(">Z").edges().fillet(2.0).faces("<Z").edges().fillet(1.0).val())
# illustrative rear ports (left to right seen from BEHIND: power, LAN, HDMI, TB x3) - not measured
yb = m.MINI_Y1
z0 = m.MINI_Z0
ports = []
ports.append(m.cyl(7.0, (40.0, yb - 6, z0 + 24.0), (0, 1, 0), 7))                       # power (round)
ports.append(m.box(14.0, 30.0, yb - 8, yb + 1, z0 + 18.0, z0 + 31.5))                    # Ethernet
ports.append(m.box(-5.0, 10.0, yb - 8, yb + 1, z0 + 22.0, z0 + 28.0))                     # HDMI
for x in (-17.0, -30.0, -43.0):
    ports.append(m.rrect_prism_y(x, z0 + 25.0, 9.0, 3.4, 1.6, yb - 6, yb + 1))           # Thunderbolt
for p in ports:
    body = body.cut(p)
exp(body.clean(), "mini_body", 0.03)
inner = []
inner.append(m.cyl(5.5, (40.0, yb - 5.5, z0 + 24.0), (0, 1, 0), 0.6))
exp(m.fuse_all(inner), "mini_power_insert")
foot = m.zcyl(0, yc, m.MINI_Z0, m.MINI_Z0 + 4.3, 112.0).cut(m.zcyl(0, yc, m.MINI_Z0 + 0.8, m.MINI_Z0 + 3.6, 113.0).cut(m.zcyl(0, yc, m.MINI_Z0, m.MINI_Z0 + 5, 108.0)))
exp(foot.clean(), "mini_foot")
# AMOLED dummy pieces
ox, oy = m.AMOLED["outline"]
exp(m.rrect_prism(0, m.SCREEN_Y, ox, oy, 4.0, m.TP_Z0 - 2.4, m.TP_Z0), "amoled_panel")
exp(m.rrect_prism(-0.7, m.SCREEN_Y, 132.0, 71.5, 2.0, m.TP_Z0 - 4.8, m.TP_Z0 - 3.2), "amoled_pcb")
exp(m.box(-19.5, -4.5, m.SCREEN_Y + 16.4, m.SCREEN_Y + 29.1, m.TP_Z0 - m.DISP_DEPTH, m.TP_Z0 - 4.8), "amoled_hdmi")
exp(m.box(-23.0, -1.0, m.SCREEN_Y + 29.1, m.SCREEN_Y + 29.1 + 18.0, m.TP_Z0 - m.DISP_DEPTH - m.HDMI_ADAPTER, m.TP_Z0 - 4.8 - 1.0), "fpc_adapter")
# panel screws (revision 2): two M3 x 12 button heads on top at the front corners, two M3 x 10 at the rear
heads = [m.zcyl(x, y, m.BH, m.BH + 1.65, 5.7) for (x, y) in m.FRONT_COLS]
heads += [m.cyl(2.85, (sx * m.REAR_SCREW_X, m.BD / 2, m.REAR_SCREW_Z), (0, 1, 0), 1.65) for sx in (-1, 1)]
exp(m.fuse_all(heads), "panel_screws")
exp(m.fuse_all([m.led_dummy(x) for x in m.LED_X]), "leds")
# light pipes in place
lp = m.fuse_all([m.box(x - 2.85, x + 2.85, -m.BD / 2 + 0.2, -m.BD / 2 + 5.2, m.LED_Z - 2.85, m.LED_Z + 2.85) for x in m.LED_X])
exp(lp, "lightpipes")
print(sorted(os.listdir(OUT)))

# section meshes: keep x > XC (camera looks from -x at the cut face)
XC = -12.0
keep = m.box(XC, 300, -300, 300, -10, 400)
mini_full = cq.importers.importStep if False else None
import trimesh
secs = {"panel_screws": m.fuse_all(heads), "leds": m.fuse_all([m.led_dummy(x) for x in m.LED_X]), "base": base, "panel": panel, "hood": hood, "hoodback": back, "mirror": m.half_mirror(),
        "mini": body, "minifoot": foot,
        "amoled_panel": m.rrect_prism(0, m.SCREEN_Y, ox, oy, 4.0, m.TP_Z0 - 2.4, m.TP_Z0),
        "amoled_pcb": m.rrect_prism(-0.7, m.SCREEN_Y, 132.0, 71.5, 2.0, m.TP_Z0 - 4.8, m.TP_Z0 - 3.2),
        "amoled_hdmi": m.box(-19.5, -4.5, m.SCREEN_Y + 16.4, m.SCREEN_Y + 29.1, m.TP_Z0 - m.DISP_DEPTH, m.TP_Z0 - 4.8),
        "fpc_adapter": m.box(-23.0, -1.0, m.SCREEN_Y + 29.1, m.SCREEN_Y + 29.1 + 18.0, m.TP_Z0 - m.DISP_DEPTH - m.HDMI_ADAPTER, m.TP_Z0 - 4.8 - 1.0)}
for n, s in secs.items():
    exp(s.intersect(keep).clean(), n + "_sec")
print("sections done")
