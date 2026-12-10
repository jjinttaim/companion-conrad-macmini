"""Textures for the CompAnIon 3D model (screen faces, seal stickers, chip labels).

The screen images are pre-flipped top-to-bottom because the 5.5-inch AMOLED lies face up
under a 45 degree half mirror (Pepper's ghost): the reflection flips them back upright.
"""
import os
import sys
from PIL import Image, ImageDraw, ImageFont

OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/cm/tex"
FONTS = sys.argv[2] if len(sys.argv) > 2 else "/tmp/cm/fonts"
os.makedirs(OUT, exist_ok=True)

SANS_SB = os.path.join(FONTS, "IBMPlexSans-SemiBold.ttf")
SANS_B = os.path.join(FONTS, "IBMPlexSans-Bold.ttf")
MONO = os.path.join(FONTS, "IBMPlexMono-Medium.ttf")
MONO_SB = os.path.join(FONTS, "IBMPlexMono-SemiBold.ttf")

# Design system tokens (Noir theme)
BLACK = (0, 0, 0)
CHAR_FACE = (0x2D, 0x2D, 0x2D)
EXEC = (0x2C, 0xFF, 0x05)
AUDIT = (0xBF, 0x00, 0xFF)
MOUTH = (0xF2, 0xF2, 0xF2)
INK = (0xF2, 0xF2, 0xF2)
INK_MUTED = (0xA6, 0xA6, 0xA6)
LINE = (0x4A, 0x4A, 0x4A)
BLOCK = (0xFF, 0x4D, 0x4D)
SS = 4  # supersampling


def font(path, px):
    return ImageFont.truetype(path, px * SS)


def icon_shield(d, x, y, s, color, w):
    # shield-check icon from the design system, 24 unit box at (x, y) with scale s
    pts = [(12, 3), (19, 6), (19, 11), (16.5, 17.5), (12, 21), (7.5, 17.5), (5, 11), (5, 6), (12, 3)]
    d.line([(x + px * s, y + py * s) for px, py in pts], fill=color, width=w, joint="curve")
    d.line([(x + 9 * s, y + 12 * s), (x + 11 * s, y + 14 * s), (x + 15 * s, y + 10 * s)], fill=color, width=w, joint="curve")


def icon_power(d, x, y, s, color, w):
    d.line([(x + 12 * s, y + 3 * s), (x + 12 * s, y + 11 * s)], fill=color, width=w)
    d.arc([x + 4 * s, y + 5 * s, x + 20 * s, y + 21 * s], start=-50, end=230, fill=color, width=w)


def face_image(mood):
    W, H = 854, 480  # 16:9, the AMOLED's 1920 x 1080 shape (was 800 x 480 for the 5-inch LCD)
    im = Image.new("RGB", (W * SS, H * SS), BLACK)
    d = ImageDraw.Draw(im)
    s = 6.3 * SS  # scale of the 64-unit logo viewBox
    ox = (W * SS) / 2 - 32 * s
    oy = -22 * SS

    def R(x, y, w, h, r, fill):
        d.rounded_rectangle([ox + x * s, oy + y * s, ox + (x + w) * s, oy + (y + h) * s], radius=r * s, fill=fill)

    R(4, 6, 56, 44, 12, CHAR_FACE)  # face (rounded screen)
    if mood == "blocked":
        R(17, 24.5, 12, 3, 1.5, EXEC)
        R(35, 24.5, 12, 3, 1.5, AUDIT)
    else:
        r = 6.5 if mood == "alert" else 5
        for cx, col in ((23, EXEC), (41, AUDIT)):
            d.ellipse([ox + (cx - r) * s, oy + (26 - r) * s, ox + (cx + r) * s, oy + (26 + r) * s], fill=col)
    R(24, 36, 16, 5, 2.5, MOUTH)  # mouth = judiciary approval button
    R(26, 53, 12, 5, 2.5, CHAR_FACE)  # stand

    # status badge under the face (icon + word, square cell)
    f = font(SANS_SB, 28)
    label = "Blocked" if mood == "blocked" else "Normal"
    tw = d.textlength(label, font=f)
    bw = tw + 44 * SS + 24 * SS
    bh = 46 * SS
    bx = (W * SS - bw) / 2
    by = 410 * SS
    if mood == "blocked":
        d.rounded_rectangle([bx, by, bx + bw, by + bh], radius=2 * SS, fill=BLOCK)
        icon_power(d, bx + 10 * SS, by + 5 * SS, 1.5 * SS, BLACK, int(2.6 * SS))
        d.text((bx + 50 * SS, by + bh / 2), label, font=f, fill=BLACK, anchor="lm")
    else:
        d.rounded_rectangle([bx, by, bx + bw, by + bh], radius=2 * SS, fill=CHAR_FACE, outline=LINE, width=2 * SS)
        icon_shield(d, bx + 10 * SS, by + 5 * SS, 1.5 * SS, INK_MUTED, int(2.6 * SS))
        d.text((bx + 50 * SS, by + bh / 2), label, font=f, fill=INK_MUTED, anchor="lm")
    im = im.resize((W, H), Image.LANCZOS)
    return im


for mood in ("calm", "blocked"):
    upright = face_image(mood)
    upright.save(os.path.join(OUT, f"face_{mood}_upright.png"))
    # what the panel actually shows: flipped top-to-bottom for the half mirror
    upright.transpose(Image.FLIP_TOP_BOTTOM).save(os.path.join(OUT, f"screen_{mood}.png"))


# Tamper-evident seal strip folded over the lid edge: 40 mm wide, 20 mm long at 20 px/mm.
# Top 7 mm (rows 0-140) lies on the lid, the lower 13 mm hangs down the front face.
def seal_strip():
    W, H = 800, 400
    im = Image.new("RGB", (W, H), (236, 236, 232))
    d = ImageDraw.Draw(im)
    for x in range(-H, W, 18):
        d.line([(x, H), (x + H, 0)], fill=(224, 224, 220), width=3)
    d.rectangle([6, 6, W - 7, H - 7], outline=(20, 20, 20), width=4)
    d.line([(6, 140), (W - 7, 140)], fill=(150, 150, 146), width=2)
    d.text((W / 2, 72), "JDG-0001", font=ImageFont.truetype(MONO_SB, 48), fill=(10, 10, 10), anchor="mm")
    d.text((W / 2, 222), "SEALED", font=ImageFont.truetype(SANS_B, 104), fill=(10, 10, 10), anchor="mm")
    d.text((W / 2, 312), "JUDGE CHIP", font=ImageFont.truetype(MONO_SB, 40), fill=(10, 10, 10), anchor="mm")
    d.text((W / 2, 362), "VOID IF REMOVED", font=ImageFont.truetype(MONO, 30), fill=(70, 70, 70), anchor="mm")
    im.save(os.path.join(OUT, "seal_strip.png"))


def seal_dot():
    W = 240
    im = Image.new("RGB", (W, W), (236, 236, 232))
    d = ImageDraw.Draw(im)
    for x in range(-W, W, 16):
        d.line([(x, W), (x + W, 0)], fill=(222, 222, 218), width=3)
    d.ellipse([8, 8, W - 9, W - 9], outline=(20, 20, 20), width=6)
    d.text((W / 2, 98), "VOID", font=ImageFont.truetype(SANS_B, 64), fill=(10, 10, 10), anchor="mm")
    d.text((W / 2, 160), "0001", font=ImageFont.truetype(MONO_SB, 40), fill=(10, 10, 10), anchor="mm")
    im.save(os.path.join(OUT, "seal_dot.png"))


# ESP32-S3-WROOM-1 module top (18 x 25.5 mm at 40 px/mm): shield can + PCB antenna
def wroom():
    W, H = 720, 1020
    im = Image.new("RGB", (W, H), (18, 18, 18))
    d = ImageDraw.Draw(im)
    ant_h = 240
    # antenna area (black solder mask, gold meander trace)
    y0 = 40
    pts = []
    x = 80
    for i in range(9):
        pts += [(x, y0), (x, y0 + 150)] if i % 2 == 0 else [(x, y0 + 150), (x, y0)]
        x += 64
    d.line(pts, fill=(176, 141, 60), width=14)
    # shield can
    d.rectangle([20, ant_h, W - 20, H - 20], fill=(178, 180, 184))
    d.rectangle([20, ant_h, W - 20, H - 20], outline=(140, 142, 146), width=6)
    mf = ImageFont.truetype(MONO_SB, 52)
    sf = ImageFont.truetype(MONO, 40)
    d.text((W / 2, ant_h + 200), "ESP32-S3-WROOM-1", font=mf, fill=(60, 60, 64), anchor="mm")
    d.text((W / 2, ant_h + 290), "N16R8", font=sf, fill=(60, 60, 64), anchor="mm")

    im.save(os.path.join(OUT, "wroom.png"))


# Perfboard carrier (2.54 mm grid) 80 x 56 mm at 20 px/mm
def perfboard():
    W, H = 1600, 1120
    im = Image.new("RGB", (W, H), (164, 112, 58))
    d = ImageDraw.Draw(im)
    p = 2.54 * 20
    yy = p / 2
    while yy < H:
        xx = p / 2
        while xx < W:
            d.ellipse([xx - 13, yy - 13, xx + 13, yy + 13], fill=(196, 160, 96))
            d.ellipse([xx - 6, yy - 6, xx + 6, yy + 6], fill=(40, 26, 12))
            xx += p
        yy += p
    im.save(os.path.join(OUT, "perfboard.png"))


# Relay top label (SRD style relay, 19 x 15.5 mm at 30 px/mm)
def relay_top():
    W, H = 570, 465
    im = Image.new("RGB", (W, H), (28, 74, 196))
    d = ImageDraw.Draw(im)
    f = ImageFont.truetype(SANS_SB, 44)
    m = ImageFont.truetype(MONO, 30)
    d.text((W / 2, 90), "RELAY", font=f, fill=(230, 236, 250), anchor="mm")
    d.text((W / 2, 190), "05VDC", font=m, fill=(230, 236, 250), anchor="mm")
    d.text((W / 2, 250), "10A 250VAC", font=m, fill=(230, 236, 250), anchor="mm")
    d.text((W / 2, 310), "10A 30VDC", font=m, fill=(230, 236, 250), anchor="mm")
    d.text((W / 2, 390), "-SL-C", font=m, fill=(230, 236, 250), anchor="mm")
    im.save(os.path.join(OUT, "relay_top.png"))


seal_strip()
seal_dot()
wroom()
perfboard()
relay_top()
print("textures written to", OUT)
