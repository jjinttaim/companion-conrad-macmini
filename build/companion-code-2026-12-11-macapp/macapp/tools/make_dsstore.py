"""설치 디스크 이미지(.dmg)의 Finder 창 설정(.DS_Store)을 리눅스에서 만듭니다.

맥의 dmgbuild 가 하는 일과 같습니다: 창 크기와 위치, 도구 막대와 옆 막대 숨기기, 아이콘 크기, 아이콘 자리,
배경 그림. 배경 그림은 별칭(alias)으로 가리키는데, 별칭에는 그 파일의 HFS+ 번호(CNID)가 들어갑니다.
그래서 build.sh 가 이미지를 두 번 만듭니다.
  1. 빈 .DS_Store 를 넣고 한 번 만든다 (이름이 같으니 파일 번호도 같게 나옴)
  2. 이 스크립트가 그 이미지의 HFS+ 목록에서 .background.tiff 의 번호와 날짜, 볼륨 날짜를 읽어 진짜 .DS_Store 를 씀
  3. 다시 만든 뒤 --verify 로 번호가 그대로인지 확인
번호가 어긋나도 Finder 는 볼륨 이름과 경로(/.background.tiff)로 다시 찾습니다(Firefox 의 dmg 가 그렇게 씀).

필요한 것: ds_store, mac_alias (pip install ds_store mac_alias)
    python3 make_dsstore.py IMAGE.dmg STAGE/.DS_Store [--volume CompAnIon]
    python3 make_dsstore.py --verify IMAGE.dmg STAGE/.DS_Store
    python3 make_dsstore.py --mounted MOUNT_POINT MOUNT_POINT/.DS_Store     # 맥(build.sh 의 hdiutil 길): 붙인 볼륨에서 직접
아이콘 자리는 make_dmg_background.py 의 APP_AT, APPS_AT 과 같아야 합니다(그 파일에서 읽음).
"""

from __future__ import annotations

import argparse
import datetime
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from make_dmg_background import APP_AT, APPS_AT, H, ICON, PAD, W  # noqa: E402

BACKGROUND = ".background.tiff"
APP = "CompAnIon.app"
LINK = "Applications"
MAC_EPOCH = datetime.datetime(1904, 1, 1, tzinfo=datetime.timezone.utc)   # mac_alias 와 같은 기준(UTC)


def hfs_partition(data: bytes) -> int:
    """Apple 파티션 표(APM)에서 Apple_HFS 의 시작 바이트. 표가 없으면 0 (HFS+ 만 있는 이미지)."""
    if data[1024:1026] == b"H+":
        return 0
    for bs in (2048, 512):
        for i in range(1, 64):
            e = data[i * bs:(i + 1) * bs]
            if e[:2] != b"PM":
                break
            start = struct.unpack_from(">I", e, 8)[0]
            if e[48:80].split(b"\0")[0] == b"Apple_HFS":
                return start * bs
    raise SystemExit("no HFS+ volume in the image")


def volume_info(data: bytes, base: int) -> dict:
    vh = data[base + 1024: base + 1536]
    if vh[:2] != b"H+":
        raise SystemExit("HFS+ volume header not found")
    return {"created": struct.unpack_from(">I", vh, 16)[0], "block": struct.unpack_from(">I", vh, 40)[0],
            "finder": struct.unpack_from(">8I", vh, 80)}


def file_record(data: bytes, base: int, parent: int, name: str) -> tuple[int, int]:
    """카탈로그에서 (부모 번호, 이름) 열쇠의 파일 기록을 찾아 (CNID, 만든 날짜) 를 돌려줍니다."""
    key = struct.pack(">IH", parent, len(name)) + name.encode("utf-16-be")
    start, found = base, []
    while True:
        i = data.find(key, start)
        if i < 0:
            break
        start = i + 1
        klen = struct.unpack_from(">H", data, i - 2)[0]
        if klen != 6 + 2 * len(name):              # 열쇠 길이 = 부모 4 + 이름 길이 2 + 이름
            continue
        rec = i + len(key)
        if struct.unpack_from(">h", data, rec)[0] != 2:     # 2 = 파일 기록
            continue
        cnid, created = struct.unpack_from(">II", data, rec + 8)
        found.append((cnid, created))
    if len(set(found)) != 1:
        raise SystemExit(f"expected one HFS+ file record for {name}, found {len(found)}")
    return found[0]


def make_alias(volume: str, vol_created: int, cnid: int, file_created: int) -> bytes:
    from mac_alias import ALIAS_FIXED_DISK, ALIAS_KIND_FILE, Alias, TargetInfo, VolumeInfo
    vname = volume.encode("utf-8")
    a = Alias()
    a.volume = VolumeInfo(vname, MAC_EPOCH + datetime.timedelta(seconds=vol_created), b"H+", ALIAS_FIXED_DISK, 0, b"\0\0")
    a.volume.posix_path = b"/Volumes/" + vname
    a.target = TargetInfo(ALIAS_KIND_FILE, BACKGROUND.encode(), 2, cnid,           # 2 = HFS+ 뿌리 폴더 번호
                          MAC_EPOCH + datetime.timedelta(seconds=file_created), b"\0\0\0\0", b"\0\0\0\0")
    a.target.folder_name = vname
    a.target.posix_path = b"/" + BACKGROUND.encode()
    a.target.carbon_path = vname + b":" + BACKGROUND.encode()
    a.target.cnid_path = []
    return a.to_bytes()


def write_dsstore(path: str, alias: bytes) -> None:
    from ds_store import DSStore
    if os.path.exists(path):
        os.unlink(path)
    # 창 높이는 그림 높이(H + PAD). 제목 막대가 그 안에 들어가는 macOS 에서는 아래 여유 PAD 만큼이 가려집니다
    bwsp = {
        "ShowStatusBar": False, "WindowBounds": f"{{{{160, 120}}, {{{W}, {H + PAD}}}}}",
        "ContainerShowSidebar": False, "PreviewPaneVisibility": False, "SidebarWidth": 0,
        "ShowTabView": False, "ShowToolbar": False, "ShowPathbar": False, "ShowSidebar": False,
    }
    icvp = {
        "viewOptionsVersion": 1, "backgroundType": 2, "backgroundImageAlias": alias,
        "backgroundColorRed": 0.0, "backgroundColorGreen": 0.0, "backgroundColorBlue": 0.0,
        "gridOffsetX": 0.0, "gridOffsetY": 0.0, "gridSpacing": 100.0, "arrangeBy": "none",
        "showIconPreview": False, "showItemInfo": False, "labelOnBottom": True,
        "textSize": 12.0, "iconSize": float(ICON), "scrollPositionX": 0.0, "scrollPositionY": 0.0,
    }
    with DSStore.open(path, "w+") as d:
        d["."]["vSrn"] = ("long", 1)
        d["."]["bwsp"] = bwsp
        d["."]["icvp"] = icvp
        d["."]["icvl"] = (b"type", b"icnv")
        d[APP]["Iloc"] = APP_AT
        d[LINK]["Iloc"] = APPS_AT


def read_dsstore(path: str) -> dict:
    from ds_store import DSStore
    from mac_alias import Alias
    with DSStore.open(path, "r") as d:
        icvp = d["."]["icvp"]
        alias = Alias.from_bytes(icvp["backgroundImageAlias"])
        return {"cnid": alias.target.cnid, "volume": alias.volume.name, "path": alias.target.posix_path,
                "bounds": d["."]["bwsp"]["WindowBounds"], "app": tuple(d[APP]["Iloc"]), "link": tuple(d[LINK]["Iloc"]),
                "icon": icvp["iconSize"]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("image")
    ap.add_argument("dsstore")
    ap.add_argument("--volume", default="CompAnIon")
    ap.add_argument("--verify", action="store_true", help="check that the .DS_Store points at the background in this image")
    ap.add_argument("--mounted", action="store_true", help="on a Mac: IMAGE is the mount point of the read-write image")
    a = ap.parse_args(argv)
    if a.mounted:                                         # 맥: 붙어 있는 볼륨의 파일에서 별칭을 바로 만듦
        from mac_alias import Alias
        write_dsstore(a.dsstore, Alias.for_file(os.path.join(a.image, BACKGROUND)).to_bytes())
        print(".DS_Store written on the mounted volume")
        return 0
    data = open(a.image, "rb").read()
    base = hfs_partition(data)
    vol = volume_info(data, base)
    cnid, created = file_record(data, base, 2, BACKGROUND)
    if a.verify:
        got = read_dsstore(a.dsstore)
        file_record(data, base, 2, ".DS_Store")           # 이미지 안에 들어갔는지
        as_text = lambda v: v.decode("utf-8") if isinstance(v, bytes) else v       # mac_alias 는 읽을 때 글로 돌려줌
        ok = got["cnid"] == cnid and as_text(got["volume"]) == a.volume and as_text(got["path"]) == "/" + BACKGROUND
        print(f".DS_Store: background {BACKGROUND} cnid {got['cnid']} (image {cnid}), window {got['bounds']}, "
              f"icons {got['app']} {got['link']} size {got['icon']:.0f}: {'ok' if ok else 'MISMATCH'}")
        return 0 if ok else 1
    write_dsstore(a.dsstore, make_alias(a.volume, vol["created"], cnid, created))
    print(f".DS_Store written: background cnid {cnid}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
