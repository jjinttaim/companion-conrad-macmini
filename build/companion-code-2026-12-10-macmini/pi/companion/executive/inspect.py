"""설치 점검(기본): 팀이 놓치기 쉬운 설정을 한 번에 확인합니다.

보는 것
- 판사 칩: 연결됐는지, 학습 모드인지, 채널과 기기 목록이 설정과 같은지
- 카메라 계정 비밀번호가 약한지 (팀이 환경 변수로 알려 준 비밀번호의 "강도"만 봅니다)
- 설정: 카메라에 릴레이가 빠졌는지, MAC 이 예시 값 그대로인지, 토큰이 빠졌는지
- 감사: 연습용 모델인지, 통신량 세기가 꺼져 있는지
- (Pi 에서만) 설정에 적힌 우리 기기에 위험한 포트가 열려 있는지

하지 않는 것: 비밀번호를 추측해서 로그인해 보기, 설정에 없는 기기나 집 밖 주소 훑기.
점검 대상은 config.yaml 의 devices 에 MAC 을 적어 둔 팀 소유 기기뿐입니다.
"""

from __future__ import annotations

import ipaddress
import os
import socket
from typing import Callable, Optional

from ..config import Config
from ..model import DeviceKind

# 흔해서 가장 먼저 뚫리는 비밀번호의 작은 목록 (강도 확인용)
_COMMON = {"12345678", "123456789", "1234567890", "password", "password1", "admin123", "admin1234",
           "qwerty123", "11111111", "00000000", "abcd1234", "iloveyou", "camera123", "tapo1234"}
# (포트, 코드, 심각도). 열려 있으면 알릴 것들
PORTS = ((23, "open_telnet", "high"), (21, "open_ftp", "medium"), (2323, "open_telnet", "high"),
         (554, "rtsp_enabled", "info"), (80, "open_http", "info"))


def password_problem(pw: str, names: tuple[str, ...] = ()) -> Optional[str]:
    """약한 비밀번호면 이유 코드, 괜찮으면 None."""
    low = pw.lower()
    if len(pw) < 10:
        return "too_short"
    if low in _COMMON or pw.isdigit() or len(set(pw)) <= 3:
        return "too_common"
    if any(n and n.lower() in low for n in names):
        return "contains_device_name"
    classes = sum(bool(x) for x in (any(c.islower() for c in pw), any(c.isupper() for c in pw),
                                    any(c.isdigit() for c in pw), any(not c.isalnum() for c in pw)))
    if classes < 2:
        return "one_kind_of_character"
    return None


def port_open(ip: str, port: int, timeout: float = 0.5) -> bool:
    try:
        with socket.create_connection((ip, port), timeout=timeout):
            return True
    except OSError:
        return False


def inspect_setup(cfg: Config, snapshot: Optional[dict], env: Optional[dict] = None,
                  neigh: Optional[Callable[[], dict]] = None,
                  probe: Optional[Callable[[str, int], bool]] = None) -> list[dict]:
    """점검 결과 목록. 각 항목은 {"code", "severity", "device"} 이고 전부 정해진 낱말입니다.

    neigh: {IP: MAC} 표를 주는 함수 (Pi 에서는 `ip neigh`). 주면 우리 기기의 포트도 봅니다.
    probe: (IP, 포트) → 열렸는가. 기본은 TCP 연결을 한 번 시도해 보는 것.
    """
    env = os.environ if env is None else env
    out: list[dict] = []

    def add(code: str, severity: str, device: str = "") -> None:
        out.append({"code": code, "severity": severity, "device": device})

    snap = snapshot or {}
    judge = snap.get("judge", {})
    if cfg.protection != "separation":
        add("protection_not_separation", "high")
    if not snap:
        add("no_status_yet", "info")
    else:
        if not judge.get("connected") or "judge_offline" in snap.get("warnings", []):
            add("judge_offline", "high")
        elif judge.get("guard") is False:
            add("judge_learn_mode", "medium")
        for w in ("judge_channel_mismatch", "judge_device_mismatch", "judge_pubkey_changed",
                  "judge_log_signature_problem"):
            if w in snap.get("warnings", []):
                add(w, "high")
        health = snap.get("powers", {}).get("audit", {}).get("health", "")
        if health == "practice_model":
            add("audit_practice_model", "medium")
        elif health in ("no_byte_counts", "collect_failed"):
            add("audit_" + health, "high")

    seen_pw: dict[str, str] = {}
    for d in cfg.devices:
        if d.kind == DeviceKind.CAMERA:
            if not d.can_cut:
                add("camera_without_relay", "high", d.name)
            var = (cfg.executive.camera_password_env or {}).get(d.name)
            if not var:
                add("camera_password_not_checked", "info", d.name)
            elif not env.get(var):
                add("camera_password_missing", "medium", d.name)
            else:
                pw = env[var]
                why = password_problem(pw, (d.name, "tapo", "camera"))
                if why:
                    add("camera_password_weak_" + why, "high", d.name)
                if pw in seen_pw:
                    add("camera_password_reused", "medium", d.name)
                seen_pw[pw] = d.name
        if d.mac.startswith("00:00:00:00:00:"):
            add("placeholder_mac", "high", d.name)
        if d.kind != DeviceKind.ROUTER and not d.mac and not d.ha_entity:
            add("device_has_no_mac", "medium", d.name)
    if cfg.home_assistant.enabled and not cfg.home_assistant.token:
        add("home_assistant_token_missing", "medium")

    if neigh is not None:
        nets = [ipaddress.ip_network(n.strip(), strict=False) for n in cfg.network.home_net.split(",")]
        macs = {d.mac: d for d in cfg.devices if d.mac}
        probe = probe or port_open
        try:
            table = neigh()
        except Exception:
            table = {}
            add("port_check_failed", "info")
        for ip, mac in sorted(table.items()):
            d = macs.get(mac)
            try:
                inside = any(ipaddress.ip_address(ip) in n for n in nets)
            except ValueError:
                inside = False
            if d is None or not inside:
                continue                         # 우리 목록에 없는 기기, 우리 망 밖의 주소는 건드리지 않는다
            for port, code, severity in PORTS:
                if code == "rtsp_enabled" and d.kind != DeviceKind.CAMERA:
                    continue
                if probe(ip, port):
                    add(code, severity, d.name)
    order = {"high": 0, "medium": 1, "info": 2}
    return sorted(out, key=lambda f: (order[f["severity"]], f["code"], f["device"]))


def make_neigh(cfg: Config) -> Callable[[], dict]:
    """설정에 맞는 {IP: MAC} 표 읽기. Pi 판은 자기 `ip neigh`, 맥미니판은 공유기의 companion-neigh."""
    if cfg.network.source == "router":
        def read() -> dict:
            from ..audit.router import RouterSource
            return RouterSource.neigh_from_config(cfg).read_neigh()
        return read
    return pi_neigh(cfg.network.iot_interface)


def pi_neigh(interface: str = "") -> Callable[[], dict]:
    """Pi 에서 `ip neigh` 를 읽는 함수를 만듭니다."""
    def read() -> dict:
        import subprocess

        from ..audit.collect import parse_ip_neigh
        cmd = ["ip", "neigh", "show"] + (["dev", interface] if interface else [])
        return parse_ip_neigh(subprocess.run(cmd, capture_output=True, text=True, timeout=5, check=False).stdout)
    return read
