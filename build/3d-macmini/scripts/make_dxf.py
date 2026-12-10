"""Laser-cut drawings (mm, R2010 DXF, cut lines only on layer CUT)."""
import sys, os, math
import ezdxf
OUT = sys.argv[1] if len(sys.argv) > 1 else "dxf"
os.makedirs(OUT, exist_ok=True)

def new_doc():
    doc = ezdxf.new("R2010", setup=True)
    doc.units = ezdxf.units.MM
    doc.header["$INSUNITS"] = 4
    doc.header["$MEASUREMENT"] = 1
    doc.layers.add("CUT", color=1)
    return doc

def chamfered_rect(msp, w, h, c):
    pts = [(c, 0), (w - c, 0), (w, c), (w, h - c), (w - c, h), (c, h), (0, h - c), (0, c)]
    msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "CUT"})

def rounded_rect(msp, w, h, r):
    # lwpolyline with bulges for the corner arcs (bulge = tan(90deg/4))
    b = math.tan(math.radians(90) / 4)
    pts = [(r, 0, 0), (w - r, 0, b), (w, r, 0), (w, h - r, b), (w - r, h, 0), (r, h, b), (0, h - r, 0), (0, r, b)]
    msp.add_lwpolyline([(x, y, 0, 0, bb) for (x, y, bb) in pts], format="xyseb", close=True, dxfattribs={"layer": "CUT"})

# 1) half mirror: 3 mm half-mirror (beam-splitter) acrylic, 161 x 120, 6 mm corner chamfers
doc = new_doc(); msp = doc.modelspace()
chamfered_rect(msp, 161.0, 120.0, 6.0)
doc.saveas(os.path.join(OUT, "half_mirror_161x120_3mm.dxf"))

# 2) judge box window: 2 mm clear acrylic 80 x 68, r3 corners, 4 x 2.9 mm holes (M2.5)
doc = new_doc(); msp = doc.modelspace()
rounded_rect(msp, 80.0, 68.0, 3.0)
for sx in (-1, 1):
    for sy in (-1, 1):
        msp.add_circle((40.0 + sx * 35.5, 34.0 + sy * 29.5), 1.45, dxfattribs={"layer": "CUT"})
doc.saveas(os.path.join(OUT, "judge_window_80x68_2mm.dxf"))
print(sorted(os.listdir(OUT)))
