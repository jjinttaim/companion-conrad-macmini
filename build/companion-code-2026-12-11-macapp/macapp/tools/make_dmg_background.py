"""설치 디스크 이미지(.dmg) 창의 배경 그림을 그립니다: 앱을 Applications 폴더로 끄는 화살표와 처음 열기, 지우기 안내.

결과
  dmg-background.tiff   한 파일에 두 장: 640x488 (72 dpi)과 1280x976 (144 dpi). 레티나 화면은 큰 장을 씁니다
                        (맥의 tiffutil -cathidpicheck 가 만드는 것과 같은 짜임). build.sh 가 빌드할 때마다 새로 그림
                        (공유 폴더가 그림 파일에 꼬리표를 덧붙이면 TIFF 가 깨지므로 저장해 두지 않음).
  dmg-background.png    1280x976 확인용 (resources/, 리포와 문서에서 보기)
  dmg-preview.png       아이콘과 흰 이름을 얹어 본 모습 (어두운 모드. 폴더 아이콘은 그림용으로 단순하게 그린 것)
  dmg-preview-light.png 같은 그림에 검은 이름 (밝은 모드)

디자인 시스템: 검정 바탕, 행정 초록 #2CFF05 은 화살표 하나에만, 감사 보라와 판사 흰색은 맨 위 세 권력 띠에만.
글꼴은 앱과 같은 IBM Plex Sans 와 Plex Sans KR. 둥근 모서리, 빛 번짐, 그러데이션 없음.
Finder 는 아이콘 이름을 밝은 모드에서 검은 글씨로 씁니다(어두운 모드에선 흰 글씨). 그래서 이름 자리에
두 글자색 모두 4.5:1 이 되는 회색 받침(#767676)을 깔았고, 제목 줄도 두 아이콘의 이름을 말합니다.

창 크기: 내용 640x460. 그림은 아래로 28 더 검게 둡니다(창 높이에 제목 막대가 들어가는지가 macOS 판마다 달라도
아래에 흰 띠가 보이지 않게).

필요한 것: Pillow, fontTools, brotli (앱의 woff2 글꼴을 읽으려고).
    python3 tools/make_dmg_background.py                      # resources/ 에 확인용 PNG 들을 씀
    python3 tools/make_dmg_background.py --tiff-only 폴더      # build.sh 가 부름: 그 폴더에 TIFF 만
    --notarized 를 더하면 "처음 열기" 줄이 공증받은 판의 말로 바뀜 (막히지 않고 한 번 묻기만 함)
"""

from __future__ import annotations

import io
import os
import struct
import sys
import zlib

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FONTS = os.path.join(ROOT, "..", "pi", "companion", "appgate", "static", "fonts")

W, H, PAD = 640, 460, 28           # 창 내용 크기와 아래 여유
APP_AT, APPS_AT = (170, 214), (470, 214)   # 아이콘 가운데 (build.sh 의 .DS_Store 와 같은 값)
ICON = 104

BLACK = (0, 0, 0)
INK = (242, 242, 242)
MUTED = (160, 160, 160)
FAINT = (128, 128, 128)
LINE = (42, 42, 42)
FRAME = (78, 78, 78)
# 이름 받침: Finder 는 아이콘 이름을 밝은 모드에서 검정, 어두운 모드에서 흰색으로 씀.
# 검은 바탕에 그대로 두면 밝은 모드에서 이름이 사라지므로, 두 글자색 모두 4.5:1 이 되는 회색 받침을 깔아 둠.
PLATE = (0x76, 0x76, 0x76)
PLATE_HALF_W, PLATE_Y0, PLATE_Y1 = 54, 264, 292   # 아이콘 가운데 기준이 아니라 창 좌표 (이름 글자 약 270~285 를 덮음)
EXEC = (0x2C, 0xFF, 0x05)
AUDIT = (0xBF, 0x00, 0xFF)
JUDGE = (255, 255, 255)

HEAD_EN = "Drag CompAnIon into Applications."
HEAD_KO = "CompAnIon을 오른쪽 Applications 폴더에 끌어다 놓으세요."
ROWS = [
    ("First open", "처음 열기",
     "Blocked once: System Settings › Privacy & Security › Open Anyway",
     "한 번 막혀요: 시스템 설정 › 개인정보 보호 및 보안 › 그래도 열기"),
    ("Remove", "지우기",
     "CompAnIon menu › Remove CompAnIon… clears the app and its data",
     "CompAnIon 메뉴 › CompAnIon 제거… 로 앱과 남은 자료를 함께 지워요"),
]
# 공증받은 판: 막히지 않고, 인터넷에서 받은 앱을 열지 한 번만 물음
FIRST_OPEN_NOTARIZED = ("First open", "처음 열기",
                        "macOS asks once whether to open it. Press Open.",
                        "macOS가 열어도 되는지 한 번 물어요. 열기를 누르세요.")


_CMAPS: dict = {}


def _ttf(name: str) -> bytes:
    """앱 폴더의 woff2 를 TTF 바이트로 (FreeType 이 woff2 를 못 읽는 환경이 있어 fontTools 로 풉니다)."""
    from fontTools.ttLib import TTFont
    t = TTFont(os.path.join(FONTS, name + ".woff2"))
    _CMAPS[name] = set(t.getBestCmap())
    t.flavor = None
    buf = io.BytesIO()
    t.save(buf)
    return buf.getvalue()


_TTF: dict = {}


def font(name: str, size: float):
    if name not in _TTF:
        _TTF[name] = _ttf(name)
    f = ImageFont.truetype(io.BytesIO(_TTF[name]), round(size))
    f.cmap_name = name
    return f


def text(d: ImageDraw.ImageDraw, xy, s: str, f, fill, fallback) -> float:
    """글꼴에 없는 글자(Plex Sans KR 의 › 같은)는 fallback 글꼴로 이어 씁니다. 왼쪽 기준선에서 시작. 쓴 폭을 돌려줍니다."""
    x, y = xy
    have = _CMAPS[f.cmap_name]
    run, run_font = "", f
    for ch in s + "\0":
        use = f if (ch == "\0" or ord(ch) in have) else fallback
        if ch == "\0" or use is not run_font:
            if run:
                d.text((x, y), run, font=run_font, fill=fill, anchor="ls")
                x += d.textlength(run, font=run_font)
            run, run_font = "", use
        if ch != "\0":
            run += ch
    return x - xy[0]


def draw(s: int) -> Image.Image:
    """배율 s(1 또는 2)로 그립니다. 좌표는 모두 1배 기준 값에 s 를 곱합니다."""
    im = Image.new("RGB", (W * s, (H + PAD) * s), BLACK)
    d = ImageDraw.Draw(im)
    S = lambda v: round(v * s)

    # 맨 위 세 권력 띠: 행정, 감사, 판사 (같은 폭)
    for i, c in enumerate((EXEC, AUDIT, JUDGE)):
        d.rectangle([S(i * W / 3), 0, S((i + 1) * W / 3) - 1, S(3) - 1], fill=c)

    # 제목: 영어, 그 아래 한국어
    d.text((S(44), S(62)), HEAD_EN, font=font("IBMPlexSans-SemiBold", 22 * s), fill=INK, anchor="ls")
    text(d, (S(44), S(88)), HEAD_KO, font("IBMPlexSansKR-Medium", 14 * s), MUTED, font("IBMPlexSans-Medium", 14 * s))

    # 화살표: 앱 오른쪽에서 폴더 왼쪽까지. 시작은 작은 네모, 끝은 뾰족한 머리 (권력 회로의 선과 같은 말투)
    y = APP_AT[1]
    x0, x1 = APP_AT[0] + ICON / 2 + 30, APPS_AT[0] - ICON / 2 - 30
    d.rectangle([S(x0 - 3), S(y - 3), S(x0 + 3) - 1, S(y + 3) - 1], fill=EXEC)
    d.rectangle([S(x0 + 3), S(y - 1), S(x1 - 12), S(y + 1) - 1], fill=EXEC)
    d.polygon([(S(x1 - 13), S(y - 6)), (S(x1), S(y)), (S(x1 - 13), S(y + 6))], fill=EXEC)

    # 이름 받침 두 개 (앱, Applications)
    for x, _ in (APP_AT, APPS_AT):
        d.rectangle([S(x - PLATE_HALF_W), S(PLATE_Y0), S(x + PLATE_HALF_W) - 1, S(PLATE_Y1) - 1], fill=PLATE)

    # 놓을 자리: 폴더와 이름 받침을 함께 두르는 모서리 표시 네 개
    cx, k, t = APPS_AT[0], 14, 1.5
    left, right, top_, bottom = cx - 70, cx + 70, APPS_AT[1] - 70, PLATE_Y1 + 8
    for ex, sx in ((left, 1), (right, -1)):
        for ey, sy in ((top_, 1), (bottom, -1)):
            d.rectangle([S(min(ex, ex + sx * k)), S(ey - t / 2), S(max(ex, ex + sx * k)), S(ey + t / 2)], fill=FRAME)
            d.rectangle([S(ex - t / 2), S(min(ey, ey + sy * k)), S(ex + t / 2), S(max(ey, ey + sy * k))], fill=FRAME)

    # 아래 띠: 처음 열기, 지우기 (영어 줄과 한국어 줄)
    d.rectangle([S(44), S(330), S(W - 44), S(331) - 1], fill=LINE)
    lab_en, lab_ko = font("IBMPlexSans-Medium", 12 * s), font("IBMPlexSansKR-Medium", 11 * s)
    body_en, body_ko = font("IBMPlexSans-Regular", 12 * s), font("IBMPlexSansKR-Medium", 11 * s)
    ko_fb = font("IBMPlexSans-Regular", 11 * s)
    top = 356
    for en_l, ko_l, en, ko in ROWS:
        text(d, (S(44), S(top)), en_l, lab_en, INK, lab_en)
        text(d, (S(44), S(top + 18)), ko_l, lab_ko, FAINT, ko_fb)
        w_en = text(d, (S(144), S(top)), en, body_en, MUTED, body_en)
        w_ko = text(d, (S(144), S(top + 18)), ko, body_ko, FAINT, ko_fb)
        for line, w in ((en, w_en), (ko, w_ko)):
            if S(144) + w > S(W - 36):
                raise SystemExit(f"too long for the window: {line}")
        top += 48
    return im


def write_tiff(path: str, images: list[tuple[Image.Image, int]]) -> None:
    """여러 해상도를 한 TIFF 에 (장마다 RGB 한 띠, Adobe Deflate 압축, dpi 따로). 큰 쪽이 뒤."""
    out = bytearray(b"MM\x00\x2a\x00\x00\x00\x00")
    prev_next = 4
    for im, dpi in images:
        raw = im.convert("RGB").tobytes()
        strip = zlib.compress(raw, 9)
        strip_off = len(out)
        out += strip
        if len(out) % 2:
            out += b"\0"
        bps_off = len(out)
        out += struct.pack(">HHH", 8, 8, 8)
        res_off = len(out)
        out += struct.pack(">IIII", dpi, 1, dpi, 1)
        w, h = im.size
        tags = [
            (256, 4, 1, w), (257, 4, 1, h), (258, 3, 3, bps_off), (259, 3, 1, 8), (262, 3, 1, 2),
            (273, 4, 1, strip_off), (277, 3, 1, 3), (278, 4, 1, h), (279, 4, 1, len(strip)),
            (282, 5, 1, res_off), (283, 5, 1, res_off + 8), (284, 3, 1, 1), (296, 3, 1, 2),
        ]
        ifd_off = len(out)
        struct.pack_into(">I", out, prev_next, ifd_off)
        out += struct.pack(">H", len(tags))
        for tag, typ, count, value in tags:
            if typ == 3 and count == 1:
                out += struct.pack(">HHIHH", tag, typ, count, value, 0)
            else:
                out += struct.pack(">HHII", tag, typ, count, value)
        prev_next = len(out)
        out += b"\0\0\0\0"
    with open(path, "wb") as f:
        f.write(out)


def preview(bg: Image.Image, icon_png: str, label=INK) -> Image.Image:
    """확인용: 앱 아이콘과 단순한 폴더 그림, Finder 처럼 이름을 얹어 봄 (어두운 모드 흰색, 밝은 모드 검정)."""
    s = bg.size[0] // W
    im = bg.copy()
    d = ImageDraw.Draw(im)
    S = lambda v: round(v * s)
    if os.path.exists(icon_png):
        ic = Image.open(icon_png).convert("RGBA").resize((S(ICON), S(ICON)), Image.LANCZOS)
        im.paste(ic, (S(APP_AT[0] - ICON / 2), S(APP_AT[1] - ICON / 2)), ic)
    fx, fy = APPS_AT[0] - 44, APPS_AT[1] - 34
    d.rectangle([S(fx), S(fy), S(fx + 36), S(fy + 10)], fill=(74, 152, 222))
    d.rectangle([S(fx), S(fy + 8), S(fx + 88), S(fy + 70)], fill=(98, 176, 240))
    d.text((S(APPS_AT[0]), S(fy + 47)), "A", font=font("IBMPlexSans-Bold", 26 * s), fill=(40, 110, 180), anchor="mm")
    lab = font("IBMPlexSans-Regular", 12 * s)
    for (x, y), name in ((APP_AT, "CompAnIon"), (APPS_AT, "Applications")):
        d.text((S(x), S(y + ICON / 2 + 18)), name, font=lab, fill=label, anchor="ms")
    return im


def main(out_dir: str, tiff_only: bool = False) -> int:
    os.makedirs(out_dir, exist_ok=True)
    one, two = draw(1), draw(2)
    write_tiff(os.path.join(out_dir, "dmg-background.tiff"), [(one, 72), (two, 144)])
    if not tiff_only:
        two.save(os.path.join(out_dir, "dmg-background.png"), optimize=True)
        icon_png = os.environ.get("ICON_PNG", "")
        preview(two, icon_png).save(os.path.join(out_dir, "dmg-preview.png"), optimize=True)
        preview(two, icon_png, BLACK).save(os.path.join(out_dir, "dmg-preview-light.png"), optimize=True)
    # 다시 읽어 확인: 두 장, 크기와 dpi
    t = Image.open(os.path.join(out_dir, "dmg-background.tiff"))
    seen = []
    for i in range(2):
        t.seek(i)
        seen.append((t.size, tuple(round(v) for v in t.info.get("dpi", (0, 0)))))
    assert seen == [((W, H + PAD), (72, 72)), ((2 * W, 2 * (H + PAD)), (144, 144))], seen
    print("dmg background:", seen)
    return 0


if __name__ == "__main__":
    # 사용: make_dmg_background.py [--tiff-only] [--notarized] [출력 폴더]  (기본: resources/ 에 눈으로 볼 PNG 들을 씀)
    args = sys.argv[1:]
    only = "--tiff-only" in args
    if "--notarized" in args:
        ROWS[0] = FIRST_OPEN_NOTARIZED
    args = [a for a in args if a not in ("--tiff-only", "--notarized")]
    out = args[0] if args else os.path.join(ROOT, "resources")
    rc = main(out, only)
    if out == os.path.join(ROOT, "resources"):
        os.remove(os.path.join(out, "dmg-background.tiff"))   # TIFF 는 빌드가 만듦. 저장소에는 PNG 만 둠
    sys.exit(rc)
