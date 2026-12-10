"""REVISION 1 geometry (LED holder bar and rear ledges on the base). Kept as the record of why
revision 2 exists: with these obstacles the Mac mini does not go in unless its plan-view corner
radius is about 20 mm or more. Revision 2 removed both obstacles from the base; its own straight
drop-in check is printed by companion_print_macmini.py (see build_report_v2.txt).

Can the Mac mini be put into the Mac mini core base by hand? (2D configuration-space check)

The motion is a tilt about the x axis plus a shift in y and z. The base is prismatic in x
piece by piece, so it is enough to look at a few yz cross-sections (the x where an obstacle
starts is where the Mac mini is deepest for that obstacle). For every tilt angle the
obstacles are turned into forbidden regions for the Mac mini's centre (Minkowski sums of
convex polygons), and a graph search looks for a way from "flat on the floor" to "above the
case". The Mac mini is a box here (sharp edges: a little pessimistic), with its plan-view
corners rounded by r (NOT measured, so several values are tried). `grow` makes the Mac mini
bigger on every side except the bottom: the largest grow that still goes in is the spare room.
"""
import math, sys, json
from shapely.geometry import Polygon, MultiPoint, box as sbox, Point
from shapely.ops import unary_union

# ---- numbers from companion_print_macmini.py
IY, FLOOR, BH, TP_Z0 = 67.2, 2.4, 71.0, 68.0
MINI_Y0, MINI_Y1, MINI_H, HALF_W = -59.8, 67.2, 50.0, 63.5
LED_Z, RWIN_HX = 62.5, 58.0

def tri(*p): return Polygon(p)
FLOOR_P = sbox(-200, -50, 200, FLOOR)                       # floor + table
FRONT_WALL = sbox(-70.0, 0, -IY, BH)
FRONT_LEDGE = tri((-IY - .5, TP_Z0), (-IY - .5 + 4.5, TP_Z0), (-IY - .5, TP_Z0 - 4.5))
def led_bar(depth=10.0):
    yb1 = -IY + depth
    return [sbox(-IY - .5, LED_Z - 5, yb1, LED_Z + 5),
            tri((-IY - .5, LED_Z - 5 + .01), (-IY - .5 + depth + .5, LED_Z - 5 + .01), (-IY - .5, LED_Z - 5 + .01 - depth - .5))]
STOP = Polygon([(-IY - .5, FLOOR - .5), (MINI_Y0 - .6, FLOOR - .5), (MINI_Y0 - .6, FLOOR + 10), (MINI_Y0 - 2.6, FLOOR + 12), (-IY - .5, FLOOR + 12)])
REAR_POST = sbox(IY, 0, 70.0, BH)
REAR_LEDGE = tri((IY + .5, TP_Z0), (IY + .5 - 4.5, TP_Z0), (IY + .5, TP_Z0 - 4.5))


def trunc(x, r):
    xc = HALF_W - r
    ax = abs(x)
    if ax <= xc:
        return 0.0
    return r - math.sqrt(max(r * r - (ax - xc) ** 2, 0.0))


def slices(r, bar_depth=10.0, ledge_x0=59.0, leds_in=False):
    """list of (label, x, obstacles)"""
    bar = led_bar(bar_depth)
    out = [("x=3 stop", 3.0, [FLOOR_P, FRONT_WALL, FRONT_LEDGE, STOP]),
           ("x=16 LED bar", 16.0, [FLOOR_P, FRONT_WALL, FRONT_LEDGE] + bar),
           ("x=41 stop+bar", 41.0, [FLOOR_P, FRONT_WALL, FRONT_LEDGE, STOP] + bar),
           ("x=58 rear post", 58.0, [FLOOR_P, FRONT_WALL, FRONT_LEDGE, REAR_POST] + bar),
           (f"x={ledge_x0:g} rear ledge", ledge_x0, [FLOOR_P, FRONT_WALL, FRONT_LEDGE, REAR_POST, REAR_LEDGE] + bar)]
    return out


def mini_rect(x, r, grow):
    c = trunc(x, r)
    return [(MINI_Y0 + c - grow, FLOOR), (MINI_Y1 - c + grow, FLOOR), (MINI_Y1 - c + grow, FLOOR + MINI_H + grow), (MINI_Y0 + c - grow, FLOOR + MINI_H + grow)]


C0 = ((MINI_Y0 + MINI_Y1) / 2, FLOOR + MINI_H / 2)


def rot(pts, th):
    c, s = math.cos(th), math.sin(th)
    return [(C0[0] + (y - C0[0]) * c - (z - C0[1]) * s, C0[1] + (y - C0[0]) * s + (z - C0[1]) * c) for (y, z) in pts]


BOX = sbox(-40, -2, 130, 170)
GOAL_Z = 118.0


def free_space(th, r, grow, sl):
    cobs = []
    for (_, x, obs) in sl:
        R = rot(mini_rect(x, r, grow), th)
        for O in obs:
            ov = list(O.exterior.coords)[:-1]
            cobs.append(MultiPoint([(o[0] - p[0], o[1] - p[1]) for o in ov for p in R]).convex_hull)
    return BOX.difference(unary_union(cobs))


def comps(g):
    if g.is_empty:
        return []
    return [p for p in (g.geoms if hasattr(g, "geoms") else [g]) if p.area > 1e-6]


def search(r, grow, th_lo=-80.0, th_hi=80.0, dth=0.25, bar_depth=10.0, ledge_x0=59.0, verbose=False):
    sl = slices(r, bar_depth, ledge_x0)
    n = int(round((th_hi - th_lo) / dth)) + 1
    ths = [th_lo + i * dth for i in range(n)]
    eps = 68.3 * math.radians(dth) / 2 + 0.01           # sweep error between two neighbouring angles
    layers = []
    for th in ths:
        cs = comps(free_space(math.radians(th), r, grow, sl))
        layers.append([(c, c.buffer(-eps)) for c in cs])
    i0 = min(range(n), key=lambda i: abs(ths[i]))
    # start: flat on the floor (centre shift z = 0), any y
    start = [(i0, k) for k, (c, cb) in enumerate(layers[i0]) if c.intersects(sbox(-1.0, -0.001, 8.0, 0.02))]   # inside the case
    if not start:
        return None
    seen = {s: None for s in start}
    todo = list(start)
    goal = None
    while todo:
        cur = todo.pop(0)
        i, k = cur
        c, cb = layers[i][k]
        if c.bounds[3] >= GOAL_Z:
            goal = cur
            break
        for j in (i - 1, i + 1):
            if 0 <= j < n:
                for k2, (c2, cb2) in enumerate(layers[j]):
                    if (j, k2) not in seen and not cb.is_empty and not cb2.is_empty and cb.intersects(cb2):
                        seen[(j, k2)] = cur
                        todo.append((j, k2))
    if goal is None:
        return None
    path = []
    cur = goal
    while cur is not None:
        path.append(cur)
        cur = seen[cur]
    path.reverse()
    angs = [ths[i] for i, _ in path]
    return {"th_min": min(angs), "th_max": max(angs), "steps": len(path)}


def min_tilt(r, grow, sign, dth=0.25, th_max=80.0, **kw):
    """smallest largest-tilt over all ways in, using only tilts of one sign
    (sign=+1: rear up = front edge first; -1: front up = rear edge first). None = no way in."""
    import heapq
    sl = slices(r, kw.get("bar_depth", 10.0), kw.get("ledge_x0", 59.0))
    n = int(round(th_max / dth)) + 1
    ths = [sign * i * dth for i in range(n)]
    eps = 68.3 * math.radians(dth) / 2 + 0.01
    cache = {}

    def layer(i):
        if i not in cache:
            cs = comps(free_space(math.radians(ths[i]), r, grow, sl))
            cache[i] = [(c, c.buffer(-eps)) for c in cs]
        return cache[i]

    start = [(0, k) for k, (c, cb) in enumerate(layer(0)) if c.intersects(sbox(-1.0, -0.001, 8.0, 0.02))]
    best = {s_: 0.0 for s_ in start}
    heap = [(0.0, s_) for s_ in start]
    while heap:
        cost, (i, k) = heapq.heappop(heap)
        if cost > best.get((i, k), 1e9):
            continue
        c, cb = layer(i)[k]
        if c.bounds[3] >= GOAL_Z:
            return cost
        for j in (i - 1, i + 1):
            if 0 <= j < n:
                for k2, (c2, cb2) in enumerate(layer(j)):
                    nc = max(cost, abs(ths[j]))
                    if nc < best.get((j, k2), 1e9) and not cb.is_empty and not cb2.is_empty and cb.intersects(cb2):
                        best[(j, k2)] = nc
                        heapq.heappush(heap, (nc, (j, k2)))
    return None


if __name__ == "__main__":
    bar_depth = float(sys.argv[1]) if len(sys.argv) > 1 else 10.0
    ledge_x0 = float(sys.argv[2]) if len(sys.argv) > 2 else 59.0
    print(f"LED bar depth {bar_depth} mm, rear ledges start at |x| = {ledge_x0}")
    print("r = plan corner radius of the Mac mini; grow = extra size of the Mac mini per side (mm)")
    print("cell = smallest tilt that works:  F = front edge first (rear up),  R = rear edge first (front up),  - = does not go in")
    grows = (0.0, 0.3, 0.6, 1.0, 1.5)
    print("   r   " + "".join(f"grow {g:<4}        " for g in grows))
    for r in (8, 12, 16, 20, 24, 28, 32):
        row = []
        for g in grows:
            f = min_tilt(r, g, +1, bar_depth=bar_depth, ledge_x0=ledge_x0)
            b = min_tilt(r, g, -1, bar_depth=bar_depth, ledge_x0=ledge_x0)
            row.append(f"F{'-' if f is None else format(f, '.0f'):<3} R{'-' if b is None else format(b, '.0f'):<3}")
        print(f"  {r:3d}  " + "      ".join(f"{c:<11}" for c in row), flush=True)
