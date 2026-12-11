"""HTTPS 인증서 고르기. 맥미니판에서만 하는 일이 있습니다.

python.org 가 주는 맥용 파이썬은 인증서 묶음 없이 설치됩니다 ("Install Certificates.command" 를 따로 돌려야 생깁니다).
그 상태에서 파이썬이 직접 HTTPS 를 부르면 인증서 확인이 실패하고, 감사 B(다른 회사의 클라우드 모델)가 이유 없이
"닿지 않음"으로만 보입니다. 그래서 파이썬의 기본 위치에 인증서가 없을 때만 다른 곳의 인증서를 씁니다. 차례대로:

    1. truststore 꾸러미: 운영체제의 인증서 저장소(맥의 키체인)로 확인합니다. 행정이 쓰는 anthropic 꾸러미도 이것을 씁니다
    2. certifi 꾸러미의 묶음 (깔려 있으면)
    3. 맥이 가지고 있는 묶음 파일 /etc/ssl/cert.pem

기본 위치에 인증서가 있으면(라즈베리파이 OS, Homebrew 파이썬 등) 아무것도 바꾸지 않습니다. None 을 돌려주고,
부르는 쪽은 예전과 똑같이 부릅니다. 인증서 확인을 끄는 일은 어느 경우에도 없습니다.

실제 맥에서는 아직 돌려 보지 못했습니다 (docs/VERIFICATION.md section 14).
"""

from __future__ import annotations

import os
import ssl
from typing import Callable, Optional

SYSTEM_BUNDLES = ("/etc/ssl/cert.pem",)        # macOS 가 가지고 있는 인증서 묶음


def https_context(paths=None, listdir: Callable[[str], list] = os.listdir,
                  bundles: tuple = SYSTEM_BUNDLES) -> Optional[ssl.SSLContext]:
    """파이썬의 기본 인증서가 없을 때 쓸 SSLContext. 기본 인증서가 있거나 쓸 만한 것이 없으면 None."""
    paths = ssl.get_default_verify_paths() if paths is None else paths
    # cafile 과 capath 는 그 파일이나 폴더가 실제로 있을 때만 값이 있습니다
    if paths.cafile:
        return None
    if paths.capath:
        try:
            if listdir(paths.capath):
                return None
        except OSError:
            pass
    try:
        import truststore
        return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except Exception:                   # 꾸러미가 없거나 이 운영체제를 모를 때
        pass
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        pass
    for path in bundles:
        if os.path.isfile(path):
            try:
                return ssl.create_default_context(cafile=path)
            except (OSError, ssl.SSLError):
                pass
    return None                         # 기본 동작대로 둡니다. 확인에 실패하면 그 호출은 "닿지 않음"으로 기록됩니다
