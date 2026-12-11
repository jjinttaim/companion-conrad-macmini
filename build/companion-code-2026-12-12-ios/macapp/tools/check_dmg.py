"""만든 .dmg(ISO/HFS+ 겹친 이미지) 안의 HFS+ 카탈로그에서 실행 파일의 권한을 찾아 봅니다.

맥에서 열면 HFS+ 쪽이 쓰입니다. 실행 권한(x)이 빠지면 앱이 열리지 않으므로 만들 때마다 확인합니다.
카탈로그를 처음부터 끝까지 읽는 대신, 이름(UTF-16BE)으로 파일 기록을 찾아 BSD 권한 칸을 읽는 간단한 검사입니다.
사용: python3 check_dmg.py CompAnIon.dmg CompAnIon
"""
import struct
import sys


def find_modes(data: bytes, name: str) -> list[int]:
    key = struct.pack(">H", len(name)) + name.encode("utf-16-be")
    modes, start = [], 0
    while True:
        i = data.find(key, start)
        if i < 0:
            return modes
        start = i + 1
        rec = i + len(key)
        if rec + 44 > len(data):
            continue
        if struct.unpack_from(">H", data, rec)[0] != 2:          # 2 = 파일 기록
            continue
        modes.append(struct.unpack_from(">H", data, rec + 42)[0])   # 기록 종류 2, 깃발 2, 예비 4, 번호 4, 날짜 5개 20, 소유자 4, 그룹 4, 깃발 2 다음


def main(path: str, name: str) -> int:
    data = open(path, "rb").read()
    if b"H+" not in data[1024:1100] and data.find(b"Apple_HFS") < 0:
        print("no HFS+ volume found")
        return 1
    modes = find_modes(data, name)
    if not modes:
        print(f"no HFS+ file record named {name}")
        return 1
    for m in modes:
        print(f"{name}: mode {oct(m)} ({'executable' if m & 0o111 else 'NOT executable'})")
    return 0 if all(m & 0o111 for m in modes) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
