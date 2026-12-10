"""print checks: watertight, bed size, islands that start in mid-air (need support), and
max unsupported horizontal overhang per layer (rough)."""
import sys, glob, os
import numpy as np
import trimesh
from shapely.geometry import Polygon, MultiPolygon
from shapely.ops import unary_union

BED = 256.0

def sections(mesh, z):
    sec = mesh.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1])
    if sec is None:
        return None
    p2, _ = sec.to_planar(to_2D=np.array([[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, -z], [0, 0, 0, 1]]))
    polys = p2.polygons_full
    if not polys:
        return None
    return unary_union([p.buffer(0) for p in polys])

def check(path, lh=0.2):
    m = trimesh.load(path)
    ext = m.bounds[1] - m.bounds[0]
    res = dict(name=os.path.basename(path), watertight=m.is_watertight, ext=ext,
               fits=bool(ext[0] <= BED and ext[1] <= BED and ext[2] <= BED), zmin=m.bounds[0][2])
    zs = np.arange(lh / 2, ext[2], lh)
    prev = None
    islands = []
    worst = (0.0, None)
    for z in zs:
        cur = sections(m, z)
        if cur is None or cur.is_empty:
            prev = None
            continue
        geoms = list(cur.geoms) if isinstance(cur, MultiPolygon) else [cur]
        if prev is not None:
            sup = prev.buffer(0.45)       # ~45 deg at 0.2 mm layers + line width tolerance
            for g in geoms:
                if g.area < 0.5:
                    continue
                if not g.intersects(prev):
                    islands.append((round(float(z), 2), round(g.area, 1), [round(v, 1) for v in g.bounds]))
                unsup = g.difference(sup)
                if unsup.area > worst[0]:
                    worst = (unsup.area, round(float(z), 2))
        elif z > lh:
            for g in geoms:
                if g.area > 0.5:
                    islands.append((round(float(z), 2), round(g.area, 1), [round(v, 1) for v in g.bounds]))
        prev = cur
    res["islands"] = islands
    res["worst_unsupported_mm2"] = (round(worst[0], 1), worst[1])
    return res

if __name__ == "__main__":
    for p in sys.argv[1:]:
        r = check(p)
        print(f"{r['name']:38s} watertight={r['watertight']} ext={np.round(r['ext'],1)} fits256={r['fits']} "
              f"islands={len(r['islands'])} worst_unsupported={r['worst_unsupported_mm2']}")
        for isl in r["islands"][:8]:
            print("     island at z", isl)
