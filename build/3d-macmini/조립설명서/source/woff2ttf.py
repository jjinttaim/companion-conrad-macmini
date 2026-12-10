"""설명서에 쓰는 글꼴 준비: 받은 woff 파일을 ttf 로 풀어 놓는다 (fontTools).

    python3 woff2ttf.py <글꼴을 둘 폴더> <woff 파일...>

IBM Plex 는 OFL 1.1 라이선스다. 글꼴 파일은 이 폴더에 넣어 두지 않았다 (README 의 "글꼴")."""
import sys, os
from fontTools.ttLib import TTFont

out = sys.argv[1]
os.makedirs(out, exist_ok=True)
for p in sys.argv[2:]:
    f = TTFont(p)
    f.flavor = None                                   # woff 포장만 벗긴다. 글자 모양과 이름은 그대로
    name = os.path.splitext(os.path.basename(p))[0] + ".ttf"
    f.save(os.path.join(out, name))
    cm = f.getBestCmap()
    print(name, "glyphs", len(f.getGlyphOrder()), "한글", 0xAC00 in cm, "×", 0xD7 in cm, "Ω", 0x3A9 in cm or 0x2126 in cm)
