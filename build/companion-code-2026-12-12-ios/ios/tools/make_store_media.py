"""App Store 에 올릴 그림을 만듭니다: 꼭 필요한 6.3형 스크린샷과 제품 페이지 헤더(검색 결과 겸용).

입력은 CI 의 store 일이 iPhone Pro Max 시뮬레이터에서 찍은 1320 × 2868 화면입니다
(ios-ci-output 가지의 store/screens). 여기서 만드는 것:

  AppStore/media/iphone-6.3/{ko,en}/N-이름.png   1206 × 2622, App Store Connect 의 '필수' 칸
                                                 (Dynamic Island 지원 iPhone, 중형 디스플레이)
  AppStore/media/header/{ko,en}.png             5244 × 2950 '범용' 헤더, 검색 결과에도 씀

헤더의 중요한 것(얼굴, 한 줄 글, 세 권력)은 애플이 정한 안전 영역 1402 × 962 (x 1921, y 660) 안에만 둡니다.
나머지 자리의 휴대폰 화면은 기기마다 잘려도 되는 배경입니다. 빛 번짐, 그라데이션, 투명은 쓰지 않습니다.

사용: python3 ios/tools/make_store_media.py <store/screens 폴더>
"""
import os
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, ".."))
OUT = os.path.join(ROOT, "AppStore", "media")
FONTS = os.path.join(ROOT, "CompAnIon", "Resources", "Fonts")
sys.path.insert(0, HERE)
from make_icon import draw as draw_face  # noqa: E402  앱 아이콘과 같은 얼굴

EXEC, AUDIT, JUDGE, LINE = "#2cff05", "#bf00ff", "#f2f2f2", "#2d2d2d"

# 올리는 순서: 말하기 → 듣는 중 → 개요 → 사건 기록 → 통계 → 권력 회로
PICKS = ["05-talk-reply", "12-listening", "01-overview", "07-events", "08-stats", "02-circuit"]

W, H = 5244, 2950
SAFE = (1921, 660, 1921 + 1402, 660 + 962)

WORDS = {
    "ko": {"line": "말 한마디로 움직이는 집 AI", "powers": ["행정", "감사", "판사"],
           "bold": "IBMPlexSansKR-Bold.ttf", "medium": "IBMPlexSansKR-Medium.ttf"},
    "en": {"line": "Your home AI, by voice", "powers": ["Executive", "Audit", "Judge"],
           "bold": "IBMPlexSans-Bold.ttf", "medium": "IBMPlexSans-Medium.ttf"},
}


def required_size(src: str, dst: str) -> None:
    """1320 × 2868 → 1206 × 2622. 높이에 맞춰 줄이면 가로가 1207 이라 오른쪽 1 픽셀을 자릅니다."""
    im = Image.open(src).convert("RGB").resize((1207, 2622), Image.LANCZOS)
    im.crop((0, 0, 1206, 2622)).save(dst, optimize=True)


def phone(src: str, height: int) -> Image.Image:
    """화면 사진을 휴대폰 모양(둥근 모서리 + 회색 테두리)으로"""
    im = Image.open(src).convert("RGB")
    w = round(im.width * height / im.height)
    im = im.resize((w, height), Image.LANCZOS)
    r = round(w * 0.13)
    mask = Image.new("L", (w, height), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, height - 1), radius=r, fill=255)
    out = Image.new("RGB", (w, height), "black")
    out.paste(im, (0, 0), mask)
    ImageDraw.Draw(out).rounded_rectangle((0, 0, w - 1, height - 1), radius=r, outline=LINE, width=10)
    return out, mask


def header(lang: str, screens: str, dst: str) -> None:
    t = WORDS[lang]
    img = Image.new("RGB", (W, H), "black")
    d = ImageDraw.Draw(img)
    cx = (SAFE[0] + SAFE[2]) // 2

    # 배경: 휴대폰 네 대 (안쪽 둘은 말하기·사건, 바깥 둘은 개요·통계)
    ph = 2400
    top = 1300 - ph // 2
    shots = [("01-overview", -2), ("05-talk-reply", -1), ("07-events", 1), ("08-stats", 2)]
    for name, k in shots:
        p, m = phone(os.path.join(screens, f"{lang}-{name}.png"), ph)
        gap = 120
        inner = (SAFE[2] - SAFE[0]) // 2 + gap + p.width // 2
        x = cx + (1 if k > 0 else -1) * (inner + (abs(k) - 1) * (p.width + gap)) - p.width // 2
        img.paste(p, (x, top), m)

    # 안전 영역: 바탕을 검정으로 비우고 얼굴, 한 줄, 세 권력
    d.rectangle(SAFE, fill="black")
    face = draw_face(620)
    img.paste(face, (cx - 310, SAFE[1] - 40))

    bold = ImageFont.truetype(os.path.join(FONTS, t["bold"]), 104)
    y = SAFE[1] + 600
    d.text((cx, y), t["line"], font=bold, fill=JUDGE, anchor="mt")

    med = ImageFont.truetype(os.path.join(FONTS, t["medium"]), 64)
    sq, gap_in, gap_out = 46, 22, 70
    parts = [(c, wd) for c, wd in zip((EXEC, AUDIT, JUDGE), t["powers"])]
    widths = [sq + gap_in + d.textlength(wd, font=med) for _, wd in parts]
    total = sum(widths) + gap_out * (len(parts) - 1)
    x = cx - total / 2
    y2 = SAFE[1] + 800
    for (c, wd), wpart in zip(parts, widths):
        d.rectangle((x, y2 + 10, x + sq, y2 + 10 + sq), fill=c)
        d.text((x + sq + gap_in, y2 + 33), wd, font=med, fill=JUDGE, anchor="lm")
        x += wpart + gap_out
    assert x - gap_out - (cx - total / 2) <= SAFE[2] - SAFE[0], "세 권력 줄이 안전 영역보다 넓음"
    assert d.textlength(t["line"], font=bold) <= SAFE[2] - SAFE[0], "한 줄 글이 안전 영역보다 넓음"
    img.save(dst, optimize=True)


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    screens = sys.argv[1]
    for lang in ("ko", "en"):
        folder = os.path.join(OUT, "iphone-6.3", lang)
        os.makedirs(folder, exist_ok=True)
        for i, name in enumerate(PICKS, 1):
            required_size(os.path.join(screens, f"{lang}-{name}.png"), os.path.join(folder, f"{i}-{name}.png"))
        os.makedirs(os.path.join(OUT, "header"), exist_ok=True)
        header(lang, screens, os.path.join(OUT, "header", f"{lang}.png"))
    print("media:", OUT)


if __name__ == "__main__":
    main()
