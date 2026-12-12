#!/usr/bin/env python3
"""config.example.yaml 을 맥미니 설치용 설정으로 바꿉니다 (setup_mac.sh 가 부릅니다).

    python3 deploy/macos/make_mac_config.py pi/config.example.yaml /etc/companion/config.yaml --operator teamuser

바꾸는 것은 열한 줄입니다. 기기 목록, 채널 같은 나머지는 팀이 직접 고칩니다.

    judge.port             auto                               (맥은 꽂는 구멍에 따라 포트 이름이 바뀝니다)
    data_dir               /var/lib/companion/hub             (허브만 쓸 수 있는 폴더)
    bus.socket             /var/lib/companion/run/bus.sock    (맥에는 /run 이 없습니다. 이 폴더는 허브만 씁니다)
    bus.users              역할마다 다른 숨은 사용자           (_companion_exec 등)
    audit.model_path       /var/lib/companion/audit/...       (감사만 쓸 수 있는 폴더)
    network.source         router                             (통신 기록을 IoT 공유기에서 읽습니다)
    network.home_net       IoT 망 + 맥미니 자신의 주소         (맥미니와 기기 사이의 통신은 "집 안"으로 셉니다)
    network.baseline_path  /var/lib/companion/audit/...
    app.data_dir           /var/lib/companion/app             (맥 앱 창구만 쓸 수 있는 폴더: 대화 기록, 연결 코드)
    executive.key_file     /var/lib/companion/exec/...        (앱의 "AI 연결"로 받은 OpenRouter 키: 행정만 읽고 씀)
    phone.enabled          true                               (iPhone 앱 창구를 켭니다. 집 와이파이에서 닿으려면 router_ctl.sh phone-port on)
    speech.model_dir       /var/lib/companion/voice/supertonic-3 (대답 목소리 모델: root 가 companionctl.sh voice-model 로 받고, 앱 창구는 읽기만)

라즈베리파이판의 make_pi_config.py 와 같은 방식입니다: 주석을 지우지 않으려고 YAML 로 읽어 다시 쓰지 않고,
정확히 그 줄만 찾아 바꿉니다. 줄을 못 찾으면 멈춥니다.
"""

from __future__ import annotations

import argparse
import ipaddress
import re
import sys

STATE = "/var/lib/companion"
SOCKET = STATE + "/run/bus.sock"
USERS = {"exec": "_companion_exec", "audit": "_companion_audit", "screen": "_companion_screen", "app": "_companion_app"}
IOT_NET = "192.168.50.0/24"
BRAIN_IP = "192.168.8.2"


def _users_line(operator: str) -> str:
    pairs = [f"{role}: {user}" for role, user in USERS.items()]
    if operator:
        pairs.append(f"tool: {operator}")
    return "  users: {" + ", ".join(pairs) + "}"


def convert(text: str, operator: str = "", brain_ip: str = BRAIN_IP, iot_net: str = IOT_NET) -> str:
    """예시 설정의 글자를 맥미니 설치용으로 바꿔 돌려줍니다. 바꿀 줄을 정확히 한 번씩 찾지 못하면 ValueError."""
    # 맥의 짧은 사용자 이름에는 대문자와 점이 들어갈 수 있습니다
    if operator and not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]{0,31}", operator):
        raise ValueError(f"not a macOS short user name: {operator!r}")
    try:
        brain = ipaddress.ip_address(brain_ip)
        net = ipaddress.ip_network(iot_net, strict=True)
    except ValueError as e:
        raise ValueError(f"not an address: {e}") from None
    if brain in net:
        raise ValueError(f"the Mac mini's address {brain} must not be inside the IoT network {net}: traffic between "
                         "the Mac mini and the devices has to pass through the router to be counted")
    home = f"{net},{brain}/{brain.max_prefixlen}"
    edits = [
        (r"^  port: /dev/ttyACM0(\s+#.*)?$", "  port: auto"),
        (r"^data_dir: data(\s+#.*)?$", f"data_dir: {STATE}/hub"),
        (r"^  socket: /tmp/companion/bus\.sock\s*$", f"  socket: {SOCKET}"),
        (r"^  users: \{\}\s*$", _users_line(operator)),
        (r"^  model_path: models/number_auditor\.npz(\s+#.*)?$", f"  model_path: {STATE}/audit/number_auditor.npz"),
        (r"^  source: local\s*$", "  source: router"),
        (r"^  home_net: 192\.168\.50\.0/24(\s+#.*)?$", f'  home_net: "{home}"'),
        (r"^  baseline_path: data/baseline\.json\s*$", f"  baseline_path: {STATE}/audit/baseline.json"),
        (r"^  data_dir: data/app(\s+#.*)?$", f"  data_dir: {STATE}/app"),
        (r"^  key_file: data/exec/openrouter\.key(\s+#.*)?$", f"  key_file: {STATE}/exec/openrouter.key"),
        (r"^  enabled: false(\s+# iPhone app gateway.*)$", r"  enabled: true\1"),
        (r'^  model_dir: ""(\s+#.*)?$', f"  model_dir: {STATE}/voice/supertonic-3"),
    ]
    for pattern, replacement in edits:
        text, n = re.subn(pattern, replacement, text, flags=re.M)
        if n != 1:
            raise ValueError(f"the line to replace was found {n} times (must be once): {pattern}\n"
                             "If config.example.yaml has changed, update the table in this file as well.")
    return text


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="turn the example config into one for a Mac mini install")
    ap.add_argument("src", help="pi/config.example.yaml")
    ap.add_argument("dst", help="where to write (e.g. /etc/companion/config.yaml). - prints to the screen")
    ap.add_argument("--operator", default="", help="macOS short user name of the person who will use say, monitor and the experiment runner")
    ap.add_argument("--brain-ip", default=BRAIN_IP, help=f"the Mac mini's address on the router's LAN (default {BRAIN_IP})")
    ap.add_argument("--iot-net", default=IOT_NET, help=f"the IoT Wi-Fi address range (default {IOT_NET})")
    args = ap.parse_args(argv)
    with open(args.src, "r", encoding="utf-8") as f:
        text = f.read()
    try:
        out = convert(text, args.operator, args.brain_ip, args.iot_net)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1
    if args.dst == "-":
        sys.stdout.write(out)
    else:
        with open(args.dst, "x", encoding="utf-8") as f:      # 이미 있으면 덮어쓰지 않고 멈춘다
            f.write(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
