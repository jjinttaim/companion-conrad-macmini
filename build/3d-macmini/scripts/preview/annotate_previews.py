"""annotate preview renders (PIL). English labels, IBM Plex (same style as build/3d/print/previews)."""
import os as _os
HERE = _os.path.dirname(_os.path.abspath(__file__))      # scripts/preview
SCRIPTS = _os.path.dirname(HERE)                          # scripts
ROOT = _os.path.dirname(SCRIPTS)                          # 3d-macmini
WORK = _os.environ.get("MACMINI_WORK", "/tmp/companion_macmini_work")  # scratch for renders
import json, os
from PIL import Image, ImageDraw, ImageFont

RAW = _os.path.join(WORK, "renders_raw")
OUT = _os.path.join(ROOT, "previews"); os.makedirs(OUT, exist_ok=True)
FD = _os.path.join(SCRIPTS, "fonts")
def F(name, size): return ImageFont.truetype(os.path.join(FD, name), size)
BOLD, SEMI, MONO = "IBMPlexSans-Bold.ttf", "IBMPlexSans-SemiBold.ttf", "IBMPlexMono-SemiBold.ttf"
INK = (24, 24, 26); MUTED = (110, 110, 112); GREEN = (22, 150, 0); RED = (200, 40, 40); BG = (238, 238, 236)

def dim_v(d, x, y0, y1, text, side="left", col=INK, font=None, tick=14):
    d.line([(x, y0), (x, y1)], fill=col, width=3)
    for y in (y0, y1):
        d.line([(x - tick, y), (x + tick, y)], fill=col, width=3)
    font = font or F(SEMI, 34)
    tw = d.textlength(text, font=font)
    ym = (y0 + y1) / 2 - 22
    tx = x - tw - 22 if side == "left" else x + 22
    d.rectangle([tx - 8, ym - 4, tx + tw + 8, ym + 46], fill=BG)
    d.text((tx, ym), text, font=font, fill=col)

def dim_h(d, y, x0, x1, text, col=INK, font=None, tick=14):
    d.line([(x0, y), (x1, y)], fill=col, width=3)
    for x in (x0, x1):
        d.line([(x, y - tick), (x, y + tick)], fill=col, width=3)
    font = font or F(SEMI, 34)
    tw = d.textlength(text, font=font)
    d.rectangle([(x0 + x1) / 2 - tw / 2 - 10, y - 24, (x0 + x1) / 2 + tw / 2 + 10, y + 24], fill=BG)
    d.text(((x0 + x1) / 2 - tw / 2, y - 22), text, font=font, fill=col)

def ext_line(d, p0, p1, col=MUTED):
    d.line([p0, p1], fill=col, width=2)

# ---------------------------------------------------------------- compare
im = Image.open(f"{RAW}/compare_front.png").convert("RGB")
a = json.load(open(f"{RAW}/compare_front.json"))
W, H = im.size
top_pad, bot_pad = 230, 330
EXTRA_R = 240
cv = Image.new("RGB", (W + EXTRA_R, H + top_pad + bot_pad), BG)
cv.paste(im, (0, top_pad))
cv.paste(im.crop((W - 1, 0, W, H)).resize((EXTRA_R, H)), (W, top_pad))
d = ImageDraw.Draw(cv)
def P(k): return (a[k][0], a[k][1] + top_pad)
d.text((80, 50), "CompAnIon core: Raspberry Pi version vs Mac mini version", font=F(BOLD, 64), fill=INK)
d.text((82, 140), "front view, same scale.  Footprint unchanged: 170 x 140 mm.  Hood, top panel window, judge box unchanged.",
       font=F(SEMI, 34), fill=MUTED)
for side, lab, H_tot, B in (("old", "v1  (Raspberry Pi 5 inside)", 148, 56), ("new", "Mac mini version", 163, 71)):
    lb, rb, rt, rbase, lt = P(f"{side}_left_bottom"), P(f"{side}_right_bottom"), P(f"{side}_right_top"), P(f"{side}_right_base"), P(f"{side}_left_top")
    col = INK if side == "old" else GREEN
    # total height on the left
    x = lb[0] - 40
    ext_line(d, (lt[0] - 4, lt[1]), (x - 16, lt[1]))
    dim_v(d, x, lt[1], lb[1], f"{H_tot}", "left", col, F(BOLD, 40))
    # base height on the right
    x2 = rb[0] + 40
    ext_line(d, (rbase[0] + 4, rbase[1]), (x2 + 16, rbase[1]))
    dim_v(d, x2, rbase[1], rb[1], f"base {B}", "right", col, F(BOLD, 40))
    # width under
    dim_h(d, lb[1] + 60, lb[0], rb[0], "170", INK, F(SEMI, 34))
    tw = d.textlength(lab, font=F(BOLD, 44))
    d.text(((lb[0] + rb[0]) / 2 - tw / 2, lb[1] + 110), lab, font=F(BOLD, 44), fill=col)
notes = ["+15 mm taller base: the Mac mini (50 mm) stands on the floor under the 5.5\" AMOLED.",
         "LEDs move up above the Mac mini; the speaker grille becomes a taller air-intake grille.",
         "Units: mm.  Total height 148 -> 163.  Prints in one piece on a Bambu Lab P1S (256 mm bed)."]
for i, t in enumerate(notes):
    d.text((80, H + top_pad + 175 + i * 46), t, font=F(SEMI, 32), fill=INK if i == 0 else MUTED)
cv.save(f"{OUT}/compare_front.png", optimize=True)

# ---------------------------------------------------------------- section
im = Image.open(f"{RAW}/section.png").convert("RGB")
a = json.load(open(f"{RAW}/section.json"))
W, H = im.size
left_pad, right_pad, top_pad = 0, 0, 160
cv = Image.new("RGB", (W, H + top_pad + 40), BG)
cv.paste(im, (0, top_pad))
d = ImageDraw.Draw(cv)
def P(k): return (a[k][0], a[k][1] + top_pad)
d.text((70, 40), "Section through the core (cut at x = -12 mm, seen from the left)", font=F(BOLD, 56), fill=INK)
d.text((72, 118), "rear on the left, front on the right.  Mac mini and display are dummies at their real sizes.", font=F(SEMI, 32), fill=MUTED)

def callout(anchor, text_lines, tx, ty, col=INK, dot=True):
    f1 = F(BOLD, 34); f2 = F(SEMI, 29)
    w = max(d.textlength(text_lines[0], font=f1), *[d.textlength(t, font=f2) for t in text_lines[1:]] or [0])
    h = 44 + 38 * (len(text_lines) - 1)
    # leader from the nearest box edge
    bx = tx if anchor[0] > tx + w else (tx + w if anchor[0] > tx else tx)
    by = ty + 22
    if tx <= anchor[0] <= tx + w:
        bx = anchor[0]; by = ty + h if anchor[1] > ty else ty
    d.line([(bx, by), anchor], fill=col, width=3)
    if dot:
        d.ellipse([anchor[0] - 7, anchor[1] - 7, anchor[0] + 7, anchor[1] + 7], fill=col)
    d.rectangle([tx - 12, ty - 6, tx + w + 12, ty + h + 4], fill=BG)
    d.text((tx, ty), text_lines[0], font=f1, fill=col)
    for i, t in enumerate(text_lines[1:]):
        d.text((tx, ty + 44 + 38 * i), t, font=f2, fill=MUTED)

callout(P("mirror"), ["half mirror, hood", "unchanged"], 1520, 330)
callout(P("pcb"), ["5.5\" AMOLED, ports to the REAR", "panel underside at 68 mm"], 1480, 560)
callout(P("adapter"), ["HDMI socket + FPC adapter", "3.1 mm above the Mac mini"], 40, 640, GREEN)
callout(P("slot"), ["5 mm cable slot (rear)", "HDMI ribbon + 2 USB go out", "and plug into the Mac mini"], 40, 830)
callout(P("tongue"), ["top-panel tongue", "closes the rear window"], 40, 470)
callout(P("mini"), ["Mac mini M4", "127 x 127 x 50, on the floor"], 860, 1500 - 120 + top_pad - 60)
callout(P("exhaust"), ["air OUT: rear of the foot", "-> open rear window"], 40, 1300, RED)
callout(P("front"), ["air IN: front grille + side slots", "-> front and sides of the foot"], 1440, 1380, (40, 90, 200))
cv.save(f"{OUT}/section.png", optimize=True)

# ---------------------------------------------------------------- rear
im = Image.open(f"{RAW}/rear.png").convert("RGB")
a = json.load(open(f"{RAW}/rear.json"))
W, H = im.size
top_pad = 150
cv = Image.new("RGB", (W, H + top_pad), BG); cv.paste(im, (0, top_pad)); d = ImageDraw.Draw(cv)
def P(k): return (a[k][0], a[k][1] + top_pad)
d.text((70, 40), "Rear: the Mac mini's back shows through one window", font=F(BOLD, 54), fill=INK)
d.text((72, 112), "port shapes are only illustrative (not measured).  Window 116 mm wide, from the floor to the cable slot.", font=F(SEMI, 30), fill=MUTED)
callout(P("window"), ["rear window 116 x 55", "all ports + exhaust open"], 80, 1300)
callout(P("tongue"), ["top-panel tongue"], 1250, 420)
callout(P("slot"), ["5 mm cable slot"], 1250, 560)
callout(P("power_btn"), ["power button: under the mini,", "reach in at the bottom right"], 1300, 1300, GREEN)
cv.save(f"{OUT}/rear.png", optimize=True)

# ---------------------------------------------------------------- exploded
im = Image.open(f"{RAW}/exploded.png").convert("RGB")
a = json.load(open(f"{RAW}/exploded.json"))
a["mirror"] = [1105.0, 527.0]   # visible lower edge of the mirror under the hood
W, H = im.size
right_pad = 1000
cv = Image.new("RGB", (W + right_pad, H), BG); cv.paste(im, (0, 0)); d = ImageDraw.Draw(cv)
def P(k): return tuple(a[k])
X0 = W + 40
d.text((X0, 110), "CompAnIon core, Mac mini version", font=F(BOLD, 52), fill=INK)
d.text((X0 + 2, 182), "exploded view (judge box unchanged)", font=F(SEMI, 32), fill=MUTED)
items = [("hoodback", "hood_back_plate.stl", True), ("hood", "hood_shell.stl", True),
         ("mirror", "half mirror, 3 mm acrylic (laser cut)", False),
         ("panel", "core_top_panel_AMOLED55_macmini.stl  (new)", True),
         ("disp", "5.5\" AMOLED, ports to the rear (bought)", False),
         ("mini", "Mac mini M4 (team's own)", False),
         ("base", "core_base_macmini.stl  (new)", True)]
for i, (k, lab, printed) in enumerate(items):
    n = str(i + 1)
    y = 280 + i * 64
    box_col = INK if printed else (150, 150, 150)
    d.rectangle([X0, y, X0 + 40, y + 40], fill=box_col)
    tw = d.textlength(n, font=F(BOLD, 28)); d.text((X0 + 20 - tw / 2, y + 3), n, font=F(BOLD, 28), fill=(255, 255, 255))
    d.text((X0 + 60, y), lab, font=F(SEMI, 34), fill=INK if printed else MUTED)
    ax, ay = P(k)
    lx = ax + 120
    d.line([(ax, ay), (lx, ay)], fill=INK, width=3)
    d.ellipse([ax - 6, ay - 6, ax + 6, ay + 6], fill=INK)
    d.rectangle([lx, ay - 20, lx + 40, ay + 20], fill=box_col)
    d.text((lx + 20 - tw / 2, ay - 17), n, font=F(BOLD, 28), fill=(255, 255, 255))
y = 280 + len(items) * 64 + 30
d.rectangle([X0, y, X0 + 40, y + 40], fill=INK); d.text((X0 + 60, y), "printed (STL)", font=F(SEMI, 32), fill=INK)
d.rectangle([X0 + 360, y, X0 + 400, y + 40], fill=(150, 150, 150)); d.text((X0 + 420, y), "bought / own", font=F(SEMI, 32), fill=MUTED)
cv.save(f"{OUT}/exploded.png", optimize=True)
print(sorted(os.listdir(OUT)))
