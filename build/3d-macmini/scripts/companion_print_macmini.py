"""
CompAnIon prototype - 3D print parts, MAC MINI version (CadQuery 2.8)
core base: revision 2 (core_base_macmini_v2)   top panel: revision 3 (..._macmini_v3)

Same as build/3d/print/scripts/companion_print.py, except that the AI core base now
holds the team's Apple Mac mini (M4, 2024: 127 x 127 x 50 mm) instead of a Raspberry Pi 5.

What changed from the original design (everything else is the original design):
  * core base 56 -> 71 mm tall (the Mac mini is 50 mm tall and sits under the display)
  * rear wall: one big window (116 mm wide) that shows the Mac mini's back, so every rear
    port (power, Ethernet, HDMI, 3 x Thunderbolt) and the exhaust at the bottom rear of its
    foot are open, and a finger reaches the power button under the rear left corner
    (seen from the front). The window is cut from the top (no long bridge when printing);
    a tab on the rear edge of the top panel closes only the top 3 mm of it, so a 15.6 mm
    high opening stays above the Mac mini for the display cables (revision 3).
  * floor: two front stops and four side guides locate the Mac mini (0.6 mm clearance)
  * front: the three branch LEDs move up above the Mac mini; the old speaker grille becomes
    a taller air-intake grille (the Mac mini pulls air in at the front and sides of its foot)
  * side walls: low intake slots on the front half (nothing near the rear exhaust)
  * top-panel columns moved to the four corners (the old rear-middle column hit the Mac mini)
  * AMOLED top panel only (the purchase list uses the 5.5" AMOLED)

Revision 2 (2026-12-10, found while writing the assembly manual):
  * The Mac mini must drop STRAIGHT DOWN into the open base. In revision 1 the LED holder bar
    on the front wall overhung its front edge by 2.6 mm and the rear ledges overhung its rear
    corners, so it only went in if its plan corners were rounder than about 20 mm (not measured).
    Now nothing in the base overhangs the Mac mini's footprint:
      - the LED holder bar hangs from the TOP PANEL (it comes down behind the front wall with
        the panel; slots in its underside pass over the light pipes glued into the wall)
      - the rear ledges are gone (the panel is screwed to the rear wall instead)
  * No more screws from underneath. Revision 1 wanted the finished core turned upside down
    to drive four M3 x 12 through the floor - with a 0.7 kg Mac mini loose inside, resting on
    the display. Now: two M3 x 12 from the TOP at the front corners, two M3 x 10 from the REAR
    through the wall posts into two blocks under the panel. The core stays upright, and the
    lid (hood + panel + display + LEDs) lifts off whenever the Mac mini is needed elsewhere.

Revision 3 (2026-12-11, TOP PANEL ONLY - the base and the other 11 parts did not change):
  * In revision 2 the panel had a 13.5 mm deep tongue on its rear edge that left only a 5 mm
    slot over the Mac mini. With the display's sockets facing the rear, that tongue stood
    23 mm behind the HDMI socket: the ~30 mm long HDMI adapter could only be fitted before
    the display was seated, and a straight micro-USB plug could not be used at all.
    Now the tongue is only a 3 mm tab (the panel's own thickness): the opening above the
    Mac mini is 15.6 mm high and 116 mm wide, plugs go straight in from the rear at any
    time, and cables run straight out.
  * The two rear screw blocks are 14 mm tall instead of 11.5 (they end 1.6 mm above the
    Mac mini's top, beside it). They are also feet: if the finished lid is put down on a
    table it stands on them and on the LED bar, not on the HDMI adapter.

2026-12-11 (no printed part changed): the display's sockets were compared with the maker's
product pictures (5.5inch HDMI AMOLED, Rev2.1 and Rev3.1). The HDMI socket is where this model
has it (centre 11.9 mm from the display's centre line, mouth 8.3 mm inside the glass edge).
The micro-USB socket beside it is the one labelled "Power"; its place in the plug check was a
guess and is now the measured one (USB_SOCKET below). The socket labelled "Touch" sits near
the opposite corner, faces the short edge and is not used: CompAnIon needs no touch input.

All numbers are millimetres. Parts are modelled in ASSEMBLY coordinates (core centred at
x = y = 0, base bottom at z = 0, front = -y), then rotated into PRINT orientation for export.

Run:  python3 companion_print_macmini.py <out_dir> [fonts_dir]
"""
import math
import os
import sys

import cadquery as cq

V = cq.Vector
OUT = sys.argv[1] if len(sys.argv) > 1 else "out"
FONTS = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")
os.makedirs(OUT, exist_ok=True)

# ----------------------------------------------------------------------------
# fits and fasteners (FDM holes print ~0.2 mm undersize; these values allow for it)
# ----------------------------------------------------------------------------
M3_PILOT = 2.7     # M3 screw cuts its own thread in PLA
M3_CLEAR = 3.4
M25_PILOT = 2.2    # M2.5 screw cuts its own thread in PLA
M25_CLEAR = 2.9
FIT = 0.3          # clearance per side between printed parts

# ----------------------------------------------------------------------------
# Apple Mac mini (M4 / M4 Pro, 2024). Apple: 5.0 x 5.0 x 2.0 in (127 x 127 x 50 mm).
# Air goes in AND out through the foot: in at the front and sides, out at the rear.
# Power button: underside, rear left corner seen from the front (below the Thunderbolt ports).
# ----------------------------------------------------------------------------
MINI_W, MINI_D, MINI_H = 127.0, 127.0, 50.0
MINI_H_TOL = 0.6          # allow the real one to be a little taller than 50.0
MINI_CLEAR = 0.6          # gap to the stops and guides (per side)
MINI_R_PLAN = 16.0        # plan-view corner radius - NOT MEASURED, only used for the dummy

# ----------------------------------------------------------------------------
# CORE (AI core) main dimensions
# ----------------------------------------------------------------------------
BW, BD = 170.0, 140.0                 # footprint unchanged
WALL, FLOOR = 2.8, 2.4
IX, IY = BW / 2 - WALL, BD / 2 - WALL  # inner half sizes 82.2 / 67.2
TP_T = 3.0                            # top panel thickness
# AMOLED + its PCB = 4.8 mm, 11.0 mm at the HDMI socket (Waveshare wiki). Below that the
# HDMI adapter (FPC kit) needs ~1.5 mm, and we keep ~3 mm of air over the Mac mini.
DISP_DEPTH = 11.0
HDMI_ADAPTER = 1.5
MINI_Z0 = FLOOR                                     # the Mac mini stands on the floor
MINI_TOP = MINI_Z0 + MINI_H                         # 52.4 (nominal)
TP_Z0 = 68.0                                        # panel underside (was 53)
# stack: mini top 52.4 (+0.6 tolerance) + 2.5 air + 1.5 HDMI adapter + 11.0 display = 68
BH = TP_Z0 + TP_T                                   # 71  (was 56)
HOOD_Y0, HOOD_Y1, HOOD_H = -30.0, 70.0, 92.0        # hood unchanged
HW = 3.0                              # hood wall
HOOD_TOP = BH + HOOD_H                # 163 (was 148)
BACK_Z = (BH + 20.0, BH + 80.0)       # back-plate screw heights (same place on the hood)

# Mac mini position: centred in x, back face flush with the inside of the rear wall
MINI_X0, MINI_X1 = -MINI_W / 2, MINI_W / 2
MINI_Y1 = IY                          # 67.2  back face
MINI_Y0 = MINI_Y1 - MINI_D            # -59.8 front face

# rear window (shows the whole back of the Mac mini) and the top-panel tongue that closes it
RWIN_HX = 58.0                        # window x = -58 .. 58 (narrower than the mini: it can't slide out)
TONGUE_Z0 = TP_Z0                     # 68.0 (revision 3): the rear tab is as thick as the panel, so the
# window stays open from the Mac mini's top (52.4) to the panel's underside: 15.6 mm.
# (HDMI adapter + USB plugs go in from the rear here; the cables drop to the Mac mini's back)
GAUGE_SLOT_Z = MINI_TOP + 5.1         # 57.5: window top of the printed rear gauge (kept from revision 2,
# so that file does not change; every Mac mini port is below its top edge anyway)

# half mirror: glass lower surface plane y + z = GLASS_C (glass rests on lower rib)
GLASS_T, GLASS_W, GLASS_L = 3.0, 161.0, 120.0
GLASS_C = BH + 60.0                   # 131 (was 116 with BH 56) - same place on the hood
GROOVE = 3.6
RIB_T = 2.4
GROOVE_C = GLASS_C + (GROOVE / 2) * math.sqrt(2)   # groove centre plane
HOOD_WIN_Z = BH + 46.0                             # hood window centre (was 102)
SCREEN_Y = GLASS_C - HOOD_WIN_Z                    # 14: image centred in hood window

# display (AMOLED only)
AMOLED = dict(name="amoled", x=0.0, active=(121.76, 68.70), win=(124.0, 70.4),
              outline=(140.4, 74.76), thick=4.8)

# columns under the four corners of the top panel. The two FRONT ones take an M3 x 12 from
# the top (through the panel); the two rear ones only carry the panel.
COLS = [(-77.5, -62.5), (77.5, -62.5), (77.5, 62.5), (-77.5, 62.5)]
FRONT_COLS = COLS[:2]
COL_TOP = TP_Z0 - 0.2                 # 67.8: 0.2 mm under the panel, so the lid always seats on the wall
                                      # tops and the front ledge; the screws close the last 0.2 mm
COL_PILOT = 12.0                      # pilot depth in the front columns (M3 x 12: 9 mm of thread)
# the panel's rear edge is screwed to the rear wall posts: M3 x 10 from the rear, horizontal,
# into a block under the panel (outside the Mac mini's footprint, above its top)
REAR_SCREW_X, REAR_SCREW_Z = 68.5, 62.0
REAR_BLOCK = dict(x0=64.7, x1=72.2, depth=10.0, z0=54.0)   # revision 3: 14 mm tall (was z0 56.5), also the lid's feet
# hood screw tabs (screws from under the top panel, M3 x 8)
HOOD_SCREWS = [(-76.5, -22.0), (76.5, -22.0), (-76.5, 46.0), (76.5, 46.0)]
LED_X = (22.0, 42.0, 62.0)             # EXECUTIVE / AUDIT / JUDICIARY
LED_Z = 62.5                           # above the Mac mini (was 38)
# LED holder bar under the top panel (revision 2; it was on the base's front wall)
LEDBAR = dict(x0=LED_X[0] - 6.0, x1=LED_X[-1] + 6.0, depth=10.0, z0=LED_Z - 5.0)
LP = 5.7                               # light pipe cross-section (5.7 x 5.7 x 5 long)
LABEL_Z = LED_Z - 8.0                  # 54.5
GRILLE = dict(xc=-28.0, n=13, pitch=4.4, w=2.2, z0=9.0, z1=56.0)   # intake grille (was z 9..31)
WORDMARK_Z = 14.0                      # unchanged

# Mac mini locating blocks on the floor (they touch flat parts of the case, not the corners)
STOP_H = 12.0
FRONT_STOPS_X = (6.0, 44.0)            # right half: the grille is on the left half
SIDE_GUIDES_Y = ((-15.0, -5.0), (35.0, 45.0))

# ----------------------------------------------------------------------------
# JUDGE box (unchanged)
# ----------------------------------------------------------------------------
JW, JD, JH = 160.0, 100.0, 62.0
JWALL, JFLOOR, JCH = 2.6, 2.4, 6.0
JIX, JIY = JW / 2 - JWALL, JD / 2 - JWALL      # 77.4 / 47.4
LID_T = 3.0
J_BOSS = [(sx * 73.0, sy * 43.0) for sx in (-1, 1) for sy in (-1, 1)]
RELAY = dict(x0=-68.0, y0=-44.0, w=76.0, d=56.0, hx=69.6, hy=49.4, standoff=5.0)
BTN = dict(x=45.0, y=0.0, hole=25.5, pins=37.7, below=52.4)
WIN = dict(x=-38.0, y=3.0, w=62.0, h=50.0, acr=(80.0, 68.0), acr_t=2.0)
ESP = dict(x0=-75.4, yc=14.0, L=57.15, W=27.94, ant=6.24)
DECK_Z0, DECK_T = 47.6, 2.4                     # deck top at 50
DECK_POSTS = [(-73.0, -20.0, 8.0), (-73.0, 34.0, 8.0), (-17.0, 34.0, 6.4)]   # x, y, diameter
IND_X, IND_Z = 20.0, (36.0, 24.0)               # CAMERA POWER (white), BLOCKED (red)
IO = dict(x=56.0, z0=8.0, t=2.4)


# ----------------------------------------------------------------------------
# solid helpers (unchanged)
# ----------------------------------------------------------------------------
def box(x0, x1, y0, y1, z0, z1):
    return cq.Solid.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))


def cbox(cx, cy, cz, sx, sy, sz):
    return box(cx - sx / 2, cx + sx / 2, cy - sy / 2, cy + sy / 2, cz - sz / 2, cz + sz / 2)


def cyl(r, p, d, h):
    return cq.Solid.makeCylinder(r, h, V(*p), V(*d))


def zcyl(x, y, z0, z1, d):
    return cyl(d / 2, (x, y, z0), (0, 0, 1), z1 - z0)


def prism(pts, axis, a0, a1):
    """polygon pts in the plane normal to `axis`, extruded from a0 to a1."""
    def p3(p, a):
        if axis == "x":
            return V(a, p[0], p[1])
        if axis == "y":
            return V(p[0], a, p[1])
        return V(p[0], p[1], a)
    w = cq.Wire.makePolygon([p3(p, a0) for p in pts], close=True)
    f = cq.Face.makeFromWires(w)
    d = {"x": V(a1 - a0, 0, 0), "y": V(0, a1 - a0, 0), "z": V(0, 0, a1 - a0)}[axis]
    return cq.Solid.extrudeLinear(f, d)


def rrect_prism(cx, cy, w, h, r, z0, z1):
    """rounded rectangle (in xy) from z0 to z1"""
    wp = cq.Workplane("XY").workplane(offset=z0).center(cx, cy).rect(w, h).extrude(z1 - z0)
    if r > 0:
        wp = wp.edges("|Z").fillet(r)
    return wp.val()


def rrect_prism_y(cx, cz, w, h, r, y0, y1):
    """rounded rectangle in the xz plane (x width w, z height h) from y0 to y1"""
    s = rrect_prism(0, 0, w, h, r, 0, y1 - y0)
    s = s.rotate(V(0, 0, 0), V(1, 0, 0), -90)          # +z -> +y
    return s.translate(V(cx, y0, cz))


def rrect_prism_x(cy, cz, w, h, r, x0, x1):
    """rounded rectangle in the yz plane (y width w, z height h) from x0 to x1"""
    s = rrect_prism(0, 0, h, w, r, 0, x1 - x0)          # local x->z, y->y
    s = s.rotate(V(0, 0, 0), V(0, 1, 0), 90)            # +z -> +x, +x -> -z
    return s.translate(V(x0, cy, cz))


def stadium(axis, c, along, across, thick_axis_range):
    """slot through a wall. axis = wall normal ('x','y','z'); c = centre (2 coords in wall
    plane); along = long size (the second in-plane axis: z for walls, y for floors);
    across = width; rounded ends."""
    a0, a1 = thick_axis_range
    r = across / 2
    L = max(along - across, 0.01)
    if axis == "y":      # wall in xz plane, slot long along z
        x, z = c
        return box(x - r, x + r, a0, a1, z - L / 2, z + L / 2).fuse(
            cyl(r, (x, a0, z - L / 2), (0, 1, 0), a1 - a0), cyl(r, (x, a0, z + L / 2), (0, 1, 0), a1 - a0))
    if axis == "x":      # wall in yz plane, slot long along z
        y, z = c
        return box(a0, a1, y - r, y + r, z - L / 2, z + L / 2).fuse(
            cyl(r, (a0, y, z - L / 2), (1, 0, 0), a1 - a0), cyl(r, (a0, y, z + L / 2), (1, 0, 0), a1 - a0))
    x, y = c             # floor, slot long along y
    return box(x - r, x + r, y - L / 2, y + L / 2, a0, a1).fuse(
        zcyl(x, y - L / 2, a0, a1, across), zcyl(x, y + L / 2, a0, a1, across))


def fuse_all(shapes):
    s = shapes[0]
    if len(shapes) > 1:
        s = s.fuse(*shapes[1:])
    return s.clean()


def cut_all(base, cutters):
    if not cutters:
        return base
    return base.cut(*cutters).clean()


def text_solid(txt, size, depth, font, x, y, z, halign="center", valign="center", mirror=False):
    path = os.path.join(FONTS, font)
    if not os.path.exists(path):
        return None
    wp = cq.Workplane("XY").workplane(offset=z).center(x, y)
    t = wp.text(txt, size, depth, fontPath=path, halign=halign, valign=valign, kind="regular")
    s = t.val()
    if mirror:
        s = s.mirror("YZ", V(x, y, z))
    return s


def text_front(txt, size, font, x, z, y_face, depth=0.6, halign="center"):
    """text cut into a wall face that looks toward -y (front faces). Reads left-to-right
    for a viewer standing in front."""
    t = text_solid(txt, size, 2.0, font, 0, 0, 0, halign=halign)
    if t is None:
        return None
    t = t.rotate(V(0, 0, 0), V(1, 0, 0), 90)          # up -> +z, extrusion -> -y (spans y -2..0)
    return t.translate(V(x, y_face + depth, z))


def chamfer_window(solid, face_sel, size):
    """chamfer the edges of the largest inner loop (the window) on the face picked by
    face_sel ('<Y', '>Z', ...). Returns the input unchanged if OCC refuses."""
    try:
        f = cq.Workplane().add(solid).faces(face_sel).val()
        loops = sorted(f.innerWires(), key=lambda w: w.BoundingBox().DiagonalLength, reverse=True)
        if not loops:
            return solid
        r = solid.chamfer(size, None, loops[0].Edges())
        if not r.isValid():
            print("  chamfer result invalid - skipped")
            return solid
        return r
    except Exception as e:  # pragma: no cover
        print("  chamfer skipped:", e)
        return solid


def tri_gusset_x(x0, x1, y_wall, z_top, depth, sign):
    """45 deg support under a block that sticks out of a wall facing +-y.
    triangle in yz: wall face at y_wall, protrudes `depth` toward sign*y, top at z_top."""
    yw, yo = y_wall, y_wall + sign * depth
    return prism([(yw, z_top), (yo, z_top), (yw, z_top - depth)], "x", x0, x1)


def guide_block(x0, x1, y0, y1, z0, z1, lead_face, lead=2.0):
    """locating block with a 45 deg lead-in chamfer on the top edge of the face that touches
    the Mac mini ('+x', '-x', '+y', '-y' = the face pointing that way)."""
    b = box(x0, x1, y0, y1, z0, z1)
    if lead_face in ("+x", "-x"):
        xe = x1 if lead_face == "+x" else x0
        s = 1 if lead_face == "+x" else -1
        c = prism([(xe + s * 0.01, z1 + 0.01), (xe - s * lead, z1 + 0.01), (xe + s * 0.01, z1 - lead)], "y", y0 - 1, y1 + 1)
        # prism in plane normal to y: points are (x, z)
    else:
        ye = y1 if lead_face == "+y" else y0
        s = 1 if lead_face == "+y" else -1
        c = prism([(ye + s * 0.01, z1 + 0.01), (ye - s * lead, z1 + 0.01), (ye + s * 0.01, z1 - lead)], "x", x0 - 1, x1 + 1)
    return b.cut(c).clean()


# ----------------------------------------------------------------------------
# CORE BASE (Mac mini)
# ----------------------------------------------------------------------------
def core_base():
    outer = cq.Workplane("XY").box(BW, BD, BH, centered=(True, True, False)).edges("|Z").chamfer(1.0).val()
    s = outer.cut(box(-IX, IX, -IY, IY, FLOOR, BH + 1))
    add = []
    # columns under the four corners of the top panel
    for (x, y) in COLS:
        add.append(zcyl(x, y, FLOOR - 0.5, COL_TOP, 10.0))
        sx, sy = (1 if x > 0 else -1), (1 if y > 0 else -1)      # two webs tie each column to its corner
        xa, xb = sorted((x, sx * (IX + 0.5)))
        ya, yb = sorted((y, sy * (IY + 0.5)))
        add.append(box(xa, xb, y - 2.0, y + 2.0, FLOOR - 0.5, COL_TOP))
        add.append(box(x - 2.0, x + 2.0, ya, yb, FLOOR - 0.5, COL_TOP))
    # front ledge carrying the top panel (45 deg underside): only left of the LED holder bar,
    # which hangs from the panel and comes down behind the right half of the front wall
    add.append(tri_gusset_x(-72, LEDBAR["x0"] - 2.5, -IY - 0.5, TP_Z0, 4.5, +1))
    # (no rear ledges and nothing else above the Mac mini's footprint: it drops straight in)
    # Mac mini front stops (in front of its front face) and side guides
    for x in FRONT_STOPS_X:
        add.append(guide_block(x - 3.0, x + 3.0, -IY - 0.5, MINI_Y0 - MINI_CLEAR, FLOOR - 0.5, FLOOR + STOP_H, "+y"))
    for (ya, yb) in SIDE_GUIDES_Y:
        add.append(guide_block(MINI_X1 + MINI_CLEAR, MINI_X1 + MINI_CLEAR + 4.0, ya, yb, FLOOR - 0.5, FLOOR + STOP_H, "-x"))
        add.append(guide_block(MINI_X0 - MINI_CLEAR - 4.0, MINI_X0 - MINI_CLEAR, ya, yb, FLOOR - 0.5, FLOOR + STOP_H, "+x"))
    s = s.fuse(*add).clean()

    cut = []
    # rear window: cut from the top of the wall down to the floor (no bridge when printing).
    # The top panel's rear tab closes it above TONGUE_Z0 (= the panel's own thickness).
    cut.append(box(-RWIN_HX, RWIN_HX, IY - 1.0, BD / 2 + 1, FLOOR, BH + 1))
    # side walls: low intake slots on the front half (keep away from the rear exhaust)
    for sx in (-1, 1):
        x0, x1 = (IX - 1, BW / 2 + 1) if sx > 0 else (-BW / 2 - 1, -IX + 1)
        for i in range(12):
            cut.append(stadium("x", (-50.0 + i * 5.0, 25.0), 30.0, 2.4, (x0, x1)))
    # floor slots under the side gaps (only help if the base stands on feet taller than 2 mm)
    for sx in (-1, 1):
        for xo in (71.0, 75.5, 80.0):
            cut.append(stadium("z", (sx * xo, -33.0), 30.0, 2.4, (-1, FLOOR + 1)))
    # front intake grille (was the speaker grille), now taller
    g = GRILLE
    zc, L = (g["z0"] + g["z1"]) / 2, g["z1"] - g["z0"]
    for i in range(g["n"]):
        x = g["xc"] - (g["n"] - 1) / 2 * g["pitch"] + i * g["pitch"]
        cut.append(stadium("y", (x, zc), L, g["w"], (-BD / 2 - 1, -IY + 1)))
    # LED windows through the front wall (the 5.7 mm light pipes are glued in from outside and
    # stick 2.2 mm into the case; the LEDs sit in the holder bar under the top panel)
    for x in LED_X:
        cut.append(box(x - 3.0, x + 3.0, -BD / 2 - 1, -IY + 1, LED_Z - 3.0, LED_Z + 3.0))
    # front columns: pilot hole from the top for the panel screws (M3 x 12 through the panel)
    for (x, y) in FRONT_COLS:
        cut.append(zcyl(x, y, COL_TOP - COL_PILOT, COL_TOP + 1, M3_PILOT))
    # rear wall posts: clearance holes for the two horizontal panel screws (M3 x 10)
    for sx in (-1, 1):
        cut.append(cyl(M3_CLEAR / 2, (sx * REAR_SCREW_X, IY - 1.0, REAR_SCREW_Z), (0, 1, 0), WALL + 2.0))
    # rubber feet recesses (12 mm bumpers)
    for x in (-62.0, 62.0):
        for y in (-52.0, 52.0):
            cut.append(zcyl(x, y, -1, 0.6, 12.6))
    # front printing (debossed 0.6 mm): branch names under the LEDs + wordmark
    for lab, x in zip(("EXECUTIVE", "AUDIT", "JUDICIARY"), LED_X):
        t = text_front(lab, 3.0, "IBMPlexMono-SemiBold.ttf", x, LABEL_Z, -BD / 2)
        if t is not None:
            cut.append(t)
    t = text_front("CompAnIon", 10.0, "IBMPlexSans-Bold.ttf", 32.0, WORDMARK_Z, -BD / 2)
    if t is not None:
        cut.append(t)
    return cut_all(s, cut)


# ----------------------------------------------------------------------------
# CORE TOP PANEL (AMOLED) with the rear tongue
# ----------------------------------------------------------------------------
def core_top_panel(disp=AMOLED):
    hx, hy = IX - FIT, IY - FIT
    s = box(-hx, hx, -hy, hy, TP_Z0, BH)
    add = []
    ox, oy = disp["outline"][0] / 2 + 0.3, disp["outline"][1] / 2 + 0.3
    for sx in (-1, 1):
        for sy in (-1, 1):   # L-shaped corner guides, 1.5 mm tall
            cx, cy = disp["x"] + sx * ox, SCREEN_Y + sy * oy
            add.append(box(min(cx, cx + sx * 1.2), max(cx, cx + sx * 1.2),
                           min(cy - sy * 10, cy + sy * 1.2), max(cy - sy * 10, cy + sy * 1.2), TP_Z0 - 1.5, TP_Z0 + 0.5))
            add.append(box(min(cx - sx * 10, cx + sx * 1.2), max(cx - sx * 10, cx + sx * 1.2),
                           min(cy, cy + sy * 1.2), max(cy, cy + sy * 1.2), TP_Z0 - 1.5, TP_Z0 + 0.5))
    for sx in (-1, 1):   # clip bosses (AMOLED back is 4.8 mm below the panel)
        add.append(zcyl(sx * 75.5, SCREEN_Y, TP_Z0 - disp["thick"] - 0.4, TP_Z0 + 0.5, 6.5))
    # rear tab: fills the top of the base's rear window (TONGUE_Z0 .. BH), flush outside
    add.append(box(-RWIN_HX + FIT, RWIN_HX - FIT, hy - 0.5, BD / 2, TONGUE_Z0, BH))
    # LED holder bar: hangs under the front edge, behind the base's front wall
    lb = LEDBAR
    add.append(box(lb["x0"], lb["x1"], -hy, -IY + lb["depth"], lb["z0"], TP_Z0 + 0.5))
    # rear screw blocks (M3 x 10 from the rear through the base's wall posts)
    rb = REAR_BLOCK
    for sx in (-1, 1):
        xa, xb = sorted((sx * rb["x0"], sx * rb["x1"]))
        add.append(box(xa, xb, hy - rb["depth"], hy, rb["z0"], TP_Z0 + 0.5))
    s = s.fuse(*add).clean()
    cut = []
    ww, wh = disp["win"]
    cut.append(rrect_prism(disp["x"], SCREEN_Y, ww, wh, 1.5, TP_Z0 - 10, BH + 1))
    for (x, y) in FRONT_COLS:                                  # panel screws from the top
        cut.append(zcyl(x, y, TP_Z0 - 1, BH + 1, M3_CLEAR))
    for (x, y) in HOOD_SCREWS:
        cut.append(zcyl(x, y, TP_Z0 - 1, BH + 1, M3_CLEAR))
    for sx in (-1, 1):
        cut.append(zcyl(sx * 75.5, SCREEN_Y, TP_Z0 - 10, TP_Z0 + 1.2, M25_PILOT))
    # LED bar: slot that passes over the light pipe (open downward) + 5 mm LED hole from behind
    for x in LED_X:
        cut.append(box(x - LP / 2 - 0.45, x + LP / 2 + 0.45, -hy - 1, -IY + 2.4, lb["z0"] - 1, LED_Z + LP / 2 + 0.45))
        cut.append(cyl(2.6, (x, -IY + 2.2, LED_Z), (0, 1, 0), lb["depth"]))
    for sx in (-1, 1):                                         # rear block pilot holes
        cut.append(cyl(M3_PILOT / 2, (sx * REAR_SCREW_X, hy - rb["depth"] + 0.5, REAR_SCREW_Z), (0, 1, 0), rb["depth"]))
    s = cut_all(s, cut)
    return chamfer_window(s, ">Z", 0.8)          # 0.8 mm chamfer on the visible window edge


def amoled_clip():
    """flat clip that presses the AMOLED's short edge (with a foam pad) - print 2"""
    s = rrect_prism(0, 0, 13.0, 12.0, 2.0, 0, 2.0)
    return s.cut(zcyl(-3.0, 0, -1, 3, M25_CLEAR)).clean()


# ----------------------------------------------------------------------------
# HOOD (Pepper's ghost box) + back plate - unchanged (only moved up with BH)
# ----------------------------------------------------------------------------
def hood_shell():
    yc = (HOOD_Y0 + HOOD_Y1) / 2
    outer = (cq.Workplane("XY").box(BW, HOOD_Y1 - HOOD_Y0, HOOD_H, centered=(True, True, False))
             .edges("|Y and >Z").fillet(12.0).edges("|Z").chamfer(1.0)
             .translate((0, yc, BH)).val())
    inner_back = HOOD_Y1 + 1
    cav = (cq.Workplane("XY").box(BW - 2 * HW, inner_back - (HOOD_Y0 + HW), HOOD_H - HW + 1, centered=(True, False, False))
           .edges("|Y and >Z").fillet(12.0 - HW).translate((0, HOOD_Y0 + HW, BH - 1)).val())
    s = outer.cut(cav)
    add = []
    # glass groove ribs on both side walls
    gw = BW / 2 - HW          # 82 inner face
    rib_in = gw - 4.5
    r2 = math.sqrt(2)
    lo0, lo1 = GROOVE_C - (GROOVE / 2 + RIB_T) * r2, GROOVE_C - (GROOVE / 2) * r2   # y+z bands
    hi0, hi1 = GROOVE_C + (GROOVE / 2) * r2, GROOVE_C + (GROOVE / 2 + RIB_T) * r2
    clip_box = box(-gw - 0.5, gw + 0.5, HOOD_Y0 + HW - 0.5, HOOD_Y1 - 4.0, BH + 0.6, HOOD_TOP - HW + 0.5)
    za, zb = BH - 16.0, HOOD_TOP + 12.0
    for c0, c1 in ((lo0, lo1), (hi0, hi1)):
        # band c0 <= y+z <= c1 in the yz plane: parallelogram, long enough, then clipped
        pts = [(c0 - za, za), (c1 - za, za), (c1 - zb, zb), (c0 - zb, zb)]
        for sx in (-1, 1):
            x0, x1 = (rib_in, gw + 0.5) if sx > 0 else (-gw - 0.5, -rib_in)
            add.append(prism(pts, "x", x0, x1).intersect(clip_box))
    # screw tabs to the top panel (pilot from below)
    for (x, y) in HOOD_SCREWS:
        sx = 1 if x > 0 else -1
        xa, xb = (x - 4.5, gw + 0.5) if sx > 0 else (-gw - 0.5, x + 4.5)
        if y < 0:   # front tabs sit on the front wall (no overhang when printed front-down)
            add.append(box(xa, xb, HOOD_Y0 + HW - 0.5, y + 4.5, BH, BH + 8.0))
        else:       # rear tabs: 45 deg lead-in on their front face
            xi, xo = (xa, xb) if sx > 0 else (xb, xa)
            pts = [(xo, y + 4.5), (xi, y + 4.5), (xi, y - 4.5), (xo, y - 4.5 - abs(xo - xi))]   # 45 deg
            add.append(prism(pts, "z", BH, BH + 8.0))
    # back-plate screw blocks on the side walls; 45 deg underside when printed front-down.
    for z in BACK_Z:
        for sx in (-1, 1):
            xw, xi = sx * (gw + 0.5), sx * 74.0
            yb = HOOD_Y1 - 3.0
            pts = [(xw, yb), (xi, yb), (xi, yb - 10.0), (xw, yb - 10.0 - (gw + 0.5 - 74.0))]
            add.append(prism(pts, "z", z - 4.0, z + 4.0))
    s = s.fuse(*add).clean()
    cut = []
    # front window 144 x 72, r6 (1 mm chamfer added on the outside edge below)
    cut.append(rrect_prism_y(0, HOOD_WIN_Z, 144.0, 72.0, 6.0, HOOD_Y0 - 1, HOOD_Y0 + HW + 1))
    for (x, y) in HOOD_SCREWS:
        cut.append(zcyl(x, y, BH - 1, BH + 8.0 - 1.0, M3_PILOT))
    for z in BACK_Z:
        for sx in (-1, 1):
            cut.append(cyl(M3_PILOT / 2, (sx * 78.0, HOOD_Y1 - 3.0 - 9.0, z), (0, 1, 0), 9.5))
    s = cut_all(s, cut)
    return chamfer_window(s, "<Y", 1.0)


def hood_back():
    gw = BW / 2 - HW - 0.2
    prof = (cq.Workplane("XY").box(2 * gw, 3.0, (HOOD_TOP - HW - 0.2) - BH, centered=(True, False, False))
            .edges("|Y and >Z").fillet(12.0 - HW - 0.2).translate((0, HOOD_Y1 - 3.0, BH)).val())
    cut = []
    for z in BACK_Z:
        for sx in (-1, 1):
            cut.append(cyl(M3_CLEAR / 2, (sx * 78.0, HOOD_Y1 - 4, z), (0, 1, 0), 6))
    return cut_all(prof, cut)


# ----------------------------------------------------------------------------
# JUDGE BOX (unchanged)
# ----------------------------------------------------------------------------
def judge_outline(z0, z1, inset=0.0, ch=JCH):
    w, d = JW - 2 * inset, JD - 2 * inset
    c = max(ch - inset * math.tan(math.radians(22.5)), 0.2)
    return cq.Workplane("XY").box(w, d, z1 - z0, centered=(True, True, False)).edges("|Z").chamfer(c).translate((0, 0, z0)).val()


def judge_shell():
    s = judge_outline(0, JH).cut(judge_outline(JFLOOR, JH + 1, inset=JWALL))
    add = []
    for (x, y) in J_BOSS:
        add.append(zcyl(x, y, JFLOOR - 0.5, JH, 8.0))
    r = RELAY
    rx = [r["x0"] + (r["w"] - r["hx"]) / 2, r["x0"] + (r["w"] + r["hx"]) / 2]
    ry = [r["y0"] + (r["d"] - r["hy"]) / 2, r["y0"] + (r["d"] + r["hy"]) / 2]
    for x in rx:
        for y in ry:
            add.append(zcyl(x, y, JFLOOR - 0.5, JFLOOR + r["standoff"], 6.0))
    for (x, y, d) in DECK_POSTS:
        add.append(zcyl(x, y, JFLOOR - 0.5, DECK_Z0, d))
    yb0 = -JIY
    add.append(box(IND_X - 6, IND_X + 6, yb0 - 0.5, yb0 + 10, IND_Z[1] - 5, IND_Z[0] + 5))
    add.append(tri_gusset_x(IND_X - 6, IND_X + 6, yb0 - 0.5, IND_Z[1] - 5 + 0.01, 10.5, +1))
    for sx in (-1, 1):
        xa, xb = sorted((sx * (IO["x"] + 2.0), sx * (IO["x"] + 8.0)))
        add.append(box(xa, xb, JIY - 5.6, JIY + 0.5, JFLOOR - 0.5, JH))          # stem + lip block
    s = s.fuse(*add).clean()
    cut = []
    for (x, y) in J_BOSS:
        cut.append(zcyl(x, y, JH - 10, JH + 1, M3_PILOT))
    for x in rx:
        for y in ry:
            cut.append(zcyl(x, y, JFLOOR + r["standoff"] - 6, JFLOOR + r["standoff"] + 1, M25_PILOT))
    for (x, y, d) in DECK_POSTS:
        cut.append(zcyl(x, y, DECK_Z0 - 8, DECK_Z0 + 1, M3_PILOT))
    for sx in (-1, 1):
        xa, xb = sorted((sx * (IO["x"] - 1.0), sx * (IO["x"] + 6.0)))
        cut.append(box(xa, xb, JIY - IO["t"] - 0.6, JIY + 0.01, JFLOOR, JH + 1))
    cut.append(box(-IO["x"], IO["x"], JIY - 1, JD / 2 + 1, IO["z0"], JH + 1))          # rear opening
    for z in IND_Z:
        cut.append(box(IND_X - 3.0, IND_X + 3.0, -JD / 2 - 1, -JIY + 2.2, z - 3.0, z + 3.0))
        cut.append(cyl(2.6, (IND_X, -JIY + 2.2, z), (0, 1, 0), 10))
    zc = DECK_Z0 + DECK_T + 1.6 + 1.6
    cut.append(rrect_prism_x(ESP["yc"], zc, 28.0, 10.0, 2.0, -JW / 2 - 1, -JIX + 1))
    for x in (-60.0, 60.0):
        for y in (-35.0, 35.0):
            cut.append(zcyl(x, y, -1, 0.6, 12.6))
    for lab, z in zip(("CAMERA POWER", "BLOCKED"), IND_Z):
        t = text_front(lab, 2.8, "IBMPlexSans-SemiBold.ttf", IND_X + 5.5, z, -JD / 2, halign="left")
        if t is not None:
            cut.append(t)
    return cut_all(s, cut)


def judge_lid():
    z0 = JH
    s = judge_outline(z0, z0 + LID_T)
    add = []
    li = 0.3
    add.append(box(-50, 50, -JIY + li, -JIY + li + 1.6, z0 - 3.0, z0 + 0.5))
    for sx in (-1, 1):
        xa, xb = sorted((sx * (JIX - li), sx * (JIX - li - 1.6)))
        add.append(box(xa, xb, -30, 30, z0 - 3.0, z0 + 0.5))
    ax, ay = WIN["acr"][0] / 2 - 4.5, WIN["acr"][1] / 2 - 4.5
    for sx in (-1, 1):
        for sy in (-1, 1):
            add.append(zcyl(WIN["x"] + sx * ax, WIN["y"] + sy * ay, z0 - 6.0, z0 + 0.5, 6.0))
    s = s.fuse(*add).clean()
    cut = []
    for (x, y) in J_BOSS:
        cut.append(zcyl(x, y, z0 - 1, z0 + LID_T + 1, M3_CLEAR))
    cut.append(zcyl(BTN["x"], BTN["y"], z0 - 1, z0 + LID_T + 1, BTN["hole"]))
    for sx in (-1, 1):
        cut.append(zcyl(BTN["x"] + sx * BTN["pins"] / 2, BTN["y"], z0 - 1, z0 + LID_T + 1, 3.5))
    cut.append(rrect_prism(WIN["x"], WIN["y"], WIN["w"], WIN["h"], 2.0, z0 - 1, z0 + LID_T + 1))
    for sx in (-1, 1):
        for sy in (-1, 1):
            cut.append(zcyl(WIN["x"] + sx * ax, WIN["y"] + sy * ay, z0 - 7.0, z0 + LID_T, M25_PILOT))
    return cut_all(s, cut)


def judge_deck():
    z0, z1 = DECK_Z0, DECK_Z0 + DECK_T
    s = box(-77.0, -6.0, -26.0, 38.0, z0, z1)
    e = ESP
    xl, xr = e["x0"], e["x0"] + e["L"]
    y0, y1 = e["yc"] - e["W"] / 2, e["yc"] + e["W"] / 2
    cut = [box(xl + 2.5, xr - 2.5, y0 - 1.5, y1 + 1.5, z0 - 1, z1 + 1)]
    for xa, xb in ((xl - 0.6, xl + 2.6), (xr - 2.6, xr + 0.6)):     # header notches
        cut.append(box(xa, xb, y0 - 1.5, y0 + 3.5, z0 - 1, z1 + 1))
        cut.append(box(xa, xb, y1 - 3.5, y1 + 1.5, z0 - 1, z1 + 1))
    cut.append(box(-60.0, -34.0, -22.5, -4.0, z1 - 0.6, z1 + 1))
    for x in (-63.5, -30.5):
        cut.append(box(x - 0.9, x + 0.9, -17.5, -9.0, z0 - 1, z1 + 1))
    cut.append(rrect_prism(-20.0, -13.0, 10.0, 18.0, 2.0, z0 - 1, z1 + 1))
    for (x, y, d) in DECK_POSTS:
        cut.append(zcyl(x, y, z0 - 1, z1 + 1, M3_CLEAR))
    return cut_all(s, cut)


def judge_io_plate(kind="jacks"):
    t = IO["t"]
    y1 = JIY - 0.3
    y0 = y1 - t
    xw = IO["x"] + 5.5
    s = box(-xw, xw, y0, y1, JFLOOR + 0.3, JH - 0.2)
    cut = []
    if kind == "slot":
        r = 4.75
        cut.append(box(-48.0 + r, 48.0 - r, y0 - 1, y1 + 1, 30.0 - r, 30.0 + r))
        for x in (-48.0 + r, 48.0 - r):
            cut.append(cyl(r, (x, y0 - 1, 30.0), (0, 1, 0), t + 2))
        for x in (-36.0, -12.0, 12.0, 36.0):
            for dx in (-3.5, 3.5):
                cut.append(box(x + dx - 0.9, x + dx + 0.9, y0 - 1, y1 + 1, 16.5, 21.5))
    if kind == "jacks":
        labels = ["IN A", "IN B", "1", "2", "3", "4"]
        for i, lab in enumerate(labels):
            x = -42.5 + i * 17.0
            cut.append(cyl(4.1, (x, y0 - 1, 30.0), (0, 1, 0), t + 2))
            tx = text_solid(lab, 4.2, 2.0, "IBMPlexMono-SemiBold.ttf", 0, 0, 0)
            if tx is not None:
                tx = tx.rotate(V(0, 0, 0), V(1, 0, 0), 90).rotate(V(0, 0, 0), V(0, 0, 1), 180)
                tx = tx.translate(V(x, y1 - 0.6, 19.0))
                cut.append(tx)
    return cut_all(s, cut)


def light_pipes(n):
    parts = []
    for i in range(n):
        x = (i - (n - 1) / 2) * 10.0
        parts.append(box(x - 2.85, x + 2.85, -2.85, 2.85, 0, 5.0))
    return fuse_all(parts)


def fit_coupon():
    bx = 22.0
    s = box(0, 84, 0, 44, 0, 3.0)
    add = [zcyl(62, 33, 0, 8, 8.0), zcyl(74, 33, 0, 8, 8.0), zcyl(62, 11, 0, 8, 7.0), zcyl(74, 11, 0, 8, 7.0)]
    s = s.fuse(*add).clean()
    cut = [zcyl(bx, 22, -1, 4, BTN["hole"]),
           zcyl(bx - BTN["pins"] / 2, 22, -1, 4, 3.5), zcyl(bx + BTN["pins"] / 2, 22, -1, 4, 3.5),
           zcyl(48, 33, -1, 4, 8.2),
           box(45, 51, 8, 14, -1, 4),
           zcyl(62, 33, 1, 9, M3_PILOT), zcyl(74, 33, -1, 9, M3_CLEAR),
           zcyl(62, 11, 1, 9, M25_PILOT), zcyl(74, 11, -1, 9, M25_CLEAR)]
    return cut_all(s, cut)


def macmini_rear_gauge():
    """the rear opening of the assembled core (base wall + top-panel tongue) as one flat
    frame, measured from the Mac mini's BOTTOM (its own foot = 0). Stand it on the table
    behind the Mac mini and plug every cable in through the window: if all plugs go in
    fully, the base will fit. ~20 min."""
    t = WALL
    z_win_top = GAUGE_SLOT_Z - MINI_Z0        # 55.1 above the mini's bottom (the real opening is 65.6)
    h = BH - MINI_Z0                          # 68.6
    s = box(-BW / 2, BW / 2, 0, t, 0, h)
    s = s.cut(box(-RWIN_HX, RWIN_HX, -1, t + 1, -1, z_win_top)).clean()
    # tick marks on the outer face at the nominal Mac mini top (50 mm above its bottom)
    for sx in (-1, 1):
        xa, xb = sorted((sx * RWIN_HX, sx * (RWIN_HX + 4.0)))
        s = s.cut(box(xa, xb, t - 0.6, t + 1, MINI_H - 0.3, MINI_H + 0.3)).clean()
    lab = text_solid("MAC MINI REAR GAUGE  116 x 55.1", 3.2, 2.0, "IBMPlexMono-SemiBold.ttf", 0, 0, 0)
    if lab is not None:   # on the outer (+y) face, readable from behind
        lab = lab.rotate(V(0, 0, 0), V(1, 0, 0), 90).rotate(V(0, 0, 0), V(0, 0, 1), 180)
        lab = lab.translate(V(0, t - 0.6, z_win_top + 6.8))
        s = s.cut(lab).clean()
    return s


# ----------------------------------------------------------------------------
# dummies (not printed): Mac mini, AMOLED + HDMI socket + FPC adapter - for checks/renders
# ----------------------------------------------------------------------------
def macmini_dummy(rounded=True):
    if rounded:
        b = rrect_prism(0, (MINI_Y0 + MINI_Y1) / 2, MINI_W, MINI_D, MINI_R_PLAN, MINI_Z0 + 4.0, MINI_TOP)
        foot = zcyl(0, (MINI_Y0 + MINI_Y1) / 2, MINI_Z0, MINI_Z0 + 4.2, 112.0)
        return b.fuse(foot).clean()
    return box(MINI_X0, MINI_X1, MINI_Y0, MINI_Y1, MINI_Z0, MINI_TOP + MINI_H_TOL)


def amoled_dummy():
    """display lying face up under the panel, ports toward the REAR (+y): rotated 180 deg
    from the concept model so the HDMI cable goes straight out the back."""
    ox, oy = AMOLED["outline"]
    panel = rrect_prism(0, SCREEN_Y, ox, oy, 4.0, TP_Z0 - 2.4, TP_Z0)
    pcb = rrect_prism(-0.7, SCREEN_Y, 132.0, 71.5, 2.0, TP_Z0 - 4.8, TP_Z0 - 3.2)
    # HDMI socket (concept: x 4.5..19.5, 16.4..29.1 mm toward the port edge) - mirrored
    sock = box(-19.5, -4.5, SCREEN_Y + 16.4, SCREEN_Y + 29.1, TP_Z0 - DISP_DEPTH, TP_Z0 - 4.8)
    return fuse_all([panel, pcb, sock, hdmi_adapter_dummy()])


def hdmi_adapter_dummy():
    """FPC HDMI adapter (kit part A1) plugged into the display, sticking out toward the rear,
    1.5 mm lower than the socket: 22 x 27 x 7.7 mm, 9 mm of it inside the socket"""
    return box(-23.0, -1.0, SCREEN_Y + 29.1 - 9.0, SCREEN_Y + 29.1 + 18.0,
               TP_Z0 - DISP_DEPTH - HDMI_ADAPTER, TP_Z0 - 4.8)


# The display's micro-USB "Power" socket, next to the HDMI socket. Measured on the maker's product
# picture (Rev3.1 back view, 0.156 mm per pixel, about +-0.5 mm): centre 32.2 mm from the display's
# centre line, 7.5 mm wide, mouth 10.0 mm inside the glass edge (27.4 mm from the centre).
# Until 2026-12-11 this was a guess: centre 30.0, mouth 32.0 from the centre. Height is still a guess.
USB_SOCKET = dict(x0=-35.95, x1=-28.45, y_face=SCREEN_Y + 27.4, zc=TP_Z0 - 4.8 - 1.4)


def usb_plug_dummy(thick=8.0, width=11.0, length=30.0):
    """STRAIGHT micro-USB plug in the display's Power socket (socket position from the maker's
    picture; the plug's size is a guess): moulded body `thick` x `width`, `length` mm long from
    the socket face, then the first 15 mm of a 4.5 mm cable. It ends behind the rear face of
    the base."""
    u = USB_SOCKET
    xc = (u["x0"] + u["x1"]) / 2
    body = box(xc - width / 2, xc + width / 2, u["y_face"] + 1.0, u["y_face"] + 1.0 + length,
               u["zc"] - thick / 2, u["zc"] + thick / 2)
    cable = cyl(2.25, (xc, u["y_face"] + 1.0 + length, u["zc"]), (0, 1, 0), 15.0)
    return fuse_all([body, cable])


# ----------------------------------------------------------------------------
# print orientation
# ----------------------------------------------------------------------------
def to_bed(shape, rot=None):
    s = shape
    if rot == "flip":                      # upside down about x
        s = s.rotate(V(0, 0, 0), V(1, 0, 0), 180)
    elif rot == "front_down":              # -y face to the bed
        s = s.rotate(V(0, 0, 0), V(1, 0, 0), 90)
    elif rot == "back_down":               # +y face to the bed
        s = s.rotate(V(0, 0, 0), V(1, 0, 0), -90)
    bb = s.BoundingBox()
    return s.translate(V(-(bb.xmin + bb.xmax) / 2, -(bb.ymin + bb.ymax) / 2, -bb.zmin))


PARTS = {}


def build_all():
    print("core_base (Mac mini) ...", flush=True)
    PARTS["core_base_macmini_v2"] = (core_base(), None)
    print("top panel ...", flush=True)
    PARTS["core_top_panel_AMOLED55_macmini_v3"] = (core_top_panel(AMOLED), "flip")
    print("hood ...", flush=True)
    PARTS["hood_shell"] = (hood_shell(), "front_down")
    PARTS["hood_back_plate"] = (hood_back(), "back_down")
    print("judge ...", flush=True)
    PARTS["judge_shell"] = (judge_shell(), None)
    PARTS["judge_lid"] = (judge_lid(), "flip")
    PARTS["judge_deck"] = (judge_deck(), None)
    PARTS["judge_io_plate_jacks"] = (judge_io_plate("jacks"), "front_down")
    PARTS["judge_io_plate_slot"] = (judge_io_plate("slot"), "front_down")
    print("small parts ...", flush=True)
    PARTS["light_pipes_x5"] = (light_pipes(5), None)
    PARTS["amoled_clip_x2"] = (fuse_all([amoled_clip().translate(V(-8, 0, 0)), amoled_clip().translate(V(8, 0, 0))]), None)
    PARTS["fit_test_coupon"] = (fit_coupon(), None)
    PARTS["macmini_rear_gauge"] = (macmini_rear_gauge(), "front_down")


def half_mirror(chamfer=6.0):
    c = chamfer
    w2, L = GLASS_W / 2, GLASS_L
    pts = [(-w2 + c, 0), (w2 - c, 0), (w2, c), (w2, L - c), (w2 - c, L), (-w2 + c, L), (-w2, L - c), (-w2, c)]
    f = cq.Face.makeFromWires(cq.Wire.makePolygon([V(x, -u, 0) for (x, u) in pts], close=True))
    s = cq.Solid.extrudeLinear(f, V(0, 0, GLASS_T))
    s = s.rotate(V(0, 0, 0), V(1, 0, 0), -45)
    y_low = GLASS_C - BH                     # lower-surface bottom edge sits on the panel
    return s.translate(V(0, y_low, BH))


JUDGE_AT = V(200.0, 0.0, 0.0)               # judge box position in the assembly file


def assembly():
    a = cq.Assembly(name="CompAnIon_macmini_print_assembly")
    col = {"black": cq.Color(0.08, 0.08, 0.09), "glass": cq.Color(0.6, 0.7, 0.75, 0.35),
           "white": cq.Color(0.9, 0.9, 0.88), "clear": cq.Color(0.9, 0.95, 1.0, 0.5),
           "alu": cq.Color(0.75, 0.76, 0.78), "disp": cq.Color(0.1, 0.15, 0.35)}
    for n in ("core_base_macmini_v2", "core_top_panel_AMOLED55_macmini_v3", "hood_shell", "hood_back_plate"):
        a.add(PARTS[n][0], name=n, color=col["black"])
    a.add(half_mirror(), name="half_mirror_3mm_acrylic", color=col["glass"])
    a.add(macmini_dummy(), name="DUMMY_mac_mini_M4", color=col["alu"])
    a.add(amoled_dummy(), name="DUMMY_amoled_5_5_with_fpc_adapter", color=col["disp"])
    for n in ("judge_shell", "judge_lid", "judge_deck", "judge_io_plate_jacks"):
        a.add(PARTS[n][0].translate(JUDGE_AT), name=n, color=col["white"] if n != "judge_deck" else col["black"])
    acr = rrect_prism(WIN["x"], WIN["y"], WIN["acr"][0], WIN["acr"][1], 3.0, JH + LID_T, JH + LID_T + WIN["acr_t"])
    a.add(acr.translate(JUDGE_AT), name="judge_window_2mm_acrylic", color=col["clear"])
    return a


def led_dummy(x):
    """5 mm LED in the holder bar under the top panel (flange against the bar's rear face)"""
    y_fl = -IY + LEDBAR["depth"]                      # bar rear face = flange seat
    y_tip = y_fl - 7.6
    dome = cq.Solid.makeSphere(2.5, V(x, y_tip + 2.5, LED_Z))
    body = cyl(2.5, (x, y_tip + 2.5, LED_Z), (0, 1, 0), 5.1)
    flange = cyl(2.9, (x, y_fl, LED_Z), (0, 1, 0), 1.0)
    return fuse_all([dome, body, flange])


def light_pipe_dummy(x):
    """light pipe glued into the front wall window, flush outside, 2.2 mm proud inside"""
    return box(x - LP / 2, x + LP / 2, -BD / 2, -BD / 2 + 5.0, LED_Z - LP / 2, LED_Z + LP / 2)


def interference_report():
    """volumes of overlap between the dummies and the printed core parts (should all be ~0),
    plus the two motions of the assembly: the Mac mini dropping straight into the open base,
    and the lid (top panel with its LED bar and rear blocks) coming down onto the base."""
    mini_box = macmini_dummy(rounded=False)          # SQUARE plan corners, 0.6 mm taller: worst case
    disp = amoled_dummy()
    base = PARTS["core_base_macmini_v2"][0]
    panel = PARTS["core_top_panel_AMOLED55_macmini_v3"][0]
    leds = fuse_all([led_dummy(x) for x in LED_X])
    pipes = fuse_all([light_pipe_dummy(x) for x in LED_X])
    pairs = [("mac mini box (+0.6 mm taller)", mini_box, "core_base_macmini_v2"),
             ("mac mini box (+0.6 mm taller)", mini_box, "core_top_panel_AMOLED55_macmini_v3"),
             ("mac mini box (+0.6 mm taller)", mini_box, "DISPLAY"),
             ("AMOLED + HDMI adapter", disp, "core_base_macmini_v2"),
             ("AMOLED + HDMI adapter", disp, "core_top_panel_AMOLED55_macmini_v3"),
             ("top panel (LED bar, rear blocks)", panel, "core_base_macmini_v2"),
             ("top panel (LED bar, rear blocks)", panel, "hood_shell"),
             ("3 LEDs in the bar", leds, "core_base_macmini_v2"),
             ("3 LEDs in the bar", leds, "core_top_panel_AMOLED55_macmini_v3"),
             ("3 light pipes in the wall", pipes, "core_base_macmini_v2"),
             ("3 light pipes in the wall", pipes, "core_top_panel_AMOLED55_macmini_v3"),
             ("half mirror", half_mirror(), "hood_shell"),
             ("half mirror", half_mirror(), "core_top_panel_AMOLED55_macmini_v3")]
    out = []
    for name, a, bname in pairs:
        b = disp if bname == "DISPLAY" else PARTS[bname][0]
        try:
            v = a.intersect(b).Volume()
        except Exception as e:  # pragma: no cover
            v = float("nan")
        out.append((name, bname, v))
        print(f"  overlap {name:32s} x {bname:34s} = {v:8.3f} mm3", flush=True)
    v = leds.intersect(mini_box).Volume() + leds.intersect(pipes).Volume()
    out.append(("3 LEDs", "mac mini box + light pipes", v))
    print(f"  overlap {'3 LEDs in the bar':32s} x {'mac mini box, light pipes':34s} = {v:8.3f} mm3", flush=True)
    # motion 1: the Mac mini (square box) lifted straight up out of the open base
    worst = 0.0
    for dz in range(0, 82, 2):
        worst = max(worst, base.intersect(mini_box.translate(V(0, 0, float(dz)))).Volume())
    out.append(("mac mini box lifted 0..80 mm", "core_base_macmini_v2", worst))
    print(f"  DROP-IN  mac mini box lifted straight up 0..80 mm: largest overlap with the base = {worst:.3f} mm3", flush=True)
    # motion 2: the lid lifted straight up off the base (panel + LEDs against base + light pipes)
    lid = fuse_all([panel, leds])
    fixed = fuse_all([base, pipes])
    worst = 0.0
    for dz in (0.0, 0.5, 1.0, 2.0, 3.0, 4.0, 6.0, 8.0, 10.0, 12.0, 14.0, 16.0, 20.0):
        worst = max(worst, fixed.intersect(lid.translate(V(0, 0, dz))).Volume())
    out.append(("lid lifted 0..20 mm", "base + light pipes", worst))
    print(f"  LID      top panel + LEDs lifted straight up 0..20 mm: largest overlap with base + light pipes = {worst:.3f} mm3", flush=True)
    # motion 3 (revision 3): the HDMI adapter pushed into the seated display from the rear, and a
    # straight USB plug in place. Both against the lid, the base and the Mac mini box.
    adapter, usb = hdmi_adapter_dummy(), usb_plug_dummy()
    world = fuse_all([panel, base, mini_box])
    worst = 0.0
    for dy in (0.0, 2.0, 4.0, 6.0, 9.0, 12.0, 20.0, 30.0, 40.0):
        worst = max(worst, world.intersect(adapter.translate(V(0, dy, 0))).Volume())
    out.append(("HDMI adapter pulled 0..40 mm to the rear", "panel + base + mac mini box", worst))
    print(f"  PLUG-IN  HDMI adapter pulled straight to the rear 0..40 mm: largest overlap with panel, base, mac mini box = {worst:.3f} mm3", flush=True)
    worst = 0.0
    for dy in (0.0, 3.0, 6.0, 12.0, 25.0, 40.0):
        worst = max(worst, world.intersect(usb.translate(V(0, dy, 0))).Volume())
    out.append(("straight USB plug pulled 0..40 mm to the rear", "panel + base + mac mini box", worst))
    print(f"  PLUG-IN  straight micro-USB plug (8 x 11 x 30 mm + cable) pulled to the rear 0..40 mm: largest overlap = {worst:.3f} mm3", flush=True)
    print(f"  straight USB plug: {TONGUE_Z0 - (USB_SOCKET['zc'] + 4.0):.1f} mm under the panel's rear tab,"
          f" {USB_SOCKET['zc'] - 4.0 - (MINI_TOP + MINI_H_TOL):.1f} mm over the Mac mini (+0.6)")
    # the finished lid put down on a table: it stands on the front edge of the LED bar and the
    # front edges of the rear blocks; how far above the table is the HDMI adapter?
    d_bar, d_blk, d_ad = TP_Z0 - LEDBAR["z0"], TP_Z0 - REAR_BLOCK["z0"], DISP_DEPTH + HDMI_ADAPTER
    y_bar, y_blk = -(IY - FIT), (IY - FIT) - REAR_BLOCK["depth"]
    slope = (d_blk - d_bar) / (y_blk - y_bar)
    y_ad = SCREEN_Y + 29.1 - 9.0                       # the adapter's front end is the closest point
    clear = d_bar + (y_ad - y_bar) * slope - d_ad
    print(f"  lid on a table: stands on the rear blocks ({d_blk:.1f} mm) and the LED bar ({d_bar:.1f} mm);"
          f" HDMI adapter ({d_ad:.1f} mm) stays {clear:.1f} mm above the table")
    # clearances
    print(f"  gap mac mini top (nominal {MINI_TOP:.1f}) -> HDMI adapter bottom {TP_Z0 - DISP_DEPTH - HDMI_ADAPTER:.1f}"
          f" = {TP_Z0 - DISP_DEPTH - HDMI_ADAPTER - MINI_TOP:.1f} mm")
    print(f"  gap mac mini top -> AMOLED PCB {TP_Z0 - 4.8:.1f} = {TP_Z0 - 4.8 - MINI_TOP:.1f} mm")
    print(f"  gap mac mini top -> LED bar {LEDBAR['z0']:.1f} = {LEDBAR['z0'] - MINI_TOP:.1f} mm")
    print(f"  rear blocks end at {REAR_BLOCK['z0']:.1f} = {REAR_BLOCK['z0'] - MINI_TOP:.1f} mm above the Mac mini's top,"
          f" and {REAR_BLOCK['x0'] - MINI_X1:.1f} mm outside its side")
    print(f"  rear cable opening above the Mac mini = {TONGUE_Z0 - MINI_TOP:.1f} mm high, {2 * RWIN_HX:.0f} mm wide")
    print(f"  panel screws: M3 x 12 from the top, {COL_TOP - (BH - 12.0):.1f} mm of thread in the front columns;"
          f" M3 x 10 from the rear, {(IY - FIT) - (BD / 2 - 10.0):.1f} mm in the panel blocks")
    return out


if __name__ == "__main__":
    build_all()
    print(f"BH={BH} TP_Z0={TP_Z0} HOOD_TOP={HOOD_TOP} GLASS_C={GLASS_C} SCREEN_Y={SCREEN_Y}")
    interference_report()
    assembly().save(os.path.join(OUT, "_assembly_amoled_macmini.step"))
    for name, (shape, rot) in PARTS.items():
        assert shape.isValid(), name
        bed = to_bed(shape, rot)
        cq.exporters.export(cq.Workplane().add(bed), os.path.join(OUT, name + ".stl"), tolerance=0.03, angularTolerance=0.15)
        cq.exporters.export(cq.Workplane().add(bed), os.path.join(OUT, name + ".step"))
        bb = bed.BoundingBox()
        print(f"{name:34s} {bb.xlen:6.1f} x {bb.ylen:6.1f} x {bb.zlen:6.1f}  vol {shape.Volume()/1000:7.1f} cm3", flush=True)
    # dummies for the preview renders
    for name, shp in (("DUMMY_mac_mini", macmini_dummy()), ("DUMMY_amoled", amoled_dummy()),
                      ("DUMMY_half_mirror", half_mirror())):
        cq.exporters.export(cq.Workplane().add(shp), os.path.join(OUT, name + "_assembly_pos.stl"), tolerance=0.05, angularTolerance=0.2)
    for name in ("core_base_macmini_v2", "core_top_panel_AMOLED55_macmini_v3", "hood_shell", "hood_back_plate"):
        cq.exporters.export(cq.Workplane().add(PARTS[name][0]), os.path.join(OUT, name + "_assembly_pos.stl"), tolerance=0.05, angularTolerance=0.2)
