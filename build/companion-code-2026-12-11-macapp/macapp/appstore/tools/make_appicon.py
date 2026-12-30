"""맥 앱 아이콘 묶음(CompAnIonMac/Assets.xcassets/AppIcon.appiconset)을 만듭니다. 그림은 dmg 판과 같은 것 (macapp/tools/make_icon.py).

    pip install pillow && python tools/make_appicon.py
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "..", "tools")))
from make_icon import draw  # noqa: E402

ASSETS = os.path.normpath(os.path.join(HERE, "..", "CompAnIonMac", "Assets.xcassets"))
OUT = os.path.join(ASSETS, "AppIcon.appiconset")
INFO = {"author": "xcode", "version": 1}


def main() -> None:
    os.makedirs(OUT, exist_ok=True)
    images = []
    for pt in (16, 32, 128, 256, 512):
        for scale in (1, 2):
            px = pt * scale
            name = f"icon_{px}.png"
            path = os.path.join(OUT, name)
            draw(px).save(path)
            images.append({"filename": name, "idiom": "mac", "scale": f"{scale}x", "size": f"{pt}x{pt}"})
    for folder, body in ((ASSETS, {"info": INFO}), (OUT, {"images": images, "info": INFO})):
        with open(os.path.join(folder, "Contents.json"), "w", encoding="utf-8") as f:
            json.dump(body, f, indent=2)
            f.write("\n")
    print("AppIcon:", len(images), "entries")


if __name__ == "__main__":
    main()
