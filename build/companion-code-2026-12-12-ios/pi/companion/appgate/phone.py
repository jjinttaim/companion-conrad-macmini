"""iPhone 앱이 붙는 창구의 보안: HTTPS 인증서와 "연결 코드로 묶은" 첫 연결.

맥 앱은 같은 맥 안(127.0.0.1)에서 붙으므로 평문 HTTP 로도 됩니다. 폰은 집 와이파이를 건너오므로 다릅니다.

    1. 앱 서비스가 처음 켜질 때 자기 인증서(타원곡선 P-256, 스스로 서명)를 만들어 자기 폴더에 둡니다.
       공개 인증 기관이 없는 집 안 기기이므로, 폰은 "이 인증서 하나만" 믿습니다 (인증서 고정, pinning).
    2. 처음 연결할 때 폰은 서버가 내민 인증서의 SHA-256 값(F)을 재고, 연결 코드로 그 값에 서명해 보냅니다.
           proof = HMAC-SHA256(코드, "companion-pair-v1|client|F|nonce")
       서버는 자기 인증서의 값으로 같은 계산을 해 봅니다. 중간에서 가짜 인증서를 내민 기계가 있으면
       F 가 달라서 맞지 않습니다. 그 기계는 코드를 모르니 맞는 값을 만들어 낼 수도 없습니다.
    3. 맞으면 서버도 코드로 서명한 값을 돌려줍니다 (server_proof). 폰은 그것까지 맞아야 F 를 저장합니다.
       그 뒤로 폰은 F 가 같은 서버에만 말합니다.

이렇게 하면 QR 없이 코드를 손으로 쳐도 중간자 공격을 막습니다. 코드는 12자(약 60비트)라서 엿들은
proof 하나로 코드를 거꾸로 찾아내는 것도 현실적으로 불가능합니다. 틀린 시도는 맥 앱과 같이 1분에 5번까지만 받습니다.

세션 열쇠는 맥 앱과 같은 표(pairing.json)에 들어갑니다. 그래서 `app-code --new` 하나로 맥 앱과 폰을 모두 끊을 수 있습니다.
폰은 쿠키 대신 Authorization: Bearer 머리말로 열쇠를 보냅니다 (iOS 키체인에 보관).
"""

from __future__ import annotations

import datetime
import hashlib
import hmac
import ipaddress
import os
import re
import socket
from typing import Optional

from .pairing import normalize

PROOF_LABEL = "companion-pair-v1"
NONCE_RE = re.compile(r"[A-Za-z0-9_-]{16,64}")
PROOF_RE = re.compile(r"[0-9a-f]{64}")
CERT_NAME = "phone-cert.pem"
KEY_NAME = "phone-key.pem"
CERT_DAYS = 3650                  # 공개 인증 기관이 아니라 폰이 직접 고정하는 인증서라 길게 둡니다


def proof(code: str, fingerprint: str, nonce: str, side: str) -> str:
    """연결 코드로 (인증서 값, nonce) 에 서명한 값. side 는 client 또는 server."""
    msg = f"{PROOF_LABEL}|{side}|{fingerprint.lower()}|{nonce}".encode("utf-8")
    return hmac.new(normalize(code).encode("utf-8"), msg, hashlib.sha256).hexdigest()


def fingerprint_of_pem(pem: bytes) -> str:
    """PEM 인증서의 SHA-256 값 (DER 기준, 소문자 16진수). 폰이 SecCertificateCopyData 로 재는 값과 같습니다."""
    import ssl

    der = ssl.PEM_cert_to_DER_cert(pem.decode("ascii"))
    return hashlib.sha256(der).hexdigest()


def ensure_cert(directory: str) -> tuple[str, str, str]:
    """(인증서 파일, 열쇠 파일, 인증서 값). 없으면 만듭니다. 열쇠 파일은 이 서비스만 읽게(0600) 둡니다."""
    os.makedirs(directory, exist_ok=True)
    try:
        os.chmod(directory, 0o700)
    except OSError:
        pass
    cert_path, key_path = os.path.join(directory, CERT_NAME), os.path.join(directory, KEY_NAME)
    if not (os.path.isfile(cert_path) and os.path.isfile(key_path)):
        cert_pem, key_pem = make_cert()
        fd = os.open(key_path + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(key_pem)
        os.replace(key_path + ".tmp", key_path)
        with open(cert_path + ".tmp", "wb") as f:
            f.write(cert_pem)
        os.replace(cert_path + ".tmp", cert_path)
    with open(cert_path, "rb") as f:
        fp = fingerprint_of_pem(f.read())
    return cert_path, key_path, fp


def make_cert(common_name: str = "CompAnIon") -> tuple[bytes, bytes]:
    """스스로 서명한 P-256 인증서와 열쇠 (PEM). cryptography 꾸러미가 필요합니다 (requirements.txt)."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, common_name),
                      x509.NameAttribute(NameOID.ORGANIZATION_NAME, "CompAnIon home")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder()
            .subject_name(name).issuer_name(name)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=CERT_DAYS))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.ExtendedKeyUsage([x509.oid.ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .sign(key, hashes.SHA256()))
    return (cert.public_bytes(serialization.Encoding.PEM),
            key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                              serialization.NoEncryption()))


def valid_nonce(nonce) -> bool:
    return isinstance(nonce, str) and NONCE_RE.fullmatch(nonce) is not None


def valid_proof(value) -> bool:
    return isinstance(value, str) and PROOF_RE.fullmatch(value) is not None


def bearer(header: Optional[str]) -> Optional[str]:
    """Authorization 머리말에서 세션 열쇠를 꺼냅니다."""
    if not header:
        return None
    scheme, _, token = header.strip().partition(" ")
    if scheme.lower() != "bearer":
        return None
    token = token.strip()
    return token or None


# ---------------------------------------------------------------------------
# QR 에 넣을 연결 정보
# ---------------------------------------------------------------------------

def local_addresses() -> list[str]:
    """이 컴퓨터의 IPv4 주소들 (되돌이 주소와 링크 로컬 주소는 뺌). 데모에서 같은 와이파이의 폰이 쓸 주소입니다."""
    found: list[str] = []
    try:
        infos = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
        found += [i[4][0] for i in infos]
    except OSError:
        pass
    # 바깥으로 나가는 길의 주소 (실제로 보내지는 않습니다: UDP connect 는 길만 고릅니다)
    for probe in ("192.168.0.1", "10.0.0.1"):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect((probe, 9))
            found.append(s.getsockname()[0])
        except OSError:
            pass
        finally:
            s.close()
    out: list[str] = []
    for a in found:
        try:
            ip = ipaddress.ip_address(a)
        except ValueError:
            continue
        if ip.is_loopback or ip.is_link_local or ip.is_unspecified or a in out:
            continue
        out.append(a)
    return out


def pair_link(code: str, addresses: list[str], port: int, name: str = "CompAnIon") -> str:
    """폰 카메라로 찍을 연결 주소. companion://pair?v=1&c=코드&a=주소:포트,주소:포트&n=이름"""
    from urllib.parse import quote

    hosts = ",".join(f"{a}:{port}" if ":" not in a else a for a in addresses)
    return f"companion://pair?v=1&c={normalize(code)}&a={quote(hosts, safe=':,.')}&n={quote(name)}"


def print_qr(text: str, out=print) -> bool:
    """터미널에 QR 을 그립니다. qrcode 꾸러미가 없으면 False (글자 주소만 보여 주면 됩니다)."""
    try:
        import qrcode
    except ImportError:
        return False
    import io

    qr = qrcode.QRCode(border=2, error_correction=qrcode.constants.ERROR_CORRECT_M)
    qr.add_data(text)
    qr.make(fit=True)
    buf = io.StringIO()
    qr.print_ascii(out=buf, invert=True)
    out(buf.getvalue().rstrip("\n"))
    return True
