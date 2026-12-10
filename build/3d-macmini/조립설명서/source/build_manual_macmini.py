"""CompAnIon 조립 설명서, 맥미니판 (한국어, 레고 설명서 방식).

쓰는 법:
    python3 build_manual_macmini.py [출력.pdf]
그림은 <작업 폴더>/img (MANUAL_WORK, 새로 그린 것)에서 먼저 찾고, 없으면 이 파일 옆 img/ 에서 읽습니다.
글꼴은 MANUAL_FONTS 폴더, 없으면 이 파일 옆 fonts/ 입니다 (README 참고).
"""
import sys, os, math, re
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from lib import *
import lib
from reportlab.lib.colors import HexColor, white

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(lib.WORK, "out", "CompAnIon_조립설명서_맥미니.pdf")
os.makedirs(os.path.dirname(os.path.abspath(OUT)), exist_ok=True)
c = canvas.Canvas(OUT, pagesize=(PW, PH))
c.setTitle("CompAnIon 조립 설명서 맥미니판 (v1)")
c.setAuthor("CompAnIon team")
c.setSubject("3D 프린트 외장 조립 순서 (맥미니판)")
PAGE = [0]

# ---------------------------------------------------------------- 글꼴에 없는 글자 찾기 (있으면 끝에 알려 줌)
MISSING = {}
try:
    from fontTools.ttLib import TTFont as _FT
    _CMAP = {}
    for _name, _file in (("KR", "IBMPlexSansKR-Regular.ttf"), ("SANS", "IBMPlexSans-SemiBold.ttf"), ("MONO", "IBMPlexMono-Medium.ttf")):
        _CMAP[_name] = set(_FT(lib.FK + _file).getBestCmap().keys())

    def _check(s, font):
        fam = "MONO" if font.startswith("MONO") else ("SANS" if font.startswith("SANS") else "KR")
        for ch in re.sub(r"<[^>]+>", "", s):
            if ch in " \n":
                continue
            if fam == "KR" and ch in lib.FALLBACK:
                continue
            if ord(ch) not in _CMAP[fam]:
                MISSING.setdefault((fam, ch), s[:40])
    _text0, _para0 = lib.text, lib.para

    def text(c_, s, x, y, size=10, font="KR", color=INK, anchor="l"):
        _check(s, font)
        return _text0(c_, s, x, y, size, font, color, anchor)

    def para(c_, s, x, y_top, w, size=10, font="KR", color=INK, leading=None, align=0):
        _check(re.sub(r'<font name="SANS-SB">.</font>', "", s), font)
        return _para0(c_, s, x, y_top, w, size, font, color, leading, align)
    lib.text, lib.para = text, para
except Exception as e:                                         # fontTools 가 없으면 검사만 건너뜀
    print("글자 검사 건너뜀:", e)


def have(key):
    return lib.have_img(key)


NOIMG = []


def new_page(section=None):
    if PAGE[0] > 0:
        c.showPage()
    PAGE[0] += 1
    if section is not None:
        header(c, section)
        footer(c, PAGE[0])


def om(s):
    return s.replace("Ω", '<font name="SANS-SB">Ω</font>')


def P(text_, x, y_top, w, size=10, font="KR", color=INK, leading=None):
    return para(c, om(text_), x, y_top, w, size, font, color, leading)


def img_or_box(key, x, y, w, h, **kw):
    if have(key):
        return place(c, key, x, y, w, h, **kw)
    NOIMG.append(key)
    c.setStrokeColor(RULE); c.setDash(3, 3); c.rect(x, y, w, h); c.setDash()
    text(c, key, x + w / 2, y + h / 2, 9, "MONO", MUTED, "c")
    return None


def bullets(items, x, y, w, size=9.4, gap=2.6 * MM, color=INK):
    """검은 네모 글머리표 목록. y = 첫 줄 위. 돌려주는 값 = 다음 줄 위"""
    for t in items:
        c.setFillColor(INK); c.rect(x, y - 3.2 * MM, 1.6 * MM, 1.6 * MM, fill=1, stroke=0)
        h_ = P(t, x + 4 * MM, y - 1.4 * MM, w - 4 * MM, size, "KR", color)
        y -= h_ + gap
    return y


def checks(items, x, y, w, size=9.4, gap=2.8 * MM):
    """빈 네모 칸 목록"""
    for t in items:
        c.setStrokeColor(INK); c.setLineWidth(0.9); c.setFillColor(white)
        c.rect(x, y - 4.0 * MM, 3.4 * MM, 3.4 * MM, fill=1, stroke=1)
        h_ = P(t, x + 5.6 * MM, y - 0.9 * MM, w - 5.6 * MM, size)
        y -= max(h_, 5 * MM) + gap
    return y


def numbered(items, x, y, w, size=9.2, gap=2.6 * MM):
    """1, 2, 3 번호 목록 (검은 동그라미)"""
    for i, t in enumerate(items):
        badge(i + 1, x + 2.6 * MM, y - 2.9 * MM)
        h_ = P(t, x + 7.5 * MM, y - 0.6 * MM, w - 7.5 * MM, size)
        y -= max(h_, 6 * MM) + gap
    return y


def badge(n, x, y, fill=INK, r=2.6 * MM, size=8.5):
    c.setFillColor(fill); c.setStrokeColor(white); c.setLineWidth(0.8)
    c.circle(x, y, r, fill=1, stroke=1)
    text(c, str(n), x, y - size * 0.36, size, "SANS-B", white, "c")


def pin(n, p, dx=0.0, dy=0.0, fill=INK):
    """그림 위 번호표: 점 p 에서 (dx, dy) 떨어진 곳에 번호 동그라미, 사이에 가는 선"""
    px, py = p
    if dx or dy:
        c.setStrokeColor(INK); c.setLineWidth(0.9)
        c.line(px, py, px + dx, py + dy)
        c.setFillColor(white); c.circle(px, py, 2.2, fill=1, stroke=1)
    badge(n, px + dx, py + dy, fill)


def code_block(lines, x, y_top, w, size=7.4):
    """명령어 상자 (고정폭 글꼴). 돌려주는 값 = 쓴 높이"""
    pad = 2.2 * MM
    longest = max(len(s) for s in lines)
    size = min(size, (w - 2 * pad) / (longest * 0.6))
    lh = size * 1.55
    H = lh * len(lines) + 2 * pad - (lh - size) * 0.6
    c.setFillColor(SOFT); c.setStrokeColor(SOFT2); c.setLineWidth(0.6)
    c.roundRect(x, y_top - H, w, H, 2, fill=1, stroke=1)
    yy = y_top - pad - size * 0.82
    for s in lines:
        text(c, s, x + pad, yy, size, "MONO", INK)
        yy -= lh
    return H


def tag(x, y, s="제안", fill=PURPLE):
    return label_cell(c, x, y, s, 7.5, fill=fill)


# parts vocabulary --------------------------------------------------------------
def IMGP(key, n, name, w=22):
    return {"kind": "img", "key": key, "n": n, "name": name, "w": w}


def SCR(d, L, n):
    return {"kind": "screw", "d": d, "L": L, "n": n, "name": f"M{d:g} × {L:g}"}


def ICON(fn, n, name, w=18):
    return {"kind": "icon", "draw": fn, "n": n, "name": name, "w": w}


def ic_flock(c_, cx, cy, w, h):
    c_.setFillColor(HexColor("#18181A")); c_.setStrokeColor(INK); c_.setLineWidth(0.6)
    c_.rect(cx - 8 * MM, cy - 5.5 * MM, 16 * MM, 11 * MM, fill=1, stroke=1)
    text(c_, "A5", cx, cy - 1.2 * MM, 8, "SANS-B", white, "c")


def ic_zip(c_, cx, cy, w, h):
    c_.setFillColor(HexColor("#F2F2EE")); c_.setStrokeColor(INK); c_.setLineWidth(0.6)
    c_.roundRect(cx - 9 * MM, cy - 0.9 * MM, 16 * MM, 1.8 * MM, 0.8, fill=1, stroke=1)
    c_.rect(cx + 7 * MM, cy - 1.8 * MM, 3 * MM, 3.6 * MM, fill=1, stroke=1)


def ic_tape(c_, cx, cy, w, h):
    c_.setFillColor(HexColor("#F6F6F2")); c_.setStrokeColor(INK); c_.setLineWidth(0.6)
    c_.rect(cx - 7 * MM, cy - 3 * MM, 14 * MM, 6 * MM, fill=1, stroke=1)
    c_.setStrokeColor(MUTED); c_.setDash(1.5, 1.5); c_.line(cx - 7 * MM, cy, cx + 7 * MM, cy); c_.setDash()


def ic_res(c_, cx, cy, w, h, bands=("#8B4513", "#000000", "#E00000")):
    c_.setStrokeColor(INK2); c_.setLineWidth(0.8)
    c_.line(cx - 9 * MM, cy, cx + 9 * MM, cy)
    c_.setFillColor(HexColor("#D9C7A0")); c_.setStrokeColor(INK); c_.setLineWidth(0.6)
    c_.roundRect(cx - 4.5 * MM, cy - 1.6 * MM, 9 * MM, 3.2 * MM, 1.2, fill=1, stroke=1)
    for i, b in enumerate(bands):
        c_.setFillColor(HexColor(b)); c_.rect(cx - 2.8 * MM + i * 1.6 * MM, cy - 1.6 * MM, 0.8 * MM, 3.2 * MM, fill=1, stroke=0)


def ic_res330(c_, cx, cy, w, h):
    ic_res(c_, cx, cy, w, h, ("#E08000", "#E08000", "#8B4513"))


def ic_res1k(c_, cx, cy, w, h):
    ic_res(c_, cx, cy, w, h, ("#8B4513", "#000000", "#E00000"))


def ic_jumper(c_, cx, cy, w, h):
    cols = ["#E8A000", "#1E5BD6", "#2A9D5A", "#7A7A7A"]
    for i, col in enumerate(cols):
        y = cy - 4 * MM + i * 2.6 * MM
        c_.setStrokeColor(HexColor(col)); c_.setLineWidth(1.6)
        c_.line(cx - 6 * MM, y, cx + 6 * MM, y)
        c_.setFillColor(INK); c_.rect(cx - 8.5 * MM, y - 0.9 * MM, 2.5 * MM, 1.8 * MM, fill=1, stroke=0)
        c_.rect(cx + 6 * MM, y - 0.9 * MM, 2.5 * MM, 1.8 * MM, fill=1, stroke=0)


def ic_wire2(c_, cx, cy, w, h):
    """빨강, 검정 전선 두 가닥"""
    for dy, col in ((1.6 * MM, "#D81E1E"), (-1.6 * MM, "#1F1F1F")):
        c_.setStrokeColor(HexColor(col)); c_.setLineWidth(1.8); c_.setLineCap(1)
        p = c_.beginPath(); p.moveTo(cx - 8 * MM, cy + dy)
        p.curveTo(cx - 3 * MM, cy + dy + 3 * MM, cx + 3 * MM, cy + dy - 3 * MM, cx + 8 * MM, cy + dy)
        c_.drawPath(p, stroke=1, fill=0)
    c_.setLineCap(0)


def ic_shrink(c_, cx, cy, w, h):
    """열수축 튜브"""
    c_.setFillColor(HexColor("#2E2E30")); c_.setStrokeColor(INK); c_.setLineWidth(0.6)
    c_.roundRect(cx - 7 * MM, cy - 1.4 * MM, 14 * MM, 2.8 * MM, 1.2, fill=1, stroke=1)
    c_.setStrokeColor(HexColor("#8C8C8C")); c_.setLineWidth(0.9)
    c_.line(cx - 9.5 * MM, cy, cx - 7 * MM, cy); c_.line(cx + 7 * MM, cy, cx + 9.5 * MM, cy)


def ic_hex(d):
    def draw(c_, cx, cy, w, h):
        af = 2.0 if d >= 3 else 1.5
        hex_key(c_, cx - 7 * MM, cy + 3.5 * MM, af, long_mm=15, short_mm=7)
    return draw


# step block --------------------------------------------------------------------
def step(n, x, y_top, w, h, key, parts=None, caption="", notes=(), flip=False, img_scale=None, labels=None, inset=None,
         parts_title=None, cap_w=None, flip_label="뒤집기", valign="c"):
    """one LEGO-style step inside the box (x, y_top) - (x+w, y_top-h)"""
    nw = step_num(c, n, x, y_top)
    top_band = 13.5 * MM
    pb_h = 0
    if parts:
        pw, pb_h = parts_box(c, x + nw + 4 * MM, y_top + 1.5 * MM, parts, title=parts_title)
    if flip:
        fx = x + w - 20 * MM
        flip_icon(c, fx, y_top - 15 * MM, 0.95, label=flip_label)
    # caption under the parts row
    cy = y_top - max(top_band, pb_h) - 2.8 * MM
    ch = 0
    if caption:
        ch = P(caption, x, cy, cap_w or w, 10.2, "KR-M", INK, 15)
    ny = cy - ch - 2.4 * MM
    for nt in notes:
        kind, title, body, nwid = nt if len(nt) == 4 else (*nt, None)
        nwid = nwid or w
        hh = note_box(c, x, ny, nwid, title, om(body), kind)
        ny -= hh + 2.0 * MM
    img_top = ny
    img_bot = y_top - h
    r = img_or_box(key, x, img_bot, w, img_top - img_bot, max_scale=img_scale, valign=valign)
    if r and labels:
        for lid, (txt, dx, dy, side) in labels.items():
            if lid in r["labels"]:
                px, py = r["labels"][lid]
                callout(c, px, py, px + dx, py + dy, txt, side=side)
    return r


def divider_v(x, y0, y1):
    c.setStrokeColor(RULE); c.setLineWidth(0.6)
    c.line(x, y0, x, y1)


TOP = PH - M - 9 * MM          # content top
BOT = M + 6 * MM               # content bottom
CW = PW - 2 * M                # content width
HALF = (CW - 10 * MM) / 2

# ================================================================== 1 COVER
new_page(None)
c.setFillColor(INK)
text(c, "CompAnIon", M, PH - M - 22 * MM, 44, "SANS-B")
text(c, "조립 설명서", M, PH - M - 36 * MM, 24, "KR-B")
label_cell(c, M + tw("조립 설명서", 24, "KR-B") + 5 * MM, PH - M - 37.2 * MM, "맥미니판", 13, fill=INK, color=GREEN, pad=5.0)
text(c, "v1   3D 프린트 외장   본체(맥미니가 들어감) + 판사 박스 + 작은 공유기", M, PH - M - 45 * MM, 11, "KR-M", MUTED)
img_or_box("f01_hero", M - 4 * MM, M + 4 * MM, PW - 2 * M + 8 * MM, PH - 2 * M - 52 * MM)
# small facts block
fx = PW - M - 80 * MM
fy = PH - M - 10 * MM
facts = [("조립 단계", "본체 16 + 판사 박스 12"), ("나사", "29개 (모두 육각 구멍 볼트)"), ("도구", "육각 렌치 2 mm, 1.5 mm"), ("걸리는 시간", "3~4시간쯤 (출력 제외)")]
for i, (k, v) in enumerate(facts):
    yy = fy - i * 8.2 * MM
    label_cell(c, fx, yy - 5 * MM, k, 8, fill=INK, color=white)
    text(c, v, fx + 26 * MM, yy - 3.4 * MM, 10, "KR-M", INK)
text(c, "2026년 12월", M, M - 2.5 * MM, 7.5, "KR", MUTED)

# ================================================================== 2 BEFORE YOU START
new_page("시작하기 전에")
colw = (CW - 12 * MM) / 3
x1, x2, x3 = M, M + colw + 6 * MM, M + 2 * (colw + 6 * MM)
y = TOP
text(c, "그림 읽는 법", x1, y - 6 * MM, 15, "KR-B")
yy = y - 13 * MM
RS_ = 15 * MM
c.setFillColor(HexColor("#55555B")); c.setStrokeColor(INK); c.setLineWidth(1.8)
c.rect(x1, yy - 12 * MM, 16 * MM, 10 * MM, fill=1, stroke=1)
P("<b>진한 색 + 굵은 선</b>: 이번 단계에 새로 다는 부품", x1 + 20 * MM, yy - 2.5 * MM, colw - 20 * MM, 9.6)
yy -= RS_
c.setFillColor(HexColor("#E4E4E3")); c.setStrokeColor(HexColor("#9E9E9E")); c.setLineWidth(0.6)
c.rect(x1, yy - 12 * MM, 16 * MM, 10 * MM, fill=1, stroke=1)
P("<b>연한 회색</b>: 앞 단계에서 이미 단 부품", x1 + 20 * MM, yy - 2.5 * MM, colw - 20 * MM, 9.6)
yy -= RS_
arrow(c, x1, yy - 7 * MM, x1 + 16 * MM, yy - 7 * MM, w=5.5, head=13)
P("<b>화살표</b>: 이 방향으로 넣거나 끼웁니다", x1 + 20 * MM, yy - 2.5 * MM, colw - 20 * MM, 9.6)
yy -= RS_
flip_icon(c, x1, yy - 12 * MM, 0.62, label=None)
P("<b>뒤집기</b>: 조립품을 뒤집어 놓습니다", x1 + 20 * MM, yy - 2.5 * MM, colw - 20 * MM, 9.6)
yy -= RS_
c.setFillColor(SOFT); c.setStrokeColor(INK); c.setLineWidth(0.9)
c.roundRect(x1, yy - 12 * MM, 16 * MM, 10 * MM, 2, fill=1, stroke=1)
text(c, "4x", x1 + 8 * MM, yy - 8.6 * MM, 10, "SANS-B", INK, "c")
P("<b>부품 상자</b>: 이번 단계에 쓰는 부품과 개수", x1 + 20 * MM, yy - 2.5 * MM, colw - 20 * MM, 9.6)
yy -= RS_
screw_side(c, x1 + 0.5 * MM, yy - 7 * MM, 3, 8)
screw_head(c, x1 + 13.6 * MM, yy - 7 * MM, 3)
P("<b>1:1 나사</b>: 실제 크기. 종이에 대 보고 고르세요. 머리에 육각 구멍이 있습니다", x1 + 20 * MM, yy - 2.5 * MM, colw - 20 * MM, 9.6)
yy -= RS_
badge(1, x1 + 5 * MM, yy - 7 * MM); badge(2, x1 + 11.5 * MM, yy - 7 * MM)
P("<b>번호 동그라미</b>: 그림 속 번호와 옆 글의 번호가 같습니다", x1 + 20 * MM, yy - 2.5 * MM, colw - 20 * MM, 9.6)
yy -= RS_ + 1 * MM
note_box(c, x1, yy, colw, "그림과 실물이 다를 수 있는 곳",
         "맥미니 포트 자리는 실물을 재지 못하고 그렸습니다. 화면(AMOLED) 단자 자리는 만든 회사의 제품 사진에서 쟀고 실물로는 아직 확인하지 못했습니다. "
         "꽂는 순서는 같지만 자리가 조금 다를 수 있습니다. 다르면 실물을 따르고 안 맞는 곳은 알려 주세요.", "warn", 8.4)

# column 2: tools + safety
text(c, "준비물", x2, y - 6 * MM, 15, "KR-B")
tools = ["<b>육각 렌치 2 mm</b> (M3 나사 19개)와 <b>1.5 mm</b> (M2.5 나사 10개). 본체와 판사 박스 나사는 모두 육각입니다",
         "작은 드라이버 (릴레이 초록 단자의 나사), 가위, 순간접착제, 핀셋",
         "인두와 납 (DC 잭, LED 저항 연결), 열수축 튜브, 테스터",
         "암-암 점퍼선 14가닥 정도, 330Ω 저항 4개, 1kΩ 저항 2개",
         "빨강, 검정 전선 30 cm씩 (본체 LED 선)"]
yy = bullets(tools, x2, y - 13 * MM, colw)
hex_key(c, x2 + 6 * MM, yy - 3.5 * MM, 2.0, long_mm=24, short_mm=8)
text(c, "2 mm", x2 + 33 * MM, yy - 4.6 * MM, 8, "SANS-B")
hex_key(c, x2 + 50 * MM, yy - 3.5 * MM, 1.5, long_mm=20, short_mm=7)
text(c, "1.5 mm", x2 + 73 * MM, yy - 4.6 * MM, 8, "SANS-B")
yy -= 16 * MM
text(c, "안전", x2, yy - 5 * MM, 15, "KR-B")
yy -= 11 * MM
bullets(["<b>220V는 절대 연결하지 마세요.</b> 판사 박스 릴레이는 9V, 5V 같은 저전압 기기 전원만 끊습니다",
         "조립하는 동안 전원을 모두 뽑아 두세요. 맥미니 전원선은 <b>맨 마지막</b>에 꽂습니다",
         "나사는 PLA 구멍에 나사산을 내며 들어갑니다. <b>손으로 살짝만</b> 조이세요. 세게 조이면 구멍이 뭉개집니다",
         "아크릴 보호필름은 끼우기 직전에 벗기세요"], x2, yy, colw)

# column 3: checklist before assembly
text(c, "먼저 확인", x3, y - 6 * MM, 15, "KR-B")
yy = checks(["출력 부품을 모두 뽑았나요? (3쪽 목록) 본체 바닥은 이름 끝이 <b>_v2</b>, 상판은 <b>_v3</b>인 파일입니다",
             "레이저 커팅 아크릴 2장 (하프미러 161 × 120 × 3, 봉인 창 80 × 68 × 2)",
             "<b>포트 게이지</b>(macmini_rear_gauge)를 맥미니 뒤에 대 보았나요? 포트가 창 안에 다 보이고 플러그가 걸리지 않아야 합니다",
             "<b>시험 조각</b>(fit_test_coupon)으로 버튼, DC 잭, 빛 파이프, 나사 구멍이 맞는지 확인했나요?",
             "화면은 <b>5.5인치 AMOLED</b>만 됩니다 (맥미니판에는 LCD 상판이 없습니다)",
             "판사 박스 뒷면 판은 <b>DC 잭 판</b>(jacks) 기준입니다. 긴 구멍 판(slot)은 판사 박스 9단계 메모"],
            x3, y - 13 * MM, colw)
yy -= 2 * MM
note_box(c, x3, yy, colw, "100%로 인쇄하세요", "나사 그림을 실제 크기로 대 보려면 인쇄할 때 '실제 크기'(100%)를 고르세요. 아래 자가 50 mm인지 재 보면 됩니다.", "tip")
# 50 mm ruler at the bottom of column 3
ry = BOT + 6 * MM
c.setStrokeColor(INK); c.setLineWidth(0.8)
c.line(x3, ry, x3 + 50 * MM, ry)
for i in range(51):
    hgt = 3.2 * MM if i % 10 == 0 else (2.2 * MM if i % 5 == 0 else 1.2 * MM)
    c.line(x3 + i * MM, ry, x3 + i * MM, ry + hgt)
for i in range(0, 51, 10):
    text(c, str(i), x3 + i * MM, ry - 3.4 * MM, 6.5, "MONO", INK, "c")
text(c, "mm", x3 + 53 * MM, ry - 0.6 * MM, 7, "MONO", MUTED)

# ================================================================== 3 PARTS: printed + laser
new_page("부품 1  출력 부품과 아크릴")


def _split_name(fname, font, size, maxw):
    """긴 파일 이름을 밑줄 자리에서 두 줄로 나눔"""
    if tw(fname, size, font) <= maxw:
        return [fname]
    cut = [i for i, ch in enumerate(fname) if ch == "_"]
    best = None
    for i in cut:
        if tw(fname[:i + 1], size, font) <= maxw:
            best = i
    if best is None:
        return [fname]
    return [fname[:best + 1], fname[best + 1:]]


def grid(items, x, y_top, cols, cw, chh, title=None):
    if title:
        text(c, title, x, y_top - 5 * MM, 12, "KR-B")
        y_top -= 9 * MM
    for i, (key, n, nm, fname) in enumerate(items):
        r_, k_ = divmod(i, cols)
        cx = x + k_ * cw
        cy = y_top - r_ * chh
        c.setFillColor(SOFT); c.setStrokeColor(SOFT2); c.setLineWidth(0.6)
        c.roundRect(cx, cy - chh + 2 * MM, cw - 3 * MM, chh - 2 * MM, 2, fill=1, stroke=1)
        ffont = "KR" if has_hangul(fname) else "MONO"
        flines = _split_name(fname, ffont, 6.3, cw - 9 * MM) if fname else []
        extra = (len(flines) - 1) * 2.9 * MM if flines else 0
        if have(key):
            thumb(c, key, cx + (cw - 3 * MM) / 2, cy - (chh - 12 * MM - extra) / 2 - 1.5 * MM, cw - 9 * MM, chh - 17 * MM - extra)
        else:
            NOIMG.append(key)
        text(c, f"{n}x", cx + 3 * MM, cy - 6 * MM, 11, "SANS-B")
        text(c, nm, cx + 3 * MM, cy - chh + 9.2 * MM + extra, 8.6, "KR-SB")
        for li, fl in enumerate(flines):
            text(c, fl, cx + 3 * MM, cy - chh + 5.0 * MM + extra - li * 2.9 * MM, 6.3, ffont, MUTED)
    rows = (len(items) + cols - 1) // cols
    return y_top - rows * chh


core_parts = [("t_base", 1, "본체 바닥 (2판)", "core_base_macmini_v2.stl"),
              ("t_panel_amoled", 1, "상판 (3판, AMOLED용)", "core_top_panel_AMOLED55_macmini_v3.stl"),
              ("t_hood", 1, "홀로그램 후드", "hood_shell.stl"), ("t_back", 1, "후드 뒤판", "hood_back_plate.stl"),
              ("t_clip", 2, "AMOLED 클립", "amoled_clip_x2.stl"), ("t_lp", 5, "빛 파이프 (본체 3, 판사 2)", "light_pipes_x5.stl")]
judge_parts = [("t_jshell", 1, "판사 박스 몸통", "judge_shell.stl"), ("t_jlid", 1, "판사 박스 뚜껑", "judge_lid.stl"),
               ("t_deck", 1, "받침판", "judge_deck.stl"), ("t_io", 1, "뒷면 판 (DC 잭)", "judge_io_plate_jacks.stl")]
laser = [("t_glass", 1, "하프미러 3 mm", "half_mirror_161x120_3mm.dxf"), ("t_window", 1, "봉인 창 2 mm", "judge_window_80x68_2mm.dxf")]
cw = CW / 6
RH_ = 41 * MM
yb = grid(core_parts, M, TOP, 6, cw, RH_, "본체")
y_j = yb - 2 * MM
yb = grid(judge_parts + laser, M, y_j, 6, cw, RH_, "판사 박스")
text(c, "레이저 커팅 (아크릴)", M + 4 * cw, y_j - 5 * MM, 12, "KR-B")
y_g = yb - 2 * MM
yb2 = grid([("t_gauge", 1, "포트 게이지", "macmini_rear_gauge.stl")], M, y_g, 6, cw, RH_, "먼저 뽑아서 확인하는 것")
gx_ = M + cw + 3 * MM
gw_ = CW - cw - 3 * MM
hh_ = P("<b>포트 게이지</b> (51분): 본체 바닥의 뒷벽 창과 폭이 같은 판입니다. 본체 바닥(12시간 반)을 뽑기 전에 맥미니 뒤에 대 보세요. "
        "창 안에 포트가 다 보이고 플러그가 걸리지 않으면 됩니다. 양옆 눈금은 맥미니 높이 50 mm 자리입니다.",
        gx_, y_g - 10 * MM, gw_, 9.2)
hh2 = P("<b>시험 조각</b> (fit_test_coupon.stl): 나사 구멍, 버튼 구멍, DC 잭 구멍, 빛 파이프 창을 하나씩 모은 작은 판입니다. 프린터마다 구멍 크기가 조금씩 달라서 먼저 맞춰 봅니다.",
        gx_, y_g - 12.5 * MM - hh_, gw_, 9.2)
P("<b>이름을 꼭 확인하세요.</b> 본체 바닥은 <b>core_base_macmini_v2</b>, 상판은 <b>core_top_panel_AMOLED55_macmini_v3</b> 입니다. "
  "_old_ 로 시작하는 폴더의 파일은 예전 판이라 뽑으면 안 됩니다. 빛 파이프는 투명이나 반투명 필라멘트로 뽑습니다. "
  "뒷면 판을 긴 구멍(slot)으로 하면 judge_io_plate_slot.stl.",
  gx_, y_g - 15 * MM - hh_ - hh2, gw_, 9.2, "KR", MUTED)

# ================================================================== 4 PARTS: electronics
new_page("부품 2  전자 부품과 케이블")
elec = [("t_mini", 1, "Mac mini (M4)", "팀이 가진 것, 127 × 127 × 50 mm"), ("t_amoled", 1, "5.5인치 HDMI AMOLED", "Waveshare, 1080 × 1920"),
        ("t_router", 1, "작은 공유기 (OpenWrt)", "GL.iNet GL-MT300N-V2"), ("t_relay", 1, "4채널 릴레이 모듈", "5V"),
        ("t_esp", 1, "ESP32-S3 보드", "YD-ESP32-S3"), ("t_atecc", 1, "ATECC608 보드", "서명 기능용"),
        ("t_button", 1, "60 mm 버튼", "M24 나사 + 너트"), ("t_jacks", 6, "DC 패널 잭", "DC-022B, 5.5 × 2.1"),
        ("t_led_g", 1, "5 mm LED 초록", "EXECUTIVE"), ("t_led_p", 1, "5 mm LED 보라", "AUDIT"),
        ("t_led_w", 2, "5 mm LED 흰색", "JUDICIARY, CAMERA POWER"), ("t_led_r", 1, "5 mm LED 빨강", "BLOCKED")]
yb = grid(elec, M, TOP, 6, cw, 36 * MM)
text(c, "케이블", M, yb - 5 * MM, 12, "KR-B")
cabx = M + 30 * MM
cabw = CW - 30 * MM
if have("t_fpc"):
    thumb(c, "t_fpc", M + 13 * MM, yb - 21 * MM, 24 * MM, 20 * MM)
if have("t_usb"):
    thumb(c, "t_usb", M + 13 * MM, yb - 43 * MM, 24 * MM, 20 * MM)
cab = ["<b>FPC HDMI 케이블 세트</b>: 일자 HDMI 어댑터(A1, 화면 쪽) + 리본 20 cm + ㄱ자 HDMI 어댑터(A2나 A3 가운데 맞는 것, 맥미니 쪽). 화면 뒤 공간이 좁아 일반 HDMI 케이블은 못 씁니다",
       "<b>USB-C ↔ 마이크로 5핀 케이블</b> 50 cm쯤: 맥미니 → 화면의 <b>Power</b> 단자 (HDMI 바로 옆, 화면 전원). 화면과 같이 오는 A-마이크로 5핀 케이블은 맥미니에 USB-A가 없어 못 씁니다",
       "<b>USB-C ↔ USB-C 데이터 케이블</b> 50 cm쯤: 맥미니 → 판사 박스 (ESP32-S3). 충전 전용 케이블은 안 됩니다",
       "<b>LED용 5V 선</b>: USB-C → USB-A 변환 젠더 + 안 쓰는 USB-A 케이블 (잘라서 빨강, 검정 선만 씁니다. 6단계)",
       "<b>랜선 2개</b>: 맥미니 ↔ 공유기 LAN, 공유기 WAN ↔ 집 공유기. 공유기 전원은 마이크로 USB 5V (휴대폰 충전기)",
       "맥미니 전원선, 카메라용 9V 어댑터 (2A 이상, 카메라 2대), 가짜 IoT 기기용 5V 어댑터, DC 5.5 × 2.1 플러그 케이블 (판사 박스 출력 → 각 기기)"]
yy = bullets(cab, cabx, yb - 10 * MM, cabw, 9.0, 1.9 * MM)

# ---- small "how to recognise" strip on page 4
yk = min(yy, yb - 56 * MM) - 1 * MM
text(c, "알아 두면 쉬운 것", M, yk - 5 * MM, 12, "KR-B")
kw = (CW - 8 * MM) / 3
ky = yk - 9 * MM
kh = 31 * MM
for j in range(3):
    c.setFillColor(SOFT); c.setStrokeColor(SOFT2); c.setLineWidth(0.6)
    c.roundRect(M + j * (kw + 4 * MM), ky - kh, kw, kh, 2, fill=1, stroke=1)
# 1 LED legs
x_ = M + 6 * MM; yc = ky - 14.5 * MM
c.setFillColor(HexColor("#2CFF05")); c.setStrokeColor(INK); c.setLineWidth(0.8)
c.roundRect(x_, yc - 4 * MM, 9 * MM, 8 * MM, 3.5 * MM, fill=1, stroke=1)
c.rect(x_ + 8 * MM, yc - 5 * MM, 1.8 * MM, 10 * MM, fill=1, stroke=1)
c.setStrokeColor(HexColor("#8C8C8C")); c.setLineWidth(1.4)
c.line(x_ + 9.8 * MM, yc + 2 * MM, x_ + 34 * MM, yc + 2 * MM)
c.line(x_ + 9.8 * MM, yc - 2 * MM, x_ + 27 * MM, yc - 2 * MM)
text(c, "+  긴 다리", x_ + 35.5 * MM, yc + 1.0 * MM, 8.5, "KR-B")
text(c, "−  짧은 다리", x_ + 28.5 * MM, yc - 3.0 * MM, 8.5, "KR-B")
text(c, "LED", M + 4 * MM, ky - 6 * MM, 9.5, "SANS-B")
P("긴 다리가 +입니다. 테두리가 평평하게 깎인 쪽이 −. 거꾸로 꽂으면 켜지지 않을 뿐 고장 나지는 않습니다.",
  M + 4 * MM, ky - 21.5 * MM, kw - 8 * MM, 8.2, "KR", INK2)
# 2 resistor bands
x2_ = M + kw + 4 * MM
text(c, "저항 색띠", x2_ + 4 * MM, ky - 6 * MM, 9.5, "KR-B")
for jj, (lab, bands) in enumerate((("330Ω", ("#E08000", "#E08000", "#8B4513", "#C8A040")), ("1kΩ", ("#8B4513", "#000000", "#E00000", "#C8A040")))):
    yy_ = ky - 11.5 * MM - jj * 6.5 * MM
    c.setStrokeColor(INK2); c.setLineWidth(0.8); c.line(x2_ + 4 * MM, yy_, x2_ + 30 * MM, yy_)
    c.setFillColor(HexColor("#D9C7A0")); c.setStrokeColor(INK); c.setLineWidth(0.6)
    c.roundRect(x2_ + 9 * MM, yy_ - 2 * MM, 16 * MM, 4 * MM, 1.5, fill=1, stroke=1)
    for bi, bcol in enumerate(bands):
        bx = x2_ + 11 * MM + bi * 2.8 * MM + (2.4 * MM if bi == 3 else 0)
        c.setFillColor(HexColor(bcol)); c.rect(bx, yy_ - 2 * MM, 1.3 * MM, 4 * MM, fill=1, stroke=0)
    text(c, lab, x2_ + 33 * MM, yy_ - 1.3 * MM, 9, "SANS-B")
text(c, "주황 주황 갈색", x2_ + 45 * MM, ky - 12.8 * MM, 7.8, "KR", INK2)
text(c, "갈색 검정 빨강", x2_ + 45 * MM, ky - 19.3 * MM, 7.8, "KR", INK2)
P("네 번째 띠(금색)는 오차 표시라 무시해도 됩니다. 저항은 방향이 없습니다.",
  x2_ + 4 * MM, ky - 21.5 * MM, kw - 8 * MM, 8.2, "KR", INK2)
# 3 DC jack
x3_ = M + 2 * (kw + 4 * MM)
text(c, "DC 잭 (5.5 × 2.1)", x3_ + 4 * MM, ky - 6 * MM, 9.5, "KR-B")
cxj, cyj = x3_ + 12 * MM, ky - 14 * MM
c.setFillColor(HexColor("#2E2E30")); c.setStrokeColor(INK); c.setLineWidth(0.8)
c.circle(cxj, cyj, 5 * MM, fill=1, stroke=1)
c.setFillColor(white); c.circle(cxj, cyj, 2.6 * MM, fill=1, stroke=0)
c.setFillColor(METAL); c.circle(cxj, cyj, 1.05 * MM, fill=1, stroke=1)
c.setStrokeColor(INK); c.setLineWidth(0.6)
c.line(cxj + 1.0 * MM, cyj + 0.6 * MM, cxj + 9 * MM, cyj + 4 * MM)
text(c, "가운데 핀 = +", cxj + 10 * MM, cyj + 3.2 * MM, 8.2, "KR-B")
c.line(cxj + 4.6 * MM, cyj - 2 * MM, cxj + 9 * MM, cyj - 4 * MM)
text(c, "바깥 통 = −", cxj + 10 * MM, cyj - 4.8 * MM, 8.2, "KR-B")
P("카메라와 어댑터는 보통 가운데가 +입니다. 납땜 전에 테스터로 어느 다리가 핀이고 어느 다리가 통인지 확인하세요.",
  x3_ + 4 * MM, ky - 21.5 * MM, kw - 8 * MM, 8.2, "KR", INK2)

# ================================================================== 5 PARTS: hardware 1:1
new_page("부품 3  나사와 작은 부품 (실제 크기)")
text(c, "나사 (1:1)", M, TOP - 5 * MM, 12, "KR-B")
P("종이 위 그림에 나사를 대 보고 길이를 맞춰 고르세요. 길이는 머리 아래부터 잽니다. 모두 <b>둥근 머리에 육각 구멍</b>이 있는 볼트입니다. "
  "M3는 2 mm, M2.5는 1.5 mm 육각 렌치로 조입니다.", M + 26 * MM, TOP - 1.2 * MM, CW - 26 * MM, 9.4, "KR", MUTED)
screws = [(3, 12, 2, "뚜껑 → 본체 바닥, 위에서 (본체 13단계)"), (3, 10, 6, "본체 뒤 2 (본체 14단계), 판사 뚜껑 4"),
          (3, 8, 11, "후드 4, 후드 뒤판 4, 받침판 3"), (2.5, 10, 4, "봉인 창 아크릴 (판사 박스 11단계)"),
          (2.5, 8, 2, "AMOLED 클립 (본체 5단계)"), (2.5, 6, 4, "릴레이 (판사 박스 2단계)")]
assert sum(n for _, _, n, _ in screws) == 29
colx = [M, M + CW / 2]
for i, (d, L, n, use) in enumerate(screws):
    cx_ = colx[i // 3]
    cy_ = TOP - 17 * MM - (i % 3) * 25 * MM
    c.setFillColor(SOFT); c.setStrokeColor(SOFT2)
    c.roundRect(cx_, cy_ - 19 * MM, CW / 2 - 6 * MM, 21 * MM, 2, fill=1, stroke=1)
    screw_head(c, cx_ + 6.5 * MM, cy_ - 8.5 * MM, d)
    screw_side(c, cx_ + 12.5 * MM, cy_ - 8.5 * MM, d, L, scale=MM)
    text(c, "1:1", cx_ + 6.5 * MM, cy_ - 17.2 * MM, 6.0, "MONO", MUTED, "c")
    text(c, f"M{d:g} × {L:g}", cx_ + 32 * MM, cy_ - 6.5 * MM, 13, "SANS-B")
    text(c, f"{n}개", cx_ + 32 * MM, cy_ - 13 * MM, 10, "KR-B", INK)
    text(c, use, cx_ + 46 * MM, cy_ - 13 * MM, 8.6, "KR", MUTED)
    text(c, f"렌치 {2 if d >= 3 else 1.5:g} mm", cx_ + 60 * MM, cy_ - 6.0 * MM, 8.6, "KR-SB", INK2)
    # enlarged drawing for reading the length
    screw_side(c, cx_ + 96 * MM, cy_ - 8.5 * MM, d, L, scale=MM * 2.0)
    text(c, "2배", cx_ + 96 * MM, cy_ - 17.5 * MM, 6.5, "KR", MUTED)
yy = TOP - 17 * MM - 3 * 25 * MM - 3 * MM
text(c, "그 밖의 작은 부품", M, yy - 5 * MM, 12, "KR-B")
small = [("고무발 12 mm", "8개", "본체 4, 판사 박스 4. 바닥 홈 0.6 mm"), ("얇은 양면테이프", "조금", "AMOLED 양 끝 (0.2 mm 이하)"),
         ("양면 폼테이프", "조금", "ATECC608 보드"), ("스펀지 0.5 mm 안팎", "2조각", "AMOLED 클립 아래"),
         ("검정 융지 (플로킹 시트)", "A5 1장", "후드 안쪽"), ("케이블 타이", "4개", "ATECC608, 선 정리")]
for i, (nm, n, use) in enumerate(small):
    cx_ = M + (i % 3) * (CW / 3)
    cy_ = yy - 12 * MM - (i // 3) * 16 * MM
    if i == 0:
        c.setFillColor(HexColor("#A9A9A4")); c.setStrokeColor(INK); c.setLineWidth(0.6)
        c.circle(cx_ + 10 * MM, cy_ - 4 * MM, 6 * MM, fill=1, stroke=1)
        text(c, "1:1", cx_ + 10 * MM, cy_ - 5 * MM, 6.5, "MONO", INK, "c")
    else:
        fn = {1: ic_tape, 2: ic_tape, 3: ic_tape, 4: ic_flock, 5: ic_zip}[i]
        fn(c, cx_ + 10 * MM, cy_ - 4 * MM, 0, 0)
    text(c, nm, cx_ + 23 * MM, cy_ - 2.5 * MM, 9.6, "KR-SB")
    text(c, f"{n}   {use}", cx_ + 23 * MM, cy_ - 7.6 * MM, 8.4, "KR", MUTED)

# print memo at the bottom of page 5
note_box(c, M, BOT + 34 * MM, CW, "출력 메모 (3D 프린트 안내서 README 기준)",
         "PLA, 레이어 0.2 mm, 벽 3줄, 채움 15%. 서포트 없이 뽑히게 설계했습니다. 한 세트에 약 38시간, 필라멘트 약 623 g (보통 속도 기준, 뱀부 P1S는 절반쯤). "
         "본체 바닥(12시간 반)을 뽑기 전에 <b>포트 게이지</b>와 <b>시험 조각</b>을 먼저 맞춰 보세요. "
         "맥미니를 오래 세게 돌릴 거면 본체 바닥만 PETG를 권합니다. PLA는 55~60 °C부터 물러집니다.", "tip", 8.8)

# ================================================================== CORE STEPS
SEC_C = "본체 (맥미니 + 홀로그램 후드)"
SEC_J = "판사 박스"
L1x, L2x = M, M + HALF + 10 * MM
H_ = TOP - BOT


def two(sec):
    new_page(sec)
    divider_v(M + HALF + 5 * MM, BOT, TOP - 2 * MM)


def subbuild_frame(title):
    c.setFillColor(SOFT); c.setStrokeColor(INK); c.setLineWidth(0.9)
    c.roundRect(M - 2 * MM, BOT - 2 * MM, CW + 4 * MM, TOP - BOT + 2 * MM, 3, fill=1, stroke=1)
    label_cell(c, M + 1 * MM, TOP - 6.2 * MM, title, 9)


# ---- 1, 2
two(SEC_C)
step(1, L1x, TOP, HALF, H_, "c01_feet", [IMGP("t_base", 1, "본체 바닥", 24), IMGP("t_foot", 4, "고무발 12 mm", 16)],
     "본체 바닥을 뒤집어 놓고, 고무발 4개를 모서리의 둥근 홈에 붙이세요.", flip=True)
step(2, L2x, TOP, HALF, H_, "c02_lightpipes", [IMGP("t_lp", 3, "빛 파이프", 14)],
     "본체 바닥을 바로 놓고, 빛 파이프 3개를 앞면의 네모 창에 <b>바깥에서</b> 끝까지 끼우세요. 헐거우면 순간접착제를 한 방울 떨어뜨립니다.",
     [("tip", None, "12단계에서 뚜껑의 LED 받침이 이 빛 파이프 바로 위로 내려옵니다. 안쪽으로 비뚤게 튀어나오지 않게 끼우세요.")])

# ---- 3 Mac mini
new_page(SEC_C)
W3 = CW * 0.60
step(3, M, TOP, W3, H_, "c03_mini", [IMGP("t_mini", 1, "Mac mini", 26)],
     "맥미니를 <b>포트가 뒷벽 창을 보게</b> 들고, 수평으로 똑바로 내려놓으세요. 앞쪽 멈춤 턱 2개와 양옆 가이드 4개 사이에 앉습니다.",
     [("tip", None, "양옆 틈이 0.6 mm라 빡빡할 수 있습니다. 기울이지 말고 네 귀를 맞춰 내리세요.")],
     labels={"ports": ("포트 쪽이 뒤", 30 * MM, 20 * MM, "r"),
             "power": ("전원 버튼 (바닥, 이 모서리)", 8 * MM, -15 * MM, "r"),
             "window": ("뒷벽 창", 26 * MM, -12 * MM, "r")})
ex = M + W3 + 8 * MM
ew = CW - W3 - 8 * MM
divider_v(ex - 4 * MM, BOT, TOP - 2 * MM)
text(c, "맥미니를 넣기 전에", ex, TOP - 6 * MM, 12, "KR-B")
yy = TOP - 12 * MM
yy = numbered(["<b>설정을 먼저 끝내 두세요.</b> 넣은 뒤에는 화면이 5.5인치 하나뿐입니다. 순서는 '설정 1' 쪽에 있습니다.",
               "<b>전기가 들어오면 저절로 켜지게</b> 해 두세요. 전원 버튼이 맥미니 바닥(앞에서 볼 때 왼쪽 뒤 모서리)에 있어서, 넣은 뒤에는 뒤쪽 창 아래로 손가락을 넣어야 눌립니다."],
              ex, yy, ew)
yy -= code_block(["sudo pmset -a autorestart 1"], ex + 7.5 * MM, yy + 1 * MM, ew - 7.5 * MM) + 2.5 * MM
for i_, t_ in enumerate(["<b>앞면 포트는 못 씁니다.</b> 앞면 USB-C 2개와 이어폰 단자는 본체 앞벽에 가려집니다. 선은 모두 뒤로 꽂습니다.",
                         "<b>바람 길을 막지 마세요.</b> 맥미니는 바닥 쪽으로 공기를 빨아들이고 내보냅니다. 본체 앞과 옆의 긴 구멍(그릴)과 뒤쪽 창이 그 길입니다."]):
    badge(i_ + 3, ex + 2.6 * MM, yy - 2.9 * MM)
    hh_ = P(t_, ex + 7.5 * MM, yy - 0.6 * MM, ew - 7.5 * MM, 9.2)
    yy -= max(hh_, 6 * MM) + 2.6 * MM
yy -= 2 * MM
note_box(c, ex, yy, ew, "맥미니를 다시 꺼낼 때",
         "나사 4개(위 2, 뒤 2)만 풀면 뚜껑이 통째로 들립니다. 케이블을 뽑을 때는 맥미니를 한 손으로 잡으세요. 그냥 당기면 맥미니가 뒤로 끌려옵니다.", "tip", 8.6)

# ---- sub-build: display on the top panel (4, 5)
new_page(SEC_C)
subbuild_frame("상판 조립 (화면 달기)")
lib.TINT = SOFT
wA = (CW - 66 * MM) / 2
step(4, M + 1 * MM, TOP - 9 * MM, wA, H_ - 10 * MM, "c04_amoled",
     [IMGP("t_panel_amoled", 1, "상판", 22), IMGP("t_amoled", 1, "AMOLED", 22), IMGP("t_tape_am", 2, "얇은 양면테이프", 16)],
     "상판을 뒤집고, 창 양 끝 바깥에 얇은 양면테이프를 붙인 뒤 AMOLED를 <b>화면이 아래(창 쪽)</b>로 가게 네 모서리 가이드 안에 넣으세요. "
     "<b>단자는 나사 블록 2개가 있는 변(뒤쪽)</b>을 봅니다.",
     [("warn", None, "두꺼운 폼테이프(VHB)는 쓰지 마세요. 5단계 클립이 안 닫힙니다. 0.2 mm 이하 테이프를 쓰거나 생략해도 됩니다.")], flip=True,
     labels={"ports": ("단자는 뒤쪽을 봄", -26 * MM, -20 * MM, "l"),
             "block": ("나사 블록 = 뒤", -2 * MM, -20 * MM, "l"),
             "ledbar": ("LED 받침 = 앞", -22 * MM, 7 * MM, "l")})
step(5, M + wA + 7 * MM, TOP - 9 * MM, wA, H_ - 10 * MM, "c05_clips",
     [IMGP("t_sponge", 2, "스펀지", 14), IMGP("t_clip", 2, "클립", 14), SCR(2.5, 8, 2)],
     "양쪽 끝에 스펀지, 클립, M2.5 × 8 나사 순서로 고정하세요. 클립 구멍은 기둥 위, 긴 쪽은 화면 위에 옵니다. (1.5 mm 렌치)",
     [("warn", None, "클립을 세게 조이면 화면 유리가 깨질 수 있습니다. 화면이 흔들리지 않을 만큼만. 틈을 재서 스펀지 두께를 맞추세요.")])
lib.TINT = None
# 화면 단자 확인 상자 (원래 설명서의 'LCD를 쓸 때' 자리)
lx_ = M + 2 * wA + 13 * MM
lw_ = CW - 2 * wA - 14 * MM
c.setFillColor(white); c.setStrokeColor(INK); c.setDash(3, 2); c.setLineWidth(0.8)
c.roundRect(lx_, BOT + 2 * MM, lw_, TOP - BOT - 14 * MM, 2, fill=1, stroke=1); c.setDash()
text(c, "화면이 오면 먼저 보세요", lx_ + 3 * MM, TOP - 19 * MM, 11, "KR-B")
yy = TOP - 23 * MM
yy -= P("단자 자리는 제조사 Waveshare의 제품 사진에서 재어 그렸습니다. 긴 변 한쪽에 <b>Power</b>(마이크로 5핀), <b>HDMI</b>, 오디오 잭이 모여 있고 "
        "<b>Touch</b>(마이크로 5핀)는 반대쪽 모서리 근처에서 짧은 변을 봅니다. 화면 USB는 <b>Power</b>에 꽂고 Touch는 비워 둡니다.",
        lx_ + 3 * MM, yy, lw_ - 6 * MM, 8.8) + 3 * MM
yy = checks(["단자가 그림처럼 놓여 있는지 (Power가 HDMI 바로 옆)",
             "HDMI 옆 단자에 <b>Power</b>라고 쓰여 있는지 (기판 글씨)",
             "조립 전에 시험: HDMI 케이블로 맥미니에 잇고 USB는 <b>Power</b>에만 꽂았을 때 화면이 나오는지"],
            lx_ + 3 * MM, yy, lw_ - 6 * MM, 8.8, 2.2 * MM)
yy -= 1 * MM
yy -= P("플러그는 완성 뒤 뒷벽 창 위쪽 틈(높이 15.6 mm, 폭 116 mm)으로 드나듭니다. 단자 자리가 그림과 크게 다르면 조립하기 전에 알려 주세요. 상판만 고쳐 다시 뽑으면 됩니다 (2시간 반).",
        lx_ + 3 * MM, yy, lw_ - 6 * MM, 8.8) + 3 * MM
P("화면 설명서: Touch 단자를 컴퓨터 USB에 꽂으면 전원과 터치가 함께 들어가고 전기가 모자라면 Power 단자에 5V 2A 어댑터를 꽂습니다. CompAnIon은 터치를 쓰지 않아서 처음부터 Power 단자로 전원을 넣습니다.",
  lx_ + 3 * MM, yy, lw_ - 6 * MM, 8.2, "KR", MUTED)

# ---- 6 LEDs + harness
two(SEC_C)
step(6, L1x, TOP, HALF, H_, "c06_leds", [IMGP("t_led_g", 1, "초록", 13), IMGP("t_led_p", 1, "보라", 13), IMGP("t_led_w", 1, "흰색", 13)],
     "<b>먼저 오른쪽 그림대로 LED 선을 만든 뒤</b>, 뒤집어 둔 상판의 <b>LED 받침</b>에 LED 3개를 화면 쪽에서 끝까지 꽂으세요. LED 턱이 받침에 닿으면 됩니다.",
     [("warn", "색 순서", "완성품을 앞에서 볼 때 왼쪽부터 <b>초록 EXECUTIVE, 보라 AUDIT, 흰색 JUDICIARY</b>. "
       "구멍 3개 가운데 <b>상판 한가운데에 가까운 구멍이 초록</b>, 모서리 쪽이 흰색입니다.")],
     labels={"led_exec": ("초록", 9 * MM, 5 * MM, "r"), "led_audit": ("보라", 9 * MM, 5 * MM, "r"), "led_judi": ("흰색", 9 * MM, 5 * MM, "r")})
# right half: LED harness (2D)
hx0 = L2x
text(c, "LED 선 만들기", hx0, TOP - 6 * MM, 12, "KR-B")
tag(hx0 + tw("LED 선 만들기", 12, "KR-B") + 3 * MM, TOP - 7.4 * MM)
parts_box(c, hx0 + 62 * MM, TOP + 1.5 * MM, [ICON(ic_res330, 3, "330Ω", 18), ICON(ic_wire2, 1, "빨강, 검정 선", 20), ICON(ic_shrink, 6, "열수축 튜브", 20)])
dy0 = TOP - 36 * MM                     # LED 머리 꼭대기
RED_, BLK_ = HexColor("#D81E1E"), HexColor("#1F1F1F")
y_red = dy0 - 36 * MM
y_blk = dy0 - 43 * MM
lcols = [("#2CFF05", "초록"), ("#BF00FF", "보라"), ("#FFFFFF", "흰색")]
lx = [hx0 + (14 + i * 24) * MM for i in range(3)]
x_end = hx0 + 86 * MM
# buses first (so the legs sit on top)
c.setLineCap(1)
c.setStrokeColor(RED_); c.setLineWidth(2.0)
c.line(lx[0] - 1.4 * MM, y_red, x_end, y_red)
c.setStrokeColor(BLK_); c.setLineWidth(2.0)
c.line(lx[0] + 1.4 * MM, y_blk, x_end, y_blk)
for (col, nm), x_ in zip(lcols, lx):
    xp, xm = x_ - 1.4 * MM, x_ + 1.4 * MM
    # legs
    c.setStrokeColor(HexColor("#8C8C8C")); c.setLineWidth(1.3)
    c.line(xp, dy0 - 10 * MM, xp, dy0 - 17 * MM)
    c.line(xp, dy0 - 27 * MM, xp, y_red)
    p = c.beginPath(); p.moveTo(xm, dy0 - 10 * MM); p.lineTo(xm, y_red + 1.2 * MM)
    p.arcTo(xm - 1.2 * MM, y_red - 1.2 * MM, xm + 1.2 * MM, y_red + 1.2 * MM, 90, -180)
    p.lineTo(xm, y_blk)
    c.drawPath(p, stroke=1, fill=0)
    # resistor on the long leg
    c.setFillColor(HexColor("#D9C7A0")); c.setStrokeColor(INK); c.setLineWidth(0.6)
    c.roundRect(xp - 1.5 * MM, dy0 - 27 * MM, 3 * MM, 10 * MM, 1.2, fill=1, stroke=1)
    for bi, bcol in enumerate(("#E08000", "#E08000", "#8B4513")):
        c.setFillColor(HexColor(bcol)); c.rect(xp - 1.5 * MM, dy0 - 19.6 * MM - bi * 1.9 * MM, 3 * MM, 0.9 * MM, fill=1, stroke=0)
    # LED head
    c.setFillColor(HexColor(col)); c.setStrokeColor(INK); c.setLineWidth(0.8)
    c.roundRect(x_ - 2.6 * MM, dy0 - 9 * MM, 5.2 * MM, 9 * MM, 2.6 * MM, fill=1, stroke=1)
    c.rect(x_ - 3.1 * MM, dy0 - 10 * MM, 6.2 * MM, 1.4 * MM, fill=1, stroke=1)
    text(c, nm, x_, dy0 + 2.2 * MM, 8.4, "KR-SB", INK, "c")
    # junction dots
    c.setFillColor(RED_); c.circle(xp, y_red, 0.9 * MM, fill=1, stroke=0)
    c.setFillColor(BLK_); c.circle(xm, y_blk, 0.9 * MM, fill=1, stroke=0)
c.setLineCap(0)
text(c, "긴 다리 +", lx[0] - 4 * MM, dy0 - 14.5 * MM, 7.4, "KR-SB", INK, "r")
text(c, "330Ω", lx[0] - 4 * MM, dy0 - 23 * MM, 8, "KR-SB", INK, "r")
text(c, "짧은 다리 −", lx[2] + 4.5 * MM, dy0 - 14.5 * MM, 7.4, "KR-SB", INK)
text(c, "빨강 선  5V", x_end + 2 * MM, y_red - 1.1 * MM, 8.2, "KR-B", RED_)
text(c, "검정 선  GND", x_end + 2 * MM, y_blk - 1.1 * MM, 8.2, "KR-B", BLK_)
text(c, "뒤로 25 cm쯤 남김 (16단계에서 연결)", x_end, y_blk - 6 * MM, 7.4, "KR", MUTED, "r")
# 20 mm spacing mark between the first two LEDs
c.setStrokeColor(MUTED); c.setLineWidth(0.6)
ym_ = dy0 + 8.5 * MM
c.line(lx[0], ym_, lx[1], ym_); c.line(lx[0], ym_ - 1 * MM, lx[0], ym_ + 1 * MM); c.line(lx[1], ym_ - 1 * MM, lx[1], ym_ + 1 * MM)
text(c, "받침 구멍 간격 20 mm", (lx[0] + lx[1]) / 2, ym_ + 1.6 * MM, 7.2, "KR", MUTED, "c")
yy = y_blk - 11 * MM
yy = numbered(["화면에서 떨어진 책상 위에서 납땜합니다. LED마다 <b>긴 다리(+)</b>에 330Ω 저항을 잇고, 저항 반대쪽 3개를 <b>빨강 선</b> 하나에 모읍니다.",
               "<b>짧은 다리(−)</b> 3개를 <b>검정 선</b> 하나에 모읍니다. LED 사이는 받침 구멍에 맞춰 20 mm씩 띄웁니다.",
               "납땜한 곳마다 열수축 튜브를 씌우세요. 다리끼리, 또는 화면 기판에 닿으면 안 됩니다.",
               "두 선은 25 cm쯤 남겨 둡니다. 11단계에서 뒤로 빼고, 16단계에서 5V에 잇습니다."], hx0, yy, HALF, 9.0, 2.0 * MM)
yy -= 1 * MM
hh_ = note_box(c, hx0, yy, HALF, "5V는 어디서 받나요 (제안, 아직 해 보지 않음)",
               "맥미니에는 핀이 없어서 USB-C 포트에서 받습니다. 가장 쉬운 방법은 <b>USB-C → USB-A 변환 젠더</b>에 안 쓰는 USB-A 케이블을 꽂고, "
               "케이블을 잘라 <b>빨강(5V)</b>과 <b>검정(GND)</b> 선만 쓰는 것입니다. 흰색, 초록 선은 짧게 잘라 따로 감싸 둡니다. "
               "잇기 전에 테스터로 5V가 나오는지, 어느 선이 +인지 확인하세요.", "tip", 8.4)
yy -= hh_ + 2 * MM
P("지금 코드에는 이 LED를 켜고 끄는 부분이 없어서, 맥미니가 켜져 있는 동안 셋 다 계속 켜져 있습니다.", hx0, yy, HALF, 8.2, "KR", MUTED)

# ---- 7, 8
two(SEC_C)
step(7, L1x, TOP, HALF, H_, "c07_flock", [IMGP("t_hood", 1, "후드", 22), ICON(ic_flock, 1, "검정 융지")],
     "후드를 뒤집어 놓고, 안쪽 천장과 양옆 벽에 검정 융지를 오려 붙이세요. <b>비스듬한 홈과 앞 창은 피합니다.</b>",
     [("tip", None, "뒤쪽 배경이 검을수록 홀로그램 얼굴이 또렷합니다.")], flip=True)
step(8, L2x, TOP, HALF, H_, "c08_glass", [IMGP("t_glass", 1, "하프미러", 22)],
     "하프미러 보호필름을 벗기고, 열린 바닥 쪽에서 양옆 홈에 끝까지 미끄러뜨려 넣으세요.",
     [("warn", "코팅 면이 위 (상판이 올 쪽)", "반대로 넣으면 얼굴이 두 겹으로 보입니다. <b>찾는 법</b>: 손끝을 대 보면 코팅 면은 손끝과 비친 상이 딱 붙어 보이고, 반대 면은 사이가 뜹니다.")],
     labels={"coat": ("코팅 면", -30 * MM, 16 * MM, "l")})

# ---- 9, 10
two(SEC_C)
step(9, L1x, TOP, HALF, H_, "c09_panel", [IMGP("t_display", 1, "상판 조립품 (4~6단계)", 30)],
     "상판 조립품을 <b>뒤집은 그대로</b>(화면 기판이 위로 보이게) 뒤집힌 후드 위에 얹으세요. LED 받침이 후드의 <b>앞 창 쪽</b>으로 가야 합니다. 네 귀퉁이 구멍을 후드 나사 구멍에 맞춥니다.")
step(10, L2x, TOP, HALF, H_, "c10_hood_screws", [SCR(3, 8, 4)], "M3 × 8 나사 4개로 상판과 후드를 고정하세요. (2 mm 렌치)")

# ---- 11 plugs
new_page(SEC_C)
W11 = CW * 0.60
step(11, M, TOP, W11, H_, "c11_plugs", [IMGP("t_fpc", 1, "HDMI 어댑터 A1 + 리본", 28), IMGP("t_usb", 1, "USB 케이블", 22)],
     "뒤집어 둔 채로 화면에 플러그를 꽂고, LED 선을 뒤로 빼 두세요.",
     labels={"a1": ("HDMI 어댑터 A1 + 리본", 24 * MM, 6 * MM, "r"),
             "usb": ("USB → Power 단자", -22 * MM, -24 * MM, "l"),
             "lead": ("LED 선", -14 * MM, 9 * MM, "l"),
             "touch": ("Touch 단자는 비워 둠", 16 * MM, 10 * MM, "r")})
ex = M + W11 + 8 * MM
ew = CW - W11 - 8 * MM
divider_v(ex - 4 * MM, BOT, TOP - 2 * MM)
text(c, "꽂는 것 3가지", ex, TOP - 6 * MM, 12, "KR-B")
yy = numbered(["<b>HDMI</b>: 일자 어댑터 A1을 화면 HDMI 단자에 끝까지 꽂고, 리본을 A1의 커넥터에 끼웁니다. 걸쇠를 올리고, 리본을 넣고, 걸쇠를 내립니다. 접점 방향은 세트 설명을 따르세요.",
               "<b>USB</b>: 마이크로 5핀 플러그를 HDMI 바로 옆의 <b>Power</b> 단자에 꽂습니다. 반대쪽 모서리의 Touch 단자는 비워 둡니다.",
               "<b>LED 선</b>: 6단계에서 만든 빨강, 검정 선을 화면 기판 위로 지나 뒤로 뺍니다. 테이프로 한 군데 붙여 두면 편합니다."],
              ex, TOP - 12 * MM, ew)
yy -= 2 * MM
hh_ = note_box(c, ex, yy, ew, "나중에 꽂아도 됩니다",
               "완성한 뒤에도 뒷벽 창 위쪽 틈(높이 15.6 mm)으로 플러그를 꽂고 뺄 수 있습니다. 다만 두 단자가 뒷면에서 3 cm쯤 안쪽에 있어서 지금 꽂아 두는 쪽이 편합니다.", "tip", 8.6)
yy -= hh_ + 3 * MM
note_box(c, ex, yy, ew, "단자 자리는 사진에서 잰 값입니다",
         "만든 회사의 제품 사진에서 재어 그렸습니다 (0.5 mm 안팎). 플러그 크기는 어림입니다. 플러그가 상판이나 블록에 닿으면 억지로 꽂지 말고 알려 주세요.", "warn", 8.6)

# ---- 12, 13
two(SEC_C)
step(12, L1x, TOP, HALF, H_, "c12_lower", [IMGP("t_lid", 1, "뚜껑 조립품 (4~11단계)", 30)],
     "뚜껑 조립품을 바로 세워 두 손으로 들고, 케이블을 뒤쪽 창으로 늘어뜨린 채 본체 바닥 위에 <b>똑바로</b> 내리세요. 하프미러는 홈을 따라 내려가 상판에 닿습니다.",
     [("tip", None, "LED 받침이 빛 파이프 바로 위로 내려옵니다. 중간에 걸리면 누르지 말고 빛 파이프와 케이블이 끼었는지 보세요.")],
     flip=True, flip_label="바로 세우기",
     labels={"cables": ("케이블은 뒤로", -12 * MM, -10 * MM, "l"), "window": ("뒷벽 창", 22 * MM, -12 * MM, "r")})
step(13, L2x, TOP, HALF, H_, "c13_top_screws", [SCR(3, 12, 2)],
     "상판 앞쪽 두 모서리 구멍에 <b>위에서</b> M3 × 12 나사 2개를 넣고 조이세요. (2 mm 렌치)",
     [("tip", None, "본체를 뒤집지 않습니다. 맥미니가 들어 있으니 눕히거나 뒤집지 마세요.")])

# ---- 14, 15
two(SEC_C)
step(14, L1x, TOP, HALF, H_, "c14_rear_screws", [SCR(3, 10, 2)],
     "뒷벽 위쪽 양 끝의 구멍 2개에 <b>뒤에서</b> M3 × 10 나사를 넣고 조이세요. 나사는 뒷벽을 지나 상판의 블록에 박힙니다.")
step(15, L2x, TOP, HALF, H_, "c15_back", [IMGP("t_back", 1, "후드 뒤판", 22), SCR(3, 8, 4)],
     "후드 뒤판을 뒤에서 대고 M3 × 8 나사 4개로 고정하세요.",
     [("tip", None, "뒤판 안쪽 면에도 융지를 붙이면 더 좋습니다.")])

# ---- 16 rear cables
new_page(SEC_C)
W16 = CW * 0.60
r16 = step(16, M, TOP, W16, H_ - 30 * MM, "c16_cables", None,
           "뒤쪽 창으로 케이블을 꽂으세요. <b>전원선은 아직 꽂지 않습니다.</b> 번호는 오른쪽 글의 번호입니다.", valign="t")
if r16:
    L_ = r16["labels"]
    for n_, lid, dx_, dy_ in ((1, "hdmi", -6 * MM, -16 * MM), (2, "tb_disp", 2 * MM, -17 * MM), (3, "tb_led", 13 * MM, -12 * MM),
                              (4, "tb_judge", -3 * MM, -20 * MM), (5, "lan", -9 * MM, -17 * MM), (6, "power", -14 * MM, -12 * MM)):
        if lid in L_:
            pin(n_, L_[lid], dx_, dy_)
    if "button" in L_:
        px, py = L_["button"]
        callout(c, px, py, px - 8 * MM, py - 13 * MM, "전원 버튼 (바닥, 손가락으로)", side="l")
ex = M + W16 + 8 * MM
ew = CW - W16 - 8 * MM
divider_v(ex - 4 * MM, BOT, TOP - 2 * MM)
text(c, "뒤에서 꽂는 순서", ex, TOP - 6 * MM, 12, "KR-B")
yy = numbered(["<b>HDMI</b>: 리본 끝에 ㄱ자 어댑터(A2와 A3 가운데 리본이 위로 올라가는 쪽)를 끼우고 맥미니 HDMI에 꽂습니다. 남는 리본은 꺾어 접지 말고 둥글게 말아 둡니다.",
               "<b>화면 USB</b>: 화면 Power 단자에서 내려온 USB-C 플러그를 Thunderbolt 포트에 꽂습니다.",
               "<b>LED 5V</b>: LED의 빨강, 검정 선을 5V 선에 이어 Thunderbolt 포트에 꽂습니다 (6단계의 제안).",
               "<b>남은 Thunderbolt 포트</b>는 판사 박스 자리입니다 ('연결과 첫 전원' 쪽).",
               "<b>랜 포트</b>는 공유기 자리입니다 ('연결과 첫 전원' 쪽).",
               "<b>전원</b>은 모든 연결이 끝난 뒤 맨 마지막에 꽂습니다."], ex, TOP - 12 * MM, ew, 9.0, 2.2 * MM)
yy -= 2 * MM
hh_ = note_box(c, ex, yy, ew, None,
               "Thunderbolt 포트 3개는 어느 것에 꽂아도 됩니다. 그림의 포트 자리는 어림이니 실물에 맞추세요.", "tip", 8.6)
yy -= hh_ + 3 * MM
note_box(c, ex, yy, ew, "뽑을 때", "맥미니를 한 손으로 잡고 뽑으세요. 그냥 당기면 맥미니가 뒤로 4 mm쯤 끌려옵니다.", "warn", 8.6)

# ================================================================== JUDGE STEPS
two(SEC_J)
step(1, L1x, TOP, HALF, H_, "j01_feet", [IMGP("t_jshell", 1, "몸통", 22), IMGP("t_foot", 4, "고무발", 16)],
     "판사 박스 몸통을 뒤집어 놓고 고무발 4개를 붙이세요.", flip=True)
step(2, L2x, TOP, HALF, H_, "j02_relay", [IMGP("t_relay", 1, "4채널 릴레이", 24), SCR(2.5, 6, 4)],
     "릴레이를 <b>초록 단자가 뒷면 쪽</b>으로 오게 받침 4개 위에 얹고, M2.5 × 6 나사 4개로 고정하세요. (1.5 mm 렌치)")

two(SEC_J)
step(3, L1x, TOP, HALF, H_, "j03_leds", [IMGP("t_led_w", 1, "흰색", 13), IMGP("t_led_r", 1, "빨강", 13)],
     "LED 2개를 안쪽에서 앞벽 구멍에 꽂으세요. <b>위 흰색 CAMERA POWER, 아래 빨강 BLOCKED</b>.",
     labels={"led_campower": ("흰색", 8 * MM, 8 * MM, "r"), "led_blocked": ("빨강", -9 * MM, -7 * MM, "l")})
step(4, L2x, TOP, HALF, H_, "j04_lightpipes", [IMGP("t_lp", 2, "빛 파이프", 14)], "빛 파이프 2개를 앞면 창에 바깥에서 끼우세요.")

new_page(SEC_J)
subbuild_frame("받침판 조립")
lib.TINT = SOFT
wB = (CW - 8 * MM) / 2
step(5, M + 1 * MM, TOP - 9 * MM, wB, H_ - 10 * MM, "j05_esp", [IMGP("t_deck", 1, "받침판", 22), IMGP("t_esp", 1, "ESP32-S3", 22)],
     "ESP32-S3를 <b>핀이 아래</b>, <b>USB-C가 왼쪽 끝</b>으로 가게 받침판에 얹으세요. 핀은 받침판 구멍으로 내려가고, 보드 양 끝이 턱에 걸립니다.",
     labels={"usbc": ("USB-C → 왼쪽 벽 구멍 (본체와 잇는 자리)", 3 * MM, 30 * MM, "r")})
step(6, M + wB + 7 * MM, TOP - 9 * MM, wB, H_ - 10 * MM, "j06_atecc",
     [IMGP("t_atecc", 1, "ATECC608", 20), ICON(ic_tape, 1, "폼테이프", 16), ICON(ic_zip, 1, "케이블 타이", 18)],
     "ATECC608 보드를 폼테이프로 받침판의 얕은 홈에 붙이고, 케이블 타이를 양옆 구멍에 끼워 묶으세요.")
lib.TINT = None

# ---- judge wiring (step 7)
new_page(SEC_J)
step_num(c, 7, M, TOP)
P("배선하세요. 받침판을 넣기 전에 ESP32 핀(받침판 아래로 나온 쪽)에 점퍼선을 먼저 꽂아 두면 편합니다. 핀 번호는 펌웨어 기본값(judge_config.h) 그대로입니다.",
  M + 14 * MM, TOP - 1 * MM, CW * 0.6, 10.2, "KR-M", INK, 15)
parts_box(c, M + 14 * MM + CW * 0.62, TOP + 1.5 * MM, [ICON(ic_jumper, 14, "점퍼선", 18), ICON(ic_res330, 1, "330Ω", 18), ICON(ic_res1k, 2, "1kΩ", 18)])
# left: table
tx0, ty0 = M, TOP - 26 * MM
colws = [24 * MM, 66 * MM, 40 * MM]
rows = [("ESP32-S3", "연결", "메모"),
        ("GPIO 5", "릴레이 IN1  (칸 1: 거실 카메라)", "릴레이 칸 0"),
        ("GPIO 6", "릴레이 IN2  (칸 2: 가짜 IoT 기기)", "릴레이 칸 1"),
        ("GPIO 7", "릴레이 IN3  (칸 3: 현관 카메라)", "릴레이 칸 2"),
        ("GPIO 15", "릴레이 IN4  (칸 4: 예비)", "릴레이 칸 3"),
        ("5V", "릴레이 VCC", ""),
        ("GND", "릴레이 GND, 버튼 한쪽", ""),
        ("GPIO 0", "승인 버튼 다른 쪽", "보드 BOOT 버튼과 같은 핀"),
        ("GPIO 2", "330Ω → 버튼 LED → GND", "버튼에 LED가 있을 때"),
        ("GPIO 8, 9", "ATECC608 SDA, SCL", "서명 켤 때만 (기본 꺼짐)"),
        ("3V3, GND", "ATECC608 VCC, GND", "")]
rh = 8.4 * MM
for i, row in enumerate(rows):
    yy = ty0 - i * rh
    if i == 0:
        c.setFillColor(INK); c.rect(tx0, yy - rh, sum(colws), rh, fill=1, stroke=0)
    elif i % 2 == 0:
        c.setFillColor(SOFT); c.rect(tx0, yy - rh, sum(colws), rh, fill=1, stroke=0)
    xx = tx0
    for j, cell in enumerate(row):
        f = "KR-B" if i == 0 else ("SANS-SB" if j == 0 else "KR")
        col = white if i == 0 else (MUTED if j == 2 else INK)
        P(cell, xx + 2 * MM, yy - 2.2 * MM, colws[j] - 3 * MM, 8.6 if j < 2 else 7.8, f, col)
        xx += colws[j]
c.setStrokeColor(INK); c.setLineWidth(0.9)
c.rect(tx0, ty0 - len(rows) * rh, sum(colws), len(rows) * rh, fill=0, stroke=1)
P("칸 번호와 기기는 맥미니 설정 파일(/etc/companion/config.yaml)의 relay_channel 과 같습니다. 바꾸면 judge_config.h 도 같이 바꾸세요.",
  tx0, ty0 - len(rows) * rh - 3 * MM, sum(colws), 8.2, "KR", MUTED)
# right: load side diagram
gx0 = M + sum(colws) + 12 * MM
gw = PW - M - gx0
text(c, "전원 쪽 (릴레이 접점과 뒷면 잭)", gx0, TOP - 30 * MM, 11, "KR-B")
tag(gx0 + tw("전원 쪽 (릴레이 접점과 뒷면 잭)", 11, "KR-B") + 3 * MM, TOP - 31.6 * MM)
C9, C5 = HexColor("#1F1F1F"), HexColor("#E08000")
ry0 = TOP - 50 * MM
RS = 15 * MM


def ry(i):
    return ry0 - i * RS


def jack(x, y, lab, desc, side="r"):
    c.setFillColor(HexColor("#2E2E30")); c.setStrokeColor(INK); c.setLineWidth(0.8)
    c.circle(x, y, 3.4 * MM, fill=1, stroke=1)
    c.setFillColor(white); c.circle(x, y, 1.1 * MM, fill=1, stroke=0)
    if side == "r":
        text(c, lab, x + 5.5 * MM, y + 0.4 * MM, 9, "SANS-B")
        text(c, desc, x + 5.5 * MM, y - 3.6 * MM, 6.8, "KR", MUTED)
    else:
        text(c, lab, x, y + 5 * MM, 9, "SANS-B", INK, "c")
        text(c, desc, x, y - 7.6 * MM, 6.8, "KR", MUTED, "c")


def wire(p0, p1, col, lw=1.8):
    c.setStrokeColor(col); c.setLineWidth(lw); c.setLineCap(1)
    mx = (p0[0] + p1[0]) / 2
    pth = c.beginPath(); pth.moveTo(*p0); pth.curveTo(mx, p0[1], mx, p1[1], *p1)
    c.drawPath(pth, stroke=1, fill=0)
    c.setLineCap(0)


xin = gx0 + 9 * MM
yA, yB = ry(0) - 4 * MM, ry(3) + 4 * MM
rx_ = gx0 + 38 * MM
rw_ = 30 * MM
xo = gx0 + gw - 34 * MM
src = {0: (yA, C9), 1: (yB, C5), 2: (yA, C9), 3: (yB, C5)}
outs = ["거실 카메라", "가짜 IoT 기기", "현관 카메라", "예비"]
for i in range(4):
    y_ = ry(i)
    ys, col = src[i]
    wire((xin + 3.4 * MM, ys), (rx_, y_), col)
    wire((rx_ + rw_, y_ - 2.5 * MM), (xo - 3.4 * MM, y_ - 2.5 * MM), col)
for i in range(4):
    y_ = ry(i)
    c.setFillColor(HexColor("#EDEDEA")); c.setStrokeColor(INK); c.setLineWidth(0.9)
    c.roundRect(rx_, y_ - 5 * MM, rw_, 10 * MM, 1.5, fill=1, stroke=1)
    text(c, f"릴레이 {i + 1}", rx_ + rw_ / 2, y_ - 1.2 * MM, 7.8, "KR-B", INK, "c")
    text(c, "COM", rx_ + 1.2 * MM, y_ - 1.0 * MM, 5.6, "MONO-SB", INK)
    text(c, "NC", rx_ + rw_ - 1.2 * MM, y_ + 1.6 * MM, 5.6, "MONO", MUTED, "r")
    text(c, "NO", rx_ + rw_ - 1.2 * MM, y_ - 3.6 * MM, 5.6, "MONO-SB", INK, "r")
    for (px, py) in ((rx_, y_), (rx_ + rw_, y_ - 2.5 * MM)):
        c.setFillColor(INK); c.circle(px, py, 0.8 * MM, fill=1, stroke=0)
    jack(xo, y_ - 2.5 * MM, str(i + 1), outs[i])
jack(xin, yA, "IN A", "9V, 2A 이상", side="b")
jack(xin, yB, "IN B", "5V", side="b")
ly_ = ry(3) - 12 * MM
for j, (col, t) in enumerate(((C9, "9V 길: 카메라 2대"), (C5, "5V 길: 가짜 IoT 기기"))):
    lx_2 = gx0 + j * 48 * MM
    c.setStrokeColor(col); c.setLineWidth(2.2); c.line(lx_2, ly_, lx_2 + 9 * MM, ly_)
    text(c, t, lx_2 + 11 * MM, ly_ - 1.1 * MM, 8, "KR-SB")
P("그림의 선은 모두 + 선입니다. − 선(잭 바깥쪽)은 같은 어댑터끼리 묶습니다: IN A − 를 잭 1, 3 − 에, IN B − 를 잭 2, 4 − 에.",
  gx0, ly_ - 4 * MM, gw, 8.2, "KR")
yy = ly_ - 16 * MM
note_box(c, gx0, yy, gw, "NO에 연결하세요", "기기 + 선은 릴레이 <b>COM과 NO</b>에. 판사 칩이 꺼지거나 선이 빠지면 기기도 꺼집니다 (펌웨어 설명서 그대로).", "warn", 8.4)
yy -= 22 * MM
P("<b>앞면 표시등 (제안)</b>: 흰색 CAMERA POWER는 잭 1의 +와 − 사이에 1kΩ와 함께, 빨강 BLOCKED는 릴레이 1의 NC에서 1kΩ를 거쳐 − 로. "
  "코드 없이 릴레이 접점이 직접 켜서, 카메라에 정말 전기가 가는지 그대로 보여 줍니다.", gx0, yy, gw, 8.4)

two(SEC_J)
step(8, L1x, TOP, HALF, H_, "j07_deck", [SCR(3, 8, 3)],
     "받침판 조립품을 기둥 3개 위에 얹고 M3 × 8 나사 3개로 고정하세요. (2 mm 렌치)",
     [("tip", None, "아래로 내려가는 점퍼선은 릴레이 위 여유가 3 mm뿐이라 옆으로 눕혀 지나가게 하세요.")])
step(9, L2x, TOP, HALF, H_, "j08_io", [IMGP("t_io_jacks", 1, "뒷면 판 + DC 잭 6", 26)],
     "뒷면 판에 DC 잭 6개를 먼저 달고(너트는 안쪽) 선을 납땜한 뒤, 위에서 양옆 홈으로 미끄러뜨려 넣으세요.",
     [("tip", None, "긴 구멍 판(slot)을 쓰면 선 달린 어댑터 선을 긴 구멍으로 빼고 아래 작은 구멍에 케이블 타이로 묶습니다.")])

two(SEC_J)
step(10, L1x, TOP, HALF, H_, "j09_button", [IMGP("t_jlid", 1, "뚜껑", 22), IMGP("t_button", 1, "60 mm 버튼", 20), IMGP("t_nut", 1, "너트", 14)],
     "버튼을 뚜껑 위에서 큰 구멍에 넣고, 아래에서 너트를 조이세요. 버튼 아래 고정 돌기가 있으면 옆의 작은 구멍 2개에 맞춥니다.")
step(11, L2x, TOP, HALF, H_, "j10_window", [IMGP("t_window", 1, "봉인 창", 20), SCR(2.5, 10, 4)],
     "봉인 창 아크릴의 보호필름을 벗기고 뚜껑 창 위에 맞춰 얹은 뒤, M2.5 × 10 나사 4개로 고정하세요. (1.5 mm 렌치)")

new_page(SEC_J)
step(12, M, TOP, CW * 0.66, H_, "j11_lid", [SCR(3, 10, 4)],
     "버튼 선(GPIO 0, GND, 버튼 LED)을 연결한 뒤 뚜껑을 덮고 M3 × 10 나사 4개로 고정하세요. ESP32 USB-C는 왼쪽 벽 구멍으로 보입니다. 본체와 잇는 자리입니다.")
ex = M + CW * 0.66 + 8 * MM
ew = CW - CW * 0.66 - 8 * MM
text(c, "판사 박스 표시", ex, TOP - 6 * MM, 11, "KR-B")
rows2 = [("흰색 켜짐", "카메라에 전기가 갑니다"), ("빨강 켜짐", "카메라 전원이 끊겼습니다 (차단)"),
         ("버튼 LED 켜짐", "승인된 기기가 있음"), ("버튼 LED 느린 깜빡임", "승인 요청 중 (본체가 물어봄)"), ("버튼 LED 빠른 깜빡임", "끊긴 기기가 있음"),
         ("버튼 짧게", "끊긴 기기 복구 + 승인, 또는 지금 요청 승인 (요청 뜬 지 1초 안에 누르면 무시)"),
         ("버튼 2초 이상", "요청 취소, 모든 승인 철회 (끊긴 기기는 그대로)")]
yy = TOP - 14 * MM
for k_, v_ in rows2:
    label_cell(c, ex, yy - 4.6 * MM, k_, 7.8, fill=SOFT2, color=INK)
    hh_ = P(v_, ex, yy - 7 * MM, ew, 8.6)
    yy -= max(13 * MM, 9.5 * MM + hh_)
P("버튼과 LED 동작은 펌웨어 설명서(firmware/README.md)의 'Button and LEDs' 표를 따릅니다.", ex, yy - 2 * MM, ew, 7.8, "KR", MUTED)

# ================================================================== CONNECT
new_page("연결과 첫 전원")
text(c, "세 상자 연결", M, TOP - 6 * MM, 15, "KR-B")
text(c, "본체(맥미니), 판사 박스, 공유기를 뒤에서 본 모습", M + tw("세 상자 연결", 15, "KR-B") + 5 * MM, TOP - 5.6 * MM, 9.2, "KR", MUTED)
r = img_or_box("f02_rear", M, BOT + 50 * MM, CW, TOP - BOT - 59 * MM)
if r:
    L_ = r["labels"]
    for n_, lid, dx_, dy_ in ((1, "jlink", 4 * MM, 13 * MM), (1, "tb_judge", 2 * MM, -24 * MM),
                              (2, "lan", -10 * MM, 16 * MM), (2, "rlan", -12 * MM, 20 * MM),
                              (3, "rwan", 14 * MM, 16 * MM), (3, "wan_end", 2 * MM, 11 * MM),
                              (4, "rpwr", -22 * MM, 8 * MM),
                              (5, "jack_3", 0, 7.5 * MM),          # 잭 위쪽에 둔다 (아래에는 새김 글자 IN A, IN B, 1~4 가 있음)
                              (6, "power", -18 * MM, 6 * MM), (6, "pwr_end", -9 * MM, 8 * MM)):
        if lid in L_:
            pin(n_, L_[lid], dx_, dy_)
    if "wan_end" in L_:
        text(c, "집 공유기로", L_["wan_end"][0] + 2 * MM, L_["wan_end"][1] - 5.8 * MM, 8, "KR-SB", INK, "r")
    if "pwr_end" in L_:
        text(c, "콘센트로", L_["pwr_end"][0] - 2 * MM, L_["pwr_end"][1] - 5.5 * MM, 8, "KR-SB", INK, "c")
yy = BOT + 40 * MM
gap4 = 5 * MM
cols4 = (CW - 3 * gap4) / 4
blocks = [((1,), "맥미니 → 판사 박스",
           "맥미니 뒤 Thunderbolt(USB-C) 포트와 판사 박스 왼쪽 벽의 ESP32 USB-C를 <b>데이터 케이블</b>로 잇습니다. 판사 칩 전원도 이 선으로 들어갑니다. "
           "보드에 USB가 두 개면 'USB'라고 쓰인 쪽. C-C 케이블로 전원이 안 들어오는 보드도 있습니다. 그러면 USB-C → USB-A 젠더와 A-C 케이블로 바꿔 보세요."),
          ((2, 3, 4), "맥미니 → 공유기 → 집 공유기",
           "맥미니 랜 포트를 공유기 <b>LAN</b> 포트에, 공유기 <b>WAN</b> 포트를 집 공유기에 랜선으로 잇습니다. 공유기 전원은 마이크로 USB 5V. "
           "<b>맥미니 와이파이는 끄고</b> 계속 꺼 둡니다. 공유기의 리피터 기능(집 와이파이에 무선으로 붙기)은 쓰지 않습니다."),
          ((5,), "기기 전원 (DC 잭)",
           "IN A에 9V 어댑터, IN B에 5V 어댑터. 출력 1 거실 카메라, 2 가짜 IoT 기기, 3 현관 카메라 (설정 파일의 relay_channel 순서). "
           "잭 이름은 뒷면 판에 새겨져 있습니다. <b>220V는 연결하지 않습니다.</b>"),
          ((6,), "맥미니 전원은 마지막에",
           "전원선을 꽂고, 처음 한 번은 바닥의 전원 버튼을 누릅니다 (자동 켜짐을 설정해 두었으면 저절로 켜집니다). "
           "판사 박스는 처음엔 학습 모드(JUDGE_GUARD_ENABLED 0)라 재기만 하고 끊지 않습니다.")]
for i, (nums, t, b) in enumerate(blocks):
    bx = M + i * (cols4 + gap4)
    xx = bx
    for n_ in nums:
        badge(n_, xx + 2.6 * MM, yy + 1.2 * MM)
        xx += 6 * MM
    text(c, t, xx + 1 * MM, yy, 10.2, "KR-B")
    P(b, bx, yy - 3.5 * MM, cols4, 8.5)

# ================================================================== SETTINGS 1
new_page("설정 1  맥미니와 공유기")
colw2 = (CW - 10 * MM) / 2
x2_ = M + colw2 + 10 * MM
divider_v(M + colw2 + 5 * MM, BOT, TOP - 2 * MM)
hh_ = note_box(c, M, TOP - 1 * MM, CW, "먼저 알아 두세요",
               "아래 설치 스크립트는 Claude가 썼고, <b>실제 맥과 실제 공유기에서는 아직 한 번도 돌려 보지 못했습니다</b> (리눅스에서 흉내 낸 환경으로만 확인). "
               "항상 --dry-run 을 먼저 읽고, 오류가 나면 화면에 나온 글을 그대로 알려 주세요. 자세한 설명은 코드 폴더의 deploy/macos/README.md 와 deploy/router/README.md 입니다.",
               "warn", 8.8)
ytop2 = TOP - 1 * MM - hh_ - 5 * MM
# left column: Mac mini
text(c, "맥미니", M, ytop2 - 5 * MM, 15, "KR-B")
yy = ytop2 - 12 * MM
yy = numbered(["macOS 15 이상인지 확인하고, <b>python.org 의 Python 3.13</b>을 설치합니다. 설치 뒤 응용 프로그램의 Python 3.13 폴더에서 Install Certificates.command 를 두 번 누릅니다.",
               "코드 폴더를 홈 폴더 바로 아래에 <b>~/CompAnIon</b> 으로 복사합니다. 데스크탑, 문서, 다운로드 폴더는 피합니다.",
               "터미널에서 설치합니다. 첫 줄은 무엇을 할지 보여 주기만 합니다."], M, yy, colw2)
yy -= code_block(["cd ~/CompAnIon",
                  "sudo bash deploy/macos/setup_mac.sh --dry-run",
                  "sudo bash deploy/macos/setup_mac.sh"], M + 7.5 * MM, yy + 1 * MM, colw2 - 7.5 * MM) + 3 * MM
badge(4, M + 2.6 * MM, yy - 2.9 * MM)
yy -= P("<b>와이파이를 끕니다</b> (시스템 설정 > Wi-Fi). 맥미니는 랜선 하나로만 나가야 합니다.", M + 7.5 * MM, yy - 0.6 * MM, colw2 - 7.5 * MM, 9.2) + 2.6 * MM
badge(5, M + 2.6 * MM, yy - 2.9 * MM)
yy -= P("잠들지 않게, 그리고 전기가 들어오면 저절로 켜지게 합니다.", M + 7.5 * MM, yy - 0.6 * MM, colw2 - 7.5 * MM, 9.2) + 2.0 * MM
yy -= code_block(["sudo pmset -a sleep 0", "sudo pmset -a autorestart 1"], M + 7.5 * MM, yy, colw2 - 7.5 * MM) + 3 * MM
badge(6, M + 2.6 * MM, yy - 2.9 * MM)
yy -= P("Home Assistant(Docker Desktop)와 감사 A(Ollama)는 deploy/macos/README.md 5장 순서대로 합니다. 실험과 데모 기간에는 macOS 자동 업데이트를 꺼 두세요.",
        M + 7.5 * MM, yy - 0.6 * MM, colw2 - 7.5 * MM, 9.2) + 2.6 * MM
# right column: router
text(c, "공유기 (GL.iNet GL-MT300N-V2)", x2_, ytop2 - 5 * MM, 15, "KR-B")
yy = ytop2 - 12 * MM
yy = numbered(["공유기를 켜고 맥미니 랜 포트를 공유기 <b>LAN</b> 포트에 꽂은 뒤, 브라우저에서 http://192.168.8.1 을 엽니다. 언어를 고르고 <b>관리자 비밀번호</b>를 길게 정한 다음 펌웨어를 업데이트합니다.",
               "공유기 <b>WAN</b> 포트를 집 공유기에 랜선으로 잇습니다.",
               "맥미니 터미널에서 공유기를 설정합니다. 맥미니 쪽 설치(왼쪽 3번)를 먼저 끝내야 합니다."], x2_, yy, colw2)
yy -= code_block(["sudo bash /opt/companion/deploy/router/setup_router.sh --dry-run",
                  "sudo bash /opt/companion/deploy/router/setup_router.sh",
                  "sudo bash /opt/companion/deploy/router/router_ctl.sh status"], x2_ + 7.5 * MM, yy + 1 * MM, colw2 - 7.5 * MM) + 2.5 * MM
yy -= P("처음 실행하면 세 가지를 묻습니다: 공유기 열쇠 지문을 기록할지(y), 관리자 비밀번호, 새 <b>IoT 와이파이 비밀번호</b>(12~63자, 두 번). "
        "마지막 단계에 OK 가 세 줄 나와야 합니다. PROBLEM 줄이 있으면 멈추고 알려 주세요.",
        x2_ + 7.5 * MM, yy, colw2 - 7.5 * MM, 8.8, "KR", INK2) + 3 * MM
badge(4, x2_ + 2.6 * MM, yy - 2.9 * MM)
yy -= P("카메라, 플러그, 전구, 가짜 IoT 기기를 새 와이파이 <b>CompAnIon-IoT</b> 에 붙이고, 붙은 기기 목록을 봅니다.",
        x2_ + 7.5 * MM, yy - 0.6 * MM, colw2 - 7.5 * MM, 9.2) + 2.0 * MM
yy -= code_block(["sudo bash /opt/companion/deploy/router/router_ctl.sh leases"], x2_ + 7.5 * MM, yy, colw2 - 7.5 * MM) + 3 * MM
note_box(c, x2_, yy, colw2, "비밀번호는 종이에",
         "공유기 관리자 비밀번호와 IoT 와이파이 비밀번호는 깃허브, 메신저, AI 채팅에 올리지 마세요. API 키가 든 /etc/companion/exec.env, audit.env 도 마찬가지입니다.", "warn", 8.4)

# ================================================================== SETTINGS 2
new_page("설정 2  시작, 화면, 점검")
divider_v(M + colw2 + 5 * MM, BOT, TOP - 2 * MM)
text(c, "설정 파일과 시작", M, TOP - 6 * MM, 15, "KR-B")
yy = TOP - 13 * MM
yy = numbered(["설정 파일을 엽니다. 기기마다 진짜 <b>MAC</b>(위 leases 목록), <b>relay_channel</b>, 그리고 공유기 채널(network.wifi_channel)을 넣습니다. 채널은 판사 칩의 JUDGE_WIFI_CHANNEL 과 같아야 합니다.",
               "<b>/etc/companion/exec.env</b> 에 API 키와 Home Assistant 토큰을 넣습니다 (README 4장).",
               "네 서비스를 켜고, 역할 분리가 제대로 됐는지 점검합니다. <b>PROBLEM</b> 으로 시작하는 줄이 없어야 합니다."], M, yy, colw2)
yy -= code_block(["sudo nano /etc/companion/config.yaml",
                  "sudo bash /opt/companion/deploy/macos/companionctl.sh start",
                  "sudo bash /opt/companion/deploy/macos/check_install_mac.sh"], M + 7.5 * MM, yy + 1 * MM, colw2 - 7.5 * MM) + 5 * MM
text(c, "화면 (홀로그램)", M, yy - 5 * MM, 15, "KR-B")
yy -= 12 * MM
# side-section diagram of the hologram (left) + bullets (right)
sx0, sy0 = M + 2 * MM, yy - 62 * MM
sc_ = 0.36 * MM


def S(y_, z_):
    return (sx0 + (y_ + 88) * sc_, sy0 + z_ * sc_)


c.setStrokeColor(MUTED); c.setLineWidth(0.7); c.setFillColor(white)
c.rect(*S(-70, 0), 140 * sc_, 71 * sc_, fill=1, stroke=1)                               # 본체 바닥
c.setFillColor(HexColor("#D5D7DB")); c.setStrokeColor(MUTED)
c.roundRect(*S(-59.8, 2.4), 127 * sc_, 50 * sc_, 3, fill=1, stroke=1)                   # 맥미니
text(c, "Mac mini", S(4, 24)[0], S(4, 24)[1], 7, "SANS-SB", INK2, "c")
c.setStrokeColor(INK); c.setLineWidth(1.0)
pth = c.beginPath()
for i, (yy_, zz_) in enumerate([(-30, 71), (-30, 163), (70, 163), (70, 71)]):
    (pth.moveTo if i == 0 else pth.lineTo)(*S(yy_, zz_))
c.drawPath(pth, stroke=1, fill=0)                                                        # 후드
c.setFillColor(HexColor("#55555B")); c.rect(*S(-70, 68), 140 * sc_, 3 * sc_, fill=1, stroke=0)      # 상판
c.setFillColor(HexColor("#141418")); c.rect(*S(-23.4, 63.2), 74.8 * sc_, 4.8 * sc_, fill=1, stroke=0)  # 화면
c.setStrokeColor(HexColor("#7FA0B4")); c.setLineWidth(2.6)
c.line(*S(60, 71), *S(-24.9, 155.9))                                                     # 하프미러
c.setStrokeColor(GREEN_D); c.setLineWidth(1.2); c.setDash(3, 2)
c.line(*S(14, 68), *S(14, 117)); c.line(*S(14, 117), *S(-66, 117)); c.setDash()
arrow(c, *S(-52, 117), *S(-80, 117), w=3, head=8, fill=GREEN)
text(c, "관객", S(-84, 128)[0], S(-84, 128)[1], 8, "KR-SB")
text(c, "하프미러 45도", S(24, 140)[0], S(24, 140)[1], 7, "KR", INK)
text(c, "화면", S(74, 63.5)[0], S(74, 63.5)[1], 7, "KR-SB", INK)
text(c, "옆에서 본 단면", S(-70, 167)[0], S(-70, 167)[1], 7, "KR-SB", MUTED)
bx_ = sx0 + 70 * MM
bw_ = M + colw2 - bx_
yb_ = bullets(["화면은 위를 보고 누워 있고, 45도 하프미러가 그림을 관객 쪽으로 비춥니다. 그래서 설정 파일에서 <b>screen: view: face, flip: vertical</b> 로 둡니다. 비친 얼굴이 거꾸로면 flip 을 none 으로.",
               "AMOLED는 기본이 세로(1080 × 1920)입니다. 시스템 설정 > 디스플레이 > 회전에서 가로로 돌립니다. 이 메뉴가 나오는지는 화면이 와야 확인됩니다.",
               "로그인하면 얼굴 화면이 전체 화면으로 뜨게 하려면 Chrome을 설치하고 README 8장의 세 줄을 실행합니다."],
              bx_, yy, bw_, 8.8, 2.2 * MM)
# right column: first power check + trouble
text(c, "첫 전원 점검", x2_, TOP - 6 * MM, 15, "KR-B")
yy = checks(["맥미니가 켜지고, 하프미러에 얼굴이 바로 선 모습으로 보인다",
             "앞면 LED 3개(초록, 보라, 흰색)가 켜진다",
             "맥미니 내장 스피커 소리가 본체 밖에서 들린다 (작으면 바깥에 스피커를 따로)",
             "터미널에서 ls /dev/cu.usbmodem* 에 판사 칩이 보인다",
             "router_ctl.sh status 가 채널과 기기 격리를 보여 준다",
             "check_install_mac.sh 에 PROBLEM 줄이 없다",
             "카메라를 켜면 판사 박스의 흰색 CAMERA POWER가 켜진다",
             "차단 시험 (학습 모드를 끈 뒤): 앱에서 실시간 영상 → 약 3초 뒤 카메라 꺼짐, 빨강 BLOCKED 켜짐 → 버튼 짧게 → 카메라 다시 켜짐"],
            x2_, TOP - 13 * MM, colw2, 9.0, 2.0 * MM)
yy -= 2 * MM
text(c, "안 될 때", x2_, yy - 5 * MM, 15, "KR-B")
yy -= 11 * MM
trouble = [("뚜껑이 끝까지 안 내려간다", "빛 파이프가 안으로 튀어나왔거나 케이블이 끼었습니다. 그래도 빡빡하면 슬라이서의 코끼리 발 보정 0.1~0.15 mm."),
           ("나사가 헛돈다", "구멍이 뭉개졌습니다. 순간접착제를 조금 넣고 굳힌 뒤 다시, 또는 한 치수 긴 나사."),
           ("얼굴이 두 겹으로 보인다", "하프미러 코팅 면이 반대입니다. 본체 8단계부터 다시."),
           ("화면이 안 켜지거나 깜빡인다", "리본이 양쪽 커넥터에 끝까지 들어갔는지 보고 화면 USB가 Power 단자에 꽂혔는지도 보세요. 그래도 안 되면 Power 단자에 맥미니 대신 5V 2A 어댑터를 꽂아 봅니다."),
           ("릴레이가 안 움직인다", "3.3V 신호로 5V 릴레이가 안 붙는 경우가 많습니다. JUDGE_RELAY_ACTIVE_LOW 값과 모듈 점퍼(JD-VCC)를 확인."),
           ("서비스가 공유기를 못 읽는다", "macOS의 로컬 네트워크 권한일 수 있습니다. deploy/macos/README.md 9장.")]
for k_, v_ in trouble:
    text(c, k_, x2_, yy - 3.4 * MM, 9.0, "KR-B")
    h_ = P(v_, x2_, yy - 5.0 * MM, colw2, 8.4, "KR", INK2)
    yy -= h_ + 7.2 * MM

# ================================================================== DONE
new_page(None)
img_or_box("f01_hero", M, M + 16 * MM, CW, PH - 2 * M - 40 * MM)
text(c, "완성!", M, PH - M - 14 * MM, 34, "KR-B")
P("수고했습니다. 사진을 찍어 두면 Brief와 영상에 쓸 수 있습니다. 실물에서 바꿀 곳이 보이면 scripts/companion_print_macmini.py 의 숫자를 고쳐 다시 뽑으면 됩니다. "
  "판사 칩 펌웨어와 잠금(Secure Boot)은 firmware/README.md 와 docs/LOCKING.md 순서를 따르세요. 잠금은 예비 보드로 먼저 연습합니다.",
  M + 50 * MM, PH - M - 4 * MM, CW - 50 * MM, 10.2, "KR-M", INK)
footer(c, PAGE[0])

c.showPage()
c.save()
print("pages", PAGE[0], OUT)
if NOIMG:
    print("그림 없음:", sorted(set(NOIMG)))
if MISSING:
    print("글꼴에 없는 글자:")
    for (fam, ch), where in sorted(MISSING.items()):
        print("  ", fam, repr(ch), hex(ord(ch)), "|", where)
