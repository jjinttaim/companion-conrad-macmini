"""운영체제마다 다른 "사람에게 보여 주는 한 줄" (명령 이름, 사용자 이름).

프로그램의 동작은 여기서 정하지 않습니다. 안내 글에 들어가는 명령과 이름만 고릅니다.
라즈베리파이판(리눅스)의 글은 예전 그대로이고, 맥에서 돌 때만 맥미니판의 명령으로 바뀝니다.

    리눅스 (Pi)                                   맥 (맥미니판)
    deploy/setup_pi.sh                            deploy/macos/setup_mac.sh
    companion-exec 같은 사용자 (Linux user)       _companion_exec 같은 숨은 사용자 (macOS user)
    sudo systemctl stop companion.target          sudo bash /opt/companion/deploy/macos/companionctl.sh stop
    deploy/audit_experiment.sh                    deploy/macos/audit_experiment_mac.sh
    the Pi's connection records                   the IoT router's connection records
"""

from __future__ import annotations

import sys
from typing import Optional

ROLES = ("hub", "exec", "audit", "screen", "app")


def is_mac(platform: Optional[str] = None) -> bool:
    return (sys.platform if platform is None else platform) == "darwin"


def setup_script(platform: Optional[str] = None) -> str:
    return "deploy/macos/setup_mac.sh" if is_mac(platform) else "deploy/setup_pi.sh"


def role_user(role: str, platform: Optional[str] = None) -> str:
    """그 역할의 프로세스를 돌리는 운영체제 사용자 이름."""
    return f"_companion_{role}" if is_mac(platform) else f"companion-{role}"


def stop_all(platform: Optional[str] = None) -> str:
    """CompAnIon 프로세스를 모두 끄는 명령."""
    if is_mac(platform):
        return "sudo bash /opt/companion/deploy/macos/companionctl.sh stop"
    return "sudo systemctl stop companion.target"


def audit_experiment(platform: Optional[str] = None) -> str:
    """감사를 실험용 옵션과 함께 다시 켜는 스크립트."""
    if is_mac(platform):
        return "sudo bash /opt/companion/deploy/macos/audit_experiment_mac.sh"
    return "sudo bash /opt/companion/deploy/audit_experiment.sh"


def os_name(platform: Optional[str] = None) -> str:
    """"Linux user", "macOS user" 처럼 사용자를 부를 때 앞에 붙는 말."""
    return "macOS" if is_mac(platform) else "Linux"


def brain(platform: Optional[str] = None) -> str:
    """메인 브레인이 도는 컴퓨터를 부르는 말."""
    return "Mac mini" if is_mac(platform) else "Pi"


def records_owner(platform: Optional[str] = None) -> str:
    """연결 기록이 쌓이는 곳을 부르는 말: Pi 판은 Pi 자신, 맥미니판은 IoT 공유기."""
    return "IoT router" if is_mac(platform) else "Pi"
