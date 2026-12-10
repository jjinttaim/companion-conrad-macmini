"""CompAnIon 조립 설명서(맥미니판)의 그리기 도우미 (ReportLab, A4 가로)."""
import json, math, os
from PIL import Image
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.utils import ImageReader
from reportlab.lib.colors import HexColor, white, black
from reportlab.platypus import Paragraph
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.fonts import addMapping

PW, PH = landscape(A4)
MM = 72.0 / 25.4
M = 11 * MM                        # page margin
HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.environ.get("MANUAL_WORK", "/tmp/companion_manual_macmini")      # 작업 폴더 (새로 그린 그림, 잘라 낸 그림)
IMG = os.path.join(WORK, "img")
# 그림을 찾는 순서: 작업 폴더에 새로 그린 그림이 있으면 그것, 없으면 이 파일 옆 img/ (지금 PDF 에 들어간 그림)
IMG_DIRS = [IMG, os.path.join(HERE, "img")]
CROP = os.path.join(WORK, "img_crop")
os.makedirs(CROP, exist_ok=True)


def img_dir(key):
    """그림(png)과 좌표(json)가 둘 다 있는 첫 폴더. 없으면 None"""
    for d in IMG_DIRS:
        if os.path.exists(os.path.join(d, key + ".png")) and os.path.exists(os.path.join(d, key + ".json")):
            return d
    return None

# 글꼴 폴더: MANUAL_FONTS 환경 변수, 없으면 이 파일 옆의 fonts/
FK = os.path.join(os.environ.get("MANUAL_FONTS", os.path.join(HERE, "fonts")), "")
FL = FK
pdfmetrics.registerFont(TTFont("KR", FK + "IBMPlexSansKR-Regular.ttf"))
pdfmetrics.registerFont(TTFont("KR-L", FK + "IBMPlexSansKR-Light.ttf"))
pdfmetrics.registerFont(TTFont("KR-M", FK + "IBMPlexSansKR-Medium.ttf"))
pdfmetrics.registerFont(TTFont("KR-SB", FK + "IBMPlexSansKR-SemiBold.ttf"))
pdfmetrics.registerFont(TTFont("KR-B", FK + "IBMPlexSansKR-Bold.ttf"))
pdfmetrics.registerFont(TTFont("SANS-B", FL + "IBMPlexSans-Bold.ttf"))
pdfmetrics.registerFont(TTFont("SANS-SB", FL + "IBMPlexSans-SemiBold.ttf"))
pdfmetrics.registerFont(TTFont("MONO", FL + "IBMPlexMono-Medium.ttf"))
pdfmetrics.registerFont(TTFont("MONO-SB", FL + "IBMPlexMono-SemiBold.ttf"))
addMapping("KR", 0, 0, "KR"); addMapping("KR", 1, 0, "KR-B"); addMapping("KR", 0, 1, "KR"); addMapping("KR", 1, 1, "KR-B")
addMapping("KR-M", 0, 0, "KR-M"); addMapping("KR-M", 1, 0, "KR-B"); addMapping("KR-M", 0, 1, "KR-M"); addMapping("KR-M", 1, 1, "KR-B")

INK = HexColor("#000000")
INK2 = HexColor("#2D2D2D")
MUTED = HexColor("#6E6E6E")
RULE = HexColor("#C9C9C9")
SOFT = HexColor("#F3F3F1")
SOFT2 = HexColor("#E9E9E6")
GREEN = HexColor("#2CFF05")
GREEN_D = HexColor("#1A9E00")
PURPLE = HexColor("#BF00FF")
RED = HexColor("#FF2A1A")
METAL = HexColor("#CACACD")


def style(size=10, font="KR", leading=None, color=INK, align=0):
    return ParagraphStyle("s", fontName=font, fontSize=size, leading=leading or size * 1.42,
                          textColor=color, alignment=align, wordWrap=None)


def para(c, text, x, y_top, w, size=10, font="KR", color=INK, leading=None, align=0):
    """draw a paragraph with its top at y_top; returns the height used"""
    p = Paragraph(text, style(size, font, leading, color, align))
    _, h = p.wrap(w, 1000)
    p.drawOn(c, x, y_top - h)
    return h


def para_h(text, w, size=10, font="KR", leading=None):
    p = Paragraph(text, style(size, font, leading))
    return p.wrap(w, 1000)[1]


FALLBACK = set("Ω✓")


def _runs(s, font):
    """split s into (font, text) runs: glyphs Plex Sans KR lacks go to Plex Sans"""
    if not font.startswith("KR") or not (FALLBACK & set(s)):
        return [(font, s)]
    alt = "SANS-B" if font == "KR-B" else "SANS-SB"
    out = []
    for ch in s:
        f = alt if ch in FALLBACK else font
        if out and out[-1][0] == f:
            out[-1] = (f, out[-1][1] + ch)
        else:
            out.append((f, ch))
    return out


def tw(s, size, font="KR"):
    return sum(pdfmetrics.stringWidth(t, f, size) for f, t in _runs(s, font))


def text(c, s, x, y, size=10, font="KR", color=INK, anchor="l"):
    c.setFillColor(color)
    w = tw(s, size, font)
    x0 = x if anchor == "l" else (x - w / 2 if anchor == "c" else x - w)
    for f, t in _runs(s, font):
        c.setFont(f, size)
        c.drawString(x0, y, t)
        x0 += pdfmetrics.stringWidth(t, f, size)


# ----------------------------------------------------------------------------- page furniture
def header(c, section, sub=""):
    y = PH - M + 1.5 * MM
    text(c, "CompAnIon", M, y, 9.5, "SANS-B")
    text(c, "조립 설명서  맥미니판", M + tw("CompAnIon", 9.5, "SANS-B") + 5, y, 9.5, "KR-M", MUTED)
    if section:
        text(c, section, PW - M, y, 9.5, "KR-SB", INK, "r")
    c.setStrokeColor(INK); c.setLineWidth(0.8)
    c.line(M, y - 3.2 * MM, PW - M, y - 3.2 * MM)


def footer(c, n, note="맥미니판 v1  2026-12"):
    text(c, str(n), PW - M, M - 4 * MM, 20, "SANS-B", INK, "r")
    text(c, note, M, M - 2.5 * MM, 7.5, "KR", MUTED)


# ----------------------------------------------------------------------------- shapes
def arrow(c, x0, y0, x1, y1, w=7.0, head=17.0, fill=GREEN, stroke=INK, lw=1.1):
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy)
    if L < 1:
        return
    ux, uy = dx / L, dy / L
    nx, ny = -uy, ux
    hl = min(head, L * 0.6)
    hw = w * 1.35 + 3.5
    bx, by = x1 - ux * hl, y1 - uy * hl
    pts = [(x0 + nx * w / 2, y0 + ny * w / 2), (bx + nx * w / 2, by + ny * w / 2), (bx + nx * hw, by + ny * hw), (x1, y1),
           (bx - nx * hw, by - ny * hw), (bx - nx * w / 2, by - ny * w / 2), (x0 - nx * w / 2, y0 - ny * w / 2)]
    p = c.beginPath()
    p.moveTo(*pts[0])
    for q in pts[1:]:
        p.lineTo(*q)
    p.close()
    c.setFillColor(fill); c.setStrokeColor(stroke); c.setLineWidth(lw); c.setLineJoin(1)
    c.drawPath(p, fill=1, stroke=1)


def curved_arrow(c, cx, cy, r, a0, a1, w=5.0, fill=GREEN, stroke=INK):
    """arc arrow from angle a0 to a1 (degrees, ccw positive) - used for the flip icon"""
    n = 24
    sgn = 1 if a1 > a0 else -1
    head = 13.0
    a_end = a1 - sgn * math.degrees(head * 0.8 / r)
    outer, inner = [], []
    for i in range(n + 1):
        a = math.radians(a0 + (a_end - a0) * i / n)
        outer.append((cx + (r + w / 2) * math.cos(a), cy + (r + w / 2) * math.sin(a)))
        inner.append((cx + (r - w / 2) * math.cos(a), cy + (r - w / 2) * math.sin(a)))
    ae = math.radians(a_end); at = math.radians(a1)
    hw = w * 1.4 + 3
    tip = (cx + r * math.cos(at), cy + r * math.sin(at))
    p = c.beginPath()
    p.moveTo(*outer[0])
    for q in outer[1:]:
        p.lineTo(*q)
    p.lineTo(cx + (r + hw) * math.cos(ae), cy + (r + hw) * math.sin(ae))
    p.lineTo(*tip)
    p.lineTo(cx + (r - hw) * math.cos(ae), cy + (r - hw) * math.sin(ae))
    for q in reversed(inner):
        p.lineTo(*q)
    p.close()
    c.setFillColor(fill); c.setStrokeColor(stroke); c.setLineWidth(1.0); c.setLineJoin(1)
    c.drawPath(p, fill=1, stroke=1)


def flip_icon(c, x, y, s=1.0, label="뒤집기"):
    """LEGO-style 'turn the model over' icon: box outline with a curved arrow; (x, y) = lower-left"""
    w, h = 54 * s, 40 * s
    c.setStrokeColor(INK); c.setLineWidth(1.0); c.setFillColor(white)
    c.roundRect(x, y, w, h, 2, fill=1, stroke=1)
    cx, cy = x + w / 2, y + h / 2 + 1
    c.setFillColor(SOFT2); c.setStrokeColor(INK2); c.setLineWidth(0.8)
    c.rect(cx - 9 * s, cy - 6 * s, 18 * s, 12 * s, fill=1, stroke=1)
    curved_arrow(c, cx, cy, 14 * s, 200, -20, w=3.6 * s)
    if label:
        text(c, label, x + w / 2, y - 9, 8, "KR-SB", INK, "c")


def label_cell(c, x, y, s, size=8.5, fill=INK, color=white, font="KR-SB", pad=4.0, anchor="l"):
    """angular label cell, (x, y) = baseline-left of the box area; returns (w, h)"""
    w = tw(s, size, font) + 2 * pad
    h = size + 2 * pad - 1
    if anchor == "c":
        x -= w / 2
    elif anchor == "r":
        x -= w
    c.setFillColor(fill); c.setStrokeColor(fill)
    c.roundRect(x, y, w, h, 2, fill=1, stroke=0)
    text(c, s, x + pad, y + pad + 0.6, size, font, color)
    return w, h


def callout(c, px, py, lx, ly, s, size=8.5, side="r"):
    """leader line from point (px, py) to a label at (lx, ly)"""
    c.setStrokeColor(INK); c.setLineWidth(0.9)
    c.line(px, py, lx, ly)
    c.setFillColor(white)
    c.circle(px, py, 2.6, fill=1, stroke=1)
    w = tw(s, size, "KR-SB") + 8
    h = size + 7
    bx = lx if side == "r" else lx - w
    label_cell(c, bx, ly - h / 2, s, size)


# 육각 구멍 둥근머리(버튼 머리) 볼트: (머리 지름, 머리 높이, 육각 구멍 맞변 거리) mm
BUTTON_HEAD = {3.0: (5.7, 1.65, 2.0), 2.5: (4.7, 1.4, 1.5)}


def _head_dims(d):
    return BUTTON_HEAD[3.0] if d >= 3 else BUTTON_HEAD[2.5]


def screw_side(c, x, y, d, L, scale=MM, horizontal=True):
    """side view of a hex-socket button-head screw, head top at (x, y) [left-centre], shaft along +x; 1:1 by default"""
    dk, k, _ = _head_dims(d)
    s = scale
    c.setStrokeColor(INK); c.setLineWidth(0.55); c.setFillColor(METAL)
    # head: low dome, flat seat on the shaft side
    p = c.beginPath()
    p.moveTo(x + k * s, y - dk / 2 * s)
    p.lineTo(x + k * 0.72 * s, y - dk / 2 * s)
    p.curveTo(x + k * 0.25 * s, y - dk * 0.47 * s, x, y - dk * 0.36 * s, x, y - dk * 0.24 * s)
    p.lineTo(x, y + dk * 0.24 * s)
    p.curveTo(x, y + dk * 0.36 * s, x + k * 0.25 * s, y + dk * 0.47 * s, x + k * 0.72 * s, y + dk / 2 * s)
    p.lineTo(x + k * s, y + dk / 2 * s)
    p.close()
    c.drawPath(p, fill=1, stroke=1)
    # shaft
    x0 = x + k * s
    r = d / 2 * s
    p = c.beginPath()
    p.moveTo(x0, y - r)
    p.lineTo(x0 + (L - d * 0.25) * s, y - r)
    p.lineTo(x0 + L * s, y - r * 0.45)
    p.lineTo(x0 + L * s, y + r * 0.45)
    p.lineTo(x0 + (L - d * 0.25) * s, y + r)
    p.lineTo(x0, y + r)
    p.close()
    c.drawPath(p, fill=1, stroke=1)
    # thread hatching
    pitch = (0.5 if d >= 3 else 0.45) * s
    c.setLineWidth(0.35); c.setStrokeColor(INK2)
    t = x0 + pitch
    while t < x0 + (L - d * 0.3) * s:
        c.line(t, y - r, t + pitch * 0.9, y + r)
        t += pitch * (2.0 if s < 3 else 1.0)
    return (k + L) * s, dk * s


def screw_head(c, cx, cy, d, scale=MM):
    """end view of the same head: a circle with the hex socket; returns the head diameter drawn"""
    dk, _, af = _head_dims(d)
    s = scale
    c.setStrokeColor(INK); c.setLineWidth(0.55); c.setFillColor(METAL)
    c.circle(cx, cy, dk / 2 * s, fill=1, stroke=1)
    R = af / math.sqrt(3) * s            # 맞변 거리 af 인 육각형의 꼭짓점 반지름
    p = c.beginPath()
    for i in range(6):
        a_ = math.radians(60 * i)
        (p.moveTo if i == 0 else p.lineTo)(cx + R * math.cos(a_), cy + R * math.sin(a_))
    p.close()
    c.setFillColor(INK2)
    c.drawPath(p, fill=1, stroke=1)
    return dk * s


def hex_key(c, x, y, af, long_mm=22, short_mm=9, scale=MM):
    """small L-shaped hex key icon, corner at (x, y), long arm along +x, short arm down"""
    s = scale
    w = max(af * s, 1.6)
    c.setStrokeColor(INK); c.setLineWidth(w + 1.1); c.setLineCap(0); c.setLineJoin(1)
    p = c.beginPath(); p.moveTo(x + long_mm * s, y); p.lineTo(x, y); p.lineTo(x, y - short_mm * s)
    c.drawPath(p, stroke=1, fill=0)
    c.setStrokeColor(METAL); c.setLineWidth(w)
    p = c.beginPath(); p.moveTo(x + long_mm * s - 0.5, y); p.lineTo(x, y); p.lineTo(x, y - short_mm * s + 0.5)
    c.drawPath(p, stroke=1, fill=0)
    c.setLineCap(0); c.setLineJoin(0)


# ----------------------------------------------------------------------------- images
TINT = None      # when set (a reportlab colour), step images are multiplied onto that paper colour


def _rgb(col):
    return tuple(int(round(v * 255)) for v in (col.red, col.green, col.blue))


def has_hangul(s):
    return any(0x1100 <= ord(ch) <= 0x11FF or 0x3130 <= ord(ch) <= 0x318F or 0xAC00 <= ord(ch) <= 0xD7AF for ch in s)

def shot_meta(key):
    return json.load(open(os.path.join(img_dir(key) or IMG, key + ".json")))


def prepare(key, margin=18, extra=(), tint=None):
    """crop a rendered PNG to its drawing + arrows/labels; returns (path, w, h, transform)"""
    meta = shot_meta(key)
    im = Image.open(os.path.join(img_dir(key) or IMG, key + ".png"))
    x0, y0, x1, y1 = meta["bbox"] or (0, 0, im.width, im.height)
    pts = []
    for a in meta.get("arrows", []):
        pts += [a["a2"], a["b2"]]
    for l in meta.get("labels", []):
        pts.append(l["p2"])
    pts += list(extra)
    for (px, py) in pts:
        x0, y0, x1, y1 = min(x0, px - 24), min(y0, py - 24), max(x1, px + 24), max(y1, py + 24)
    x0 = max(0, int(x0 - margin)); y0 = max(0, int(y0 - margin))
    x1 = min(im.width, int(x1 + margin)); y1 = min(im.height, int(y1 + margin))
    cr = im.crop((x0, y0, x1, y1)).convert("RGB")
    if tint is not None:
        from PIL import ImageChops
        cr = ImageChops.multiply(cr, Image.new("RGB", cr.size, _rgb(tint)))
    path = os.path.join(CROP, key + ("_t" if tint is not None else "") + ".png")
    cr.save(path)
    return path, cr.width, cr.height, (x0, y0), meta


def place(c, key, bx, by, bw, bh, align="c", valign="c", arrows=True, labels=None, margin=18, max_scale=None, draw=True):
    """fit a shot into the box (bx, by) lower-left, size (bw, bh). Returns dict with the mapping."""
    path, w, h, (ox, oy), meta = prepare(key, margin, tint=TINT)
    s = min(bw / w, bh / h)
    if max_scale:
        s = min(s, max_scale)
    dw, dh = w * s, h * s
    x = bx + (bw - dw) / 2 if align == "c" else (bx if align == "l" else bx + bw - dw)
    y = by + (bh - dh) / 2 if valign == "c" else (by + bh - dh if valign == "t" else by)
    if draw:
        c.drawImage(ImageReader(path), x, y, dw, dh, mask=None)

    def tp(p):
        return (x + (p[0] - ox) * s, y + dh - (p[1] - oy) * s)
    if arrows and draw:
        for a in meta.get("arrows", []):
            p0, p1 = tp(a["a2"]), tp(a["b2"])
            arrow(c, p0[0], p0[1], p1[0], p1[1], w=6.0, head=15.0)
    pts = {l["id"]: tp(l["p2"]) for l in meta.get("labels", [])}
    return {"x": x, "y": y, "w": dw, "h": dh, "s": s, "tp": tp, "labels": pts}


def have_img(key):
    return img_dir(key) is not None


def thumb(c, key, cx, cy, bw, bh):
    """draw a thumbnail centred in a bw x bh cell"""
    if not have_img(key):
        c.saveState(); c.setStrokeColor(MUTED); c.setDash(2, 2); c.setLineWidth(0.5)
        c.rect(cx - bw / 2 + 2, cy - bh / 2 + 2, bw - 4, bh - 4, fill=0, stroke=1); c.restoreState()
        text(c, key, cx, cy, 5.5, "MONO", MUTED, "c")
        return
    path, w, h, _, _ = prepare(key, margin=6, tint=SOFT)
    s = min(bw / w, bh / h)
    c.drawImage(ImageReader(path), cx - w * s / 2, cy - h * s / 2, w * s, h * s)


# ----------------------------------------------------------------------------- parts box
def parts_box(c, x, y_top, items, max_w=None, cell_h=24 * MM, title=None):
    """items: list of dicts {kind: 'img'|'screw'|'icon', key, n, name, d, L, w(mm cell width)}
    draws a LEGO-style callout box with its top-left at (x, y_top); returns (w, h)"""
    pad = 2.6 * MM
    cells = []
    for it in items:
        cw = it.get("w", 22) * MM
        if it["kind"] == "screw":
            cw = max((it["L"] + 2.2) * MM + 6 * MM, tw(it.get("name", ""), 6.6, "KR") + 4, 15 * MM)
        cells.append(cw)
    W = sum(cells) + pad * (len(cells) + 1)
    H = cell_h + pad
    if title:
        H += 4.6 * MM
    yb = y_top - H
    c.setFillColor(SOFT); c.setStrokeColor(INK); c.setLineWidth(0.9)
    c.roundRect(x, yb, W, H, 2, fill=1, stroke=1)
    if title:
        text(c, title, x + pad, y_top - 3.6 * MM, 7.2, "KR-SB", MUTED)
    cx = x + pad
    for it, cw in zip(items, cells):
        img_h = cell_h - 9.5 * MM
        mid_y = yb + 8.6 * MM + img_h / 2
        if it["kind"] == "img":
            thumb(c, it["key"], cx + cw / 2, mid_y, cw - 1 * MM, img_h)
        elif it["kind"] == "screw":
            sw = (2.2 + it["L"]) * MM
            screw_side(c, cx + cw / 2 - sw / 2, mid_y, it["d"], it["L"])
            text(c, "1:1", cx + cw - 1 * MM, yb + cell_h - 3.0 * MM, 6.0, "MONO", MUTED, "r")
        elif it["kind"] == "icon":
            it["draw"](c, cx + cw / 2, mid_y, cw, img_h)
        text(c, f"{it['n']}x", cx + cw / 2, yb + 4.6 * MM, 10.5, "SANS-B", INK, "c")
        if it.get("name"):
            text(c, it["name"], cx + cw / 2, yb + 1.5 * MM, 6.4, "KR", MUTED, "c")
        cx += cw + pad
    return W, H


def step_num(c, n, x, y_top, size=34):
    text(c, str(n), x, y_top - size * 0.8, size, "SANS-B", INK)
    return tw(str(n), size, "SANS-B")


def note_box(c, x, y_top, w, title, body, kind="warn", size=8.6):
    """caution (black frame, ! icon) or tip (green bar)"""
    pad = 2.6 * MM
    icon_w = 6.5 * MM
    bh = para_h(body, w - pad * 2 - icon_w, size, "KR")
    th = size + 3 if title else 0
    H = bh + th + pad * 2
    yb = y_top - H
    if kind == "warn":
        c.setFillColor(white); c.setStrokeColor(INK); c.setLineWidth(1.2)
        c.roundRect(x, yb, w, H, 2, fill=1, stroke=1)
        c.setFillColor(INK)
        c.roundRect(x + pad, y_top - pad - 4.6 * MM, 4.6 * MM, 4.6 * MM, 1.2, fill=1, stroke=0)
        text(c, "!", x + pad + 2.3 * MM, y_top - pad - 3.55 * MM, 10, "SANS-B", white, "c")
    else:
        c.setFillColor(SOFT); c.setStrokeColor(SOFT)
        c.roundRect(x, yb, w, H, 2, fill=1, stroke=0)
        c.setFillColor(GREEN_D)
        c.rect(x, yb, 1.6 * MM, H, fill=1, stroke=0)
    tx = x + pad + icon_w
    yy = y_top - pad
    if title:
        text(c, title, tx, yy - size, size + 0.4, "KR-B", INK)
        yy -= th
    para(c, body, tx, yy, w - pad * 2 - icon_w, size, "KR")
    return H
