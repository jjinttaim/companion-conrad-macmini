"""판사 칩 사건 기록의 서명 확인.

판사 칩(서명을 켠 빌드)은 사건마다 서명 한 줄을 덧붙입니다.

    EVENT,<ms>,<기기>,<사건>
    SIG,<부팅 횟수>,<순번>,<서명 r||s 128자>

    서명 대상 = SHA256( 부팅 횟수(4바이트) || 순번(4바이트) || 바로 앞 기록의 해시(32바이트) || EVENT 줄 )

앞 기록의 해시가 다음 기록에 들어가는 사슬이라, Pi 가 장악돼 기록을 고치거나 중간을 빼거나
순서를 바꾸면 여기서 드러납니다. 개인키는 판사 칩(ATECC608 또는 칩 안의 암호화된 저장소) 밖으로
나오지 않으므로 Pi 는 가짜 서명을 만들 수 없습니다.

할 수 없는 것도 적어 둡니다: 기록의 맨 뒤를 잘라 내거나 부팅 한 번의 기록을 통째로 지우는 것은
서명만으로는 못 막습니다. 부팅 횟수가 건너뛰면 "빠진 부팅이 있다"는 것까지는 알 수 있습니다.

공개키는 처음 설치할 때 판사 칩이 알려 준 값(PUBKEY 줄)을 사람이 따로 적어 두고, 그 값으로 확인합니다.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Iterable, Optional

try:        # cryptography 가 없으면 사슬 계산만 하고 서명은 "확인 못 함"으로 둔다
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import Prehashed, encode_dss_signature
    HAVE_CRYPTO = True
except ImportError:      # pragma: no cover
    HAVE_CRYPTO = False


def load_pubkey(hex_xy: str):
    """PUBKEY 줄의 128자(16진수, X 32바이트 + Y 32바이트)를 공개키로."""
    raw = bytes.fromhex(hex_xy.strip())
    if len(raw) != 64:
        raise ValueError("the public key must be 64 bytes (128 hex characters)")
    if not HAVE_CRYPTO:
        raise RuntimeError("Checking signatures needs: pip install cryptography")
    return ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), b"\x04" + raw)


def chain_digest(boot_count: int, seq: int, prev: bytes, event_line: str) -> bytes:
    head = boot_count.to_bytes(4, "big") + seq.to_bytes(4, "big")
    return hashlib.sha256(head + prev + event_line.encode("utf-8")).digest()


@dataclass
class Report:
    signed_ok: int = 0
    unsigned_events: int = 0
    problems: list = field(default_factory=list)       # (줄 번호, 코드, 줄)
    boots: list = field(default_factory=list)          # 본 부팅 횟수들

    @property
    def ok(self) -> bool:
        return not self.problems

    def summary(self) -> str:
        return (f"signed_ok={self.signed_ok} unsigned={self.unsigned_events} "
                f"problems={len(self.problems)} boots={self.boots}")


class ChainVerifier:
    """판사 칩이 보낸 줄을 순서대로 넣으면 서명 줄마다 결과를 돌려줍니다."""

    def __init__(self, pubkey_hex: Optional[str] = None):
        self.pubkey = load_pubkey(pubkey_hex) if pubkey_hex else None
        self._prev = bytes(32)
        self._boot: Optional[int] = None
        self._seq = 0
        self._last_event: Optional[str] = None
        self.report = Report()
        self._n = 0

    def _problem(self, code: str, line: str) -> str:
        self.report.problems.append((self._n, code, line))
        return code

    def feed(self, line: str) -> Optional[str]:
        """한 줄을 넣습니다. SIG 줄이면 "ok" 또는 문제 코드를, 그 밖에는 None 을 돌려줍니다."""
        self._n += 1
        line = line.rstrip("\r\n")
        if line.startswith("EVENT,"):
            if self._last_event is not None:
                self.report.unsigned_events += 1         # 앞 사건에 서명이 안 붙었다
            self._last_event = line
            return None
        if line.startswith("SIGERR,"):
            self._last_event = None
            return self._problem("sign_failed_on_chip", line)
        if not line.startswith("SIG,"):
            return None
        parts = line.split(",")
        try:
            boot, seq, sig = int(parts[1]), int(parts[2]), bytes.fromhex(parts[3])
        except (IndexError, ValueError):
            return self._problem("bad_sig_line", line)
        if self._last_event is None:
            return self._problem("signature_without_event", line)
        event, self._last_event = self._last_event, None
        if boot != self._boot:
            if self._boot is not None and boot != self._boot + 1:
                self._problem("boot_count_jump", line)   # 빠진 부팅이 있거나 되감겼다
            self._boot, self._seq, self._prev = boot, 0, bytes(32)
            self.report.boots.append(boot)
        if seq != self._seq + 1:
            # 중간 기록이 빠졌다. 사슬이 끊겼으므로 이 줄부터는 이어서 확인할 수 없다
            self._seq = seq
            self._prev = chain_digest(boot, seq, self._prev, event)
            return self._problem("missing_records", line)
        digest = chain_digest(boot, seq, self._prev, event)
        self._seq, self._prev = seq, digest
        if self.pubkey is None:
            return self._problem("no_public_key", line)
        if len(sig) != 64:
            return self._problem("bad_sig_line", line)
        der = encode_dss_signature(int.from_bytes(sig[:32], "big"), int.from_bytes(sig[32:], "big"))
        try:
            self.pubkey.verify(der, digest, ec.ECDSA(Prehashed(hashes.SHA256())))
        except InvalidSignature:
            return self._problem("bad_signature", line)
        self.report.signed_ok += 1
        return "ok"


def verify_lines(lines: Iterable[str], pubkey_hex: str) -> Report:
    """기록 전체를 확인합니다. 각 줄 앞에 "시각 " 이 붙은 저장 형식(caselog)도 받습니다."""
    v = ChainVerifier(pubkey_hex)
    for line in lines:
        line = line.rstrip("\r\n")
        head, sep, rest = line.partition(" ")
        if sep and head.replace(".", "", 1).isdigit():
            line = rest
        v.feed(line)
    if v._last_event is not None:
        v.report.unsigned_events += 1
    return v.report
