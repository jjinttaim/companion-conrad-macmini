"""두 Mach-O 실행 파일(arm64, x86_64)을 한 파일(universal)로 묶습니다. lipo -create 와 같은 일.

리눅스에서 lipo 없이 만들려고 따로 둔 작은 도구입니다. 조각은 16 KiB 경계에 놓습니다.
사용: python3 fatmacho.py <나갈 파일> <조각1> <조각2> ...
"""
import struct
import sys

ALIGN_LOG2 = 14


def slice_info(data: bytes) -> tuple[int, int]:
    magic, cputype, cpusub = struct.unpack_from("<III", data, 0)
    if magic != 0xFEEDFACF:
        raise SystemExit("not a 64-bit Mach-O file")
    return cputype, cpusub


def main(out: str, parts: list[str]) -> None:
    blobs = [open(p, "rb").read() for p in parts]
    infos = [slice_info(b) for b in blobs]
    if len({i[0] for i in infos}) != len(infos):
        raise SystemExit("two slices have the same CPU type")
    align = 1 << ALIGN_LOG2
    header = struct.pack(">II", 0xCAFEBABE, len(blobs))
    offset = align
    entries, body = b"", b""
    for blob, (cputype, cpusub) in zip(blobs, infos):
        entries += struct.pack(">IIIII", cputype, cpusub, offset, len(blob), ALIGN_LOG2)
        pad = offset - (align + len(body))
        body += b"\0" * pad + blob
        offset = (offset + len(blob) + align - 1) // align * align
    head = header + entries
    with open(out, "wb") as f:
        f.write(head + b"\0" * (align - len(head)) + body)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
