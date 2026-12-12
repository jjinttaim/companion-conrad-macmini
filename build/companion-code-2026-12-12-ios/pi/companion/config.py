"""설정 파일(YAML) 읽기.

팀이 바꿀 값은 전부 config.yaml 한 곳에 모읍니다. 비밀번호나 API 키 같은 비밀은
파일에 직접 쓰지 말고 환경 변수 이름만 적어, 실행할 때 환경 변수에서 읽습니다.

오타를 빨리 찾도록, 모르는 항목이 있으면 그냥 넘어가지 않고 어느 줄이 틀렸는지 알려 주며 멈춥니다.
"""

from __future__ import annotations

import dataclasses
import ipaddress
import os
import re
from dataclasses import dataclass, field
from typing import Optional

import yaml

from .model import Device, DeviceKind


class ConfigError(ValueError):
    """설정 파일이 잘못됐다. 메시지에 어디가 왜 틀렸는지 적습니다."""


@dataclass
class JudgeConfig:
    mode: str = "serial"            # serial: 진짜 판사 칩 / sim: PC 시뮬레이터 / fake: 파이썬 흉내
    # 판사 칩 USB 시리얼. auto 면 꽂혀 있는 USB 시리얼을 찾습니다 (맥: /dev/cu.usbmodem*, 리눅스: /dev/ttyACM*).
    # USB 시리얼 기기가 둘 이상이면 auto 는 고르지 않고 멈추니 이름을 직접 적습니다. Windows 는 COM3 같은 이름
    port: str = "/dev/ttyACM0"
    baud: int = 115200
    silent_alarm_sec: float = 5.0   # 판사 칩에서 이만큼 아무 줄도 안 오면 화면에 알림


@dataclass
class BusConfig:
    socket: str = "/tmp/companion/bus.sock"
    # 역할별 리눅스 사용자 이름. 채우면 그 사용자로 접속한 프로세스만 그 역할을 맡을 수 있습니다.
    # 예: {exec: companion-exec, audit: companion-audit, screen: companion-screen}
    users: dict = field(default_factory=dict)


@dataclass
class HomeAssistantConfig:
    base_url: str = "http://127.0.0.1:8123"
    token_env: str = "HA_TOKEN"     # 장기 접근 토큰을 담은 환경 변수 이름
    timeout_sec: float = 5.0
    # 행정 AI 가 조작할 수 있는 엔티티(조명, 플러그만). 카메라와 전원 복구는 넣지 않습니다.
    allow_entities: list = field(default_factory=list)
    enabled: bool = True            # False 면 Home Assistant 없이(기억 속 가짜 집으로) 돕니다

    @property
    def token(self) -> str:
        return os.environ.get(self.token_env, "")


@dataclass
class ExecutiveConfig:
    # anthropic: Anthropic 키로 클라우드 모델 / openrouter: OpenRouter 를 거쳐 같은 모델 / scripted: 정해진 말만 아는 대역
    # 앱의 "AI 연결" 버튼으로 OpenRouter 에 로그인하면, provider 가 무엇이든(scripted 빼고) 그 연결을 먼저 씁니다.
    provider: str = "anthropic"
    model: str = "claude-haiku-5-5"    # 저가 클라우드 모델 (기술 기준 문서: 회사와 모델은 미정)
    openrouter_model: str = "anthropic/claude-haiku-5.5"   # OpenRouter 에서의 같은 모델 이름
    # 앱의 "ChatGPT 로 연결"로 쓸 모델 slug. 비우면 그 계정에 OpenAI 가 보여 주는 첫 모델
    chatgpt_model: str = ""
    api_key_env: str = "ANTHROPIC_API_KEY"
    openrouter_key_env: str = "OPENROUTER_API_KEY"
    # 앱으로 연결한 OpenRouter 키를 행정이 두는 파일 (행정만 읽고 씀, 0600). 맥미니에서는 /var/lib/companion/exec 아래.
    # ChatGPT 로그인은 같은 폴더의 chatgpt.json 에 둡니다.
    key_file: str = "data/exec/openrouter.key"
    effort: str = "low"
    max_tokens: int = 1024
    max_tool_rounds: int = 6           # 한 번의 대화에서 도구를 몇 차례까지 이어 쓸지
    timeout_sec: float = 30.0
    language: str = "en"               # 캐릭터가 쓰는 말: en 또는 ko
    # 루틴: 이름 → [{device: 기기 이름, action: turn_on|turn_off}] 목록
    routines: dict = field(default_factory=dict)
    # 원격 보기가 승인된 뒤 띄울 명령 (예: tools/view_relay.py 중계). 승인이 끝나면 행정이 종료시킵니다.
    # 비우면 상태만 바꿉니다. {device} 자리에 기기 이름이(소문자, 숫자, 밑줄뿐이라 안전합니다),
    # {ip} 자리에 그 기기의 지금 주소가 들어갑니다. 셸을 거치지 않으므로 $변수 는 풀리지 않습니다.
    remote_view_command: str = ""
    # 설치 점검에서 강도를 확인할 카메라 계정 비밀번호: {기기 이름: 환경 변수 이름}
    camera_password_env: dict = field(default_factory=dict)

    @property
    def api_key(self) -> str:
        return os.environ.get(self.api_key_env, "")

    @property
    def openrouter_key(self) -> str:
        return os.environ.get(self.openrouter_key_env, "")


@dataclass
class LLMAuditConfig:
    enabled: bool = True
    # 기기 안 감사 A (Ollama, 라즈베리파이에서 실행)
    ollama_host: str = "http://127.0.0.1:11434"
    model_a: str = "companion-audit"    # deploy/ollama/Modelfile 로 만든 이름. 비우면 감사 A 끔
    timeout_sec: float = 5.0
    # 클라우드 감사 B (행정과 다른 회사). 기기 안 감사가 이상하다고 할 때만 호출(계단식).
    cloud_base_url: str = ""            # 예: https://api.openai.com/v1  (비우면 감사 B 끔)
    cloud_model: str = ""
    cloud_api_key_env: str = "AUDIT_B_API_KEY"
    cloud_timeout_sec: float = 8.0
    cloud_extra: dict = field(default_factory=dict)   # 요청에 더 넣을 값 (회사마다 다름)
    rule_fallback: bool = True          # 감사 A 가 없거나 답을 못 하면 고정 규칙으로 대신

    @property
    def cloud_api_key(self) -> str:
        return os.environ.get(self.cloud_api_key_env, "")


@dataclass
class AuditConfig:
    model_path: str = "models/number_auditor.npz"
    poll_interval_sec: float = 60.0     # 숫자 감사관 판정 주기 (1분 창)
    learn_baseline: bool = False        # True 면 지금 통신을 "평소"로 배웁니다 (정상 수집 기간에만!)
    spot_check_rate: float = 0.02       # 정상 판정 중 LLM 에게도 물어볼 비율
    rotate: bool = True                 # 검토 단계에서 A 와 B 의 순서를 무작위로
    review_cooldown_sec: float = 300.0  # 같은 기기에 승인 요청(REQ)을 다시 보내기까지 기다릴 시간
    llm: LLMAuditConfig = field(default_factory=LLMAuditConfig)


@dataclass
class NetworkConfig:
    iot_interface: str = "wlan0"        # IoT 전용 핫스팟 인터페이스 (source: local 일 때)
    # 통신 기록을 어디서 읽나. local: 이 컴퓨터가 IoT 핫스팟 (Pi 판, conntrack 과 ip neigh)
    #                          router: IoT 공유기에서 ssh 로 읽음 (맥미니판, deploy/router)
    source: str = "local"
    router_host: str = "192.168.8.1"    # 공유기의 LAN 주소 (GL.iNet 기본값)
    router_user: str = "root"
    router_port: int = 22
    router_key: str = "/etc/companion/keys/router_audit_ed25519"        # 감사만 읽는 열쇠 (companion-stats 전용)
    router_exec_key: str = "/etc/companion/keys/router_exec_ed25519"    # 행정만 읽는 열쇠 (companion-neigh 전용)
    router_known_hosts: str = "/etc/companion/keys/router_known_hosts"  # 설치 때 적어 둔 공유기 열쇠
    wifi_channel: int = 6               # 2.4GHz 고정 채널 (판사 칩 JUDGE_WIFI_CHANNEL 과 같아야 함)
    home_net: str = "192.168.50.0/24"   # IoT 망 주소 범위. 이 밖은 모두 "집 밖"으로 셉니다
    baseline_path: str = "data/baseline.json"  # 기기별 평소 송신 기준


@dataclass
class ScreenConfig:
    host: str = "127.0.0.1"             # 0.0.0.0 으로 바꾸면 같은 망의 다른 기기에서도 화면을 볼 수 있습니다
    port: int = 8080
    # auto: 창 크기에 맞춰 스스로 채웁니다 (권장). "800x480" 처럼 적으면 그 비율로 고정합니다.
    resolution: str = "auto"
    flip: str = "none"                  # 페퍼스 고스트 반사 보정: none, vertical(위아래), horizontal(좌우)
    language: str = "en"
    # 보여 줄 화면. auto: 평소엔 홈, 일이 생기면 홈과 삼권 상태를 번갈아 / face: 얼굴만 크게(홀로그램용)
    # home: 홈 / powers: 삼권 상태 / details: 숫자 모음
    view: str = "auto"
    rotate_sec: float = 8.0             # auto 에서 화면을 번갈아 보여 주는 간격(초). 0 이면 홈에 머뭅니다
    allow_text_input: bool = True       # 화면(같은 기기의 브라우저)에서 글로 말 걸기 허용


@dataclass
class AppConfig:
    """맥 앱이 붙는 창구(appgate). 앱은 보기와 행정에게 말하기만 할 수 있습니다."""
    enabled: bool = True                # run, demo 에서 함께 켤지. 제품에서는 앱 서비스(com.companion.app)를 따로 켭니다
    host: str = "127.0.0.1"             # 같은 맥의 앱만. 다른 맥의 앱도 붙게 하려면 0.0.0.0 (연결 코드는 그대로 필요)
    port: int = 8090
    data_dir: str = "data/app"          # 대화 기록, 사건 기록, 그래프용 숫자, 연결 코드. 앱 서비스만 쓰는 폴더
    keep_days: int = 30                 # 기록을 이만큼 남깁니다
    allow_text_input: bool = True       # 앱에서 행정에게 글로 말 걸기 허용
    # 앱의 "AI 연결" 버튼 (OpenRouter 로그인). 앱 창구는 봉인된 덩어리만 행정에게 넘기고 키는 보지 못합니다
    allow_ai_connect: bool = True


@dataclass
class PhoneConfig:
    """iPhone 앱이 붙는 창구. 맥 앱 창구와 같은 기록과 연결 코드를 쓰고, HTTPS 로만 받습니다 (appgate/phone.py).

    기본은 꺼짐. 맥미니 설치(make_mac_config.py)가 켭니다. 맥미니는 IoT 공유기의 LAN 에 있으므로, 집 와이파이의 폰이
    닿으려면 공유기가 이 포트 하나를 넘겨 줘야 합니다 (router_ctl.sh phone-port on).
    """
    enabled: bool = False
    host: str = "0.0.0.0"               # 폰은 다른 기기라서 모든 주소에서 받습니다. 연결 코드와 인증서 확인은 그대로 필요
    port: int = 8443
    cert_dir: str = ""                  # 비우면 app.data_dir/tls. 이 창구의 인증서와 열쇠 (앱 서비스만 읽음)


@dataclass
class SpeechConfig:
    """행정의 대답을 이 컴퓨터 안에서 소리로 만들기 (appgate/speech.py, Supertonic 3, 약 400 MB).

    앱과 폰은 대답 번호만 보내고 소리를 받습니다. 모델이 없으면 폰은 아이폰 안 목소리로 읽습니다.
    모델 받기: python -m companion voice-model fetch (맥미니: companionctl.sh voice-model).
    """
    enabled: bool = True
    model_dir: str = ""                 # 비우면 ~/.companion/voice/supertonic-3. 맥미니는 /var/lib/companion/voice/supertonic-3
    style: str = "F1"                   # 앱이 고르지 않았을 때의 목소리: F1..F5 (여성), M1..M5 (남성)
    steps: int = 8                      # 소리를 다듬는 횟수 (2..16). 줄이면 빨라지고 조금 거칠어집니다
    speed: float = 1.05                 # 말 빠르기 (0.7..1.5)


@dataclass
class Config:
    devices: list = field(default_factory=list)
    judge: JudgeConfig = field(default_factory=JudgeConfig)
    bus: BusConfig = field(default_factory=BusConfig)
    home_assistant: HomeAssistantConfig = field(default_factory=HomeAssistantConfig)
    executive: ExecutiveConfig = field(default_factory=ExecutiveConfig)
    audit: AuditConfig = field(default_factory=AuditConfig)
    network: NetworkConfig = field(default_factory=NetworkConfig)
    screen: ScreenConfig = field(default_factory=ScreenConfig)
    app: AppConfig = field(default_factory=AppConfig)
    phone: PhoneConfig = field(default_factory=PhoneConfig)
    speech: SpeechConfig = field(default_factory=SpeechConfig)
    data_dir: str = "data"
    # 보호 방식. separation(삼권분립)이 제품의 동작이고, 나머지 둘은 비교 실험용입니다.
    protection: str = "separation"      # separation | single_ai | none

    def device_by_name(self, name: str) -> Optional[Device]:
        for d in self.devices:
            if d.name == name:
                return d
        return None

    @property
    def device_names(self) -> set:
        return {d.name for d in self.devices}

    def resolve(self, path: str) -> str:
        """설정 파일 기준 상대 경로를 실제 경로로."""
        return path if os.path.isabs(path) else os.path.join(self.base_dir, path)

    @property
    def window_log_path(self) -> str:
        """정상 수집 기간에 감사가 쌓는 통신 숫자 파일. 감사의 기준 파일(baseline) 옆에 둡니다.

        data_dir(허브의 사건 기록)과 따로 두는 이유: 설치할 때 허브와 감사를 서로 다른 리눅스 사용자로
        돌리고 폴더도 나누기 때문입니다. 한쪽이 뚫려도 다른 쪽의 기록과 기준을 고치지 못하게 하려는 것입니다.
        """
        return os.path.join(os.path.dirname(self.resolve(self.network.baseline_path)), "windows.csv")

    base_dir: str = "."


_NAME = re.compile(r"[a-z0-9_]{1,15}")
_MAC = re.compile(r"([0-9a-f]{2}:){5}[0-9a-f]{2}")


def _build(cls, raw, where: str):
    """dict 를 dataclass 로. 모르는 항목이 있으면 멈춥니다."""
    if raw is None:
        return cls()
    if not isinstance(raw, dict):
        raise ConfigError(f"{where}: must be a set of key: value pairs")
    names = {f.name for f in dataclasses.fields(cls)}
    unknown = sorted(set(raw) - names)
    if unknown:
        raise ConfigError(f"{where}: unknown key {', '.join(map(str, unknown))} "
                          f"(known keys: {', '.join(sorted(names))})")
    return cls(**raw)


def _parse_device(d, i: int) -> Device:
    where = f"devices[{i}]"
    if not isinstance(d, dict) or "name" not in d:
        raise ConfigError(f"{where}: name is required")
    known = {f.name for f in dataclasses.fields(Device)} - {"enrolled"}   # enrolled 는 판사 칩이 정한다
    unknown = sorted(set(d) - known)
    if unknown:
        raise ConfigError(f"{where} ({d['name']}): unknown key {', '.join(unknown)}")
    name = str(d["name"])
    if not _NAME.fullmatch(name) or (len(name) == 1 and name.isdigit()):
        raise ConfigError(f"{where}: name {name!r} must be lowercase letters, digits and underscores, 15 characters at most")
    try:
        kind = DeviceKind(d.get("kind", "unknown"))
    except ValueError:
        raise ConfigError(f"{where} ({name}): kind must be one of {', '.join(k.value for k in DeviceKind)}") from None
    mac = str(d.get("mac", "")).lower().replace("-", ":")
    if mac and not _MAC.fullmatch(mac):
        raise ConfigError(f"{where} ({name}): not a MAC address: {mac}")
    relay = d.get("relay_channel")
    if relay is not None:
        if isinstance(relay, bool) or not isinstance(relay, int) or not 0 <= relay <= 7:
            raise ConfigError(f"{where} ({name}): relay_channel must be 0 to 7 (the relay number in the judge chip's judge_config.h)")
        if not kind.is_low_voltage:
            raise ConfigError(f"{where} ({name}): {kind.value} is a mains (220V) device, so a relay never cuts it. "
                              "Remove relay_channel (the judge chip only measures and alerts)")
    return Device(
        name=name, kind=kind, mac=mac, label=str(d.get("label", "")),
        ha_entity=str(d.get("ha_entity", "")), relay_channel=relay,
        thresh_bps=int(d.get("thresh_bps", 50_000)), sustain_sec=int(d.get("sustain_sec", 3)),
        silent_sec=int(d.get("silent_sec", 20)),
    )


def parse_config(raw: Optional[dict], base_dir: str = ".") -> Config:
    raw = raw or {}
    if not isinstance(raw, dict):
        raise ConfigError("The top level of the config file must be key: value pairs")
    top = {f.name for f in dataclasses.fields(Config)} - {"base_dir"}
    unknown = sorted(set(raw) - top)
    if unknown:
        raise ConfigError(f"unknown key {', '.join(unknown)} (known keys: {', '.join(sorted(top))})")

    cfg = Config(base_dir=base_dir)
    devs = raw.get("devices") or []
    if not isinstance(devs, list):
        raise ConfigError("devices must be a list")
    cfg.devices = [_parse_device(d, i) for i, d in enumerate(devs)]
    for attr in ("name", "mac", "relay_channel"):
        seen: dict = {}
        for d in cfg.devices:
            v = getattr(d, attr)
            if v in ("", None):
                continue
            if v in seen:
                raise ConfigError(f"devices {seen[v]} and {d.name} have the same {attr}: {v}")
            seen[v] = d.name

    cfg.judge = _build(JudgeConfig, raw.get("judge"), "judge")
    if cfg.judge.mode not in ("serial", "sim", "fake"):
        raise ConfigError("judge.mode must be one of serial, sim, fake")
    cfg.bus = _build(BusConfig, raw.get("bus"), "bus")
    cfg.home_assistant = _build(HomeAssistantConfig, raw.get("home_assistant"), "home_assistant")
    cfg.executive = _build(ExecutiveConfig, raw.get("executive"), "executive")
    audit_raw = dict(raw.get("audit") or {})
    llm_raw = audit_raw.pop("llm", None)
    cfg.audit = _build(AuditConfig, audit_raw, "audit")
    cfg.audit.llm = _build(LLMAuditConfig, llm_raw, "audit.llm")
    cfg.network = _build(NetworkConfig, raw.get("network"), "network")
    cfg.screen = _build(ScreenConfig, raw.get("screen"), "screen")
    cfg.app = _build(AppConfig, raw.get("app"), "app")
    cfg.phone = _build(PhoneConfig, raw.get("phone"), "phone")
    cfg.speech = _build(SpeechConfig, raw.get("speech"), "speech")
    cfg.data_dir = str(raw.get("data_dir", "data"))
    cfg.protection = str(raw.get("protection", "separation"))

    if cfg.protection not in ("separation", "single_ai", "none"):
        raise ConfigError("protection must be one of separation, single_ai, none")
    if not 1 <= cfg.network.wifi_channel <= 13:
        raise ConfigError("network.wifi_channel must be 1 to 13 (2.4GHz)")
    if cfg.network.source not in ("local", "router"):
        raise ConfigError("network.source must be local (this computer is the IoT hotspot) or router (read from the IoT router)")
    if cfg.network.source == "router":
        if not str(cfg.network.router_host).strip() or str(cfg.network.router_host).startswith("-"):
            raise ConfigError("network.router_host must be the router's address (for example 192.168.8.1)")
        if not re.fullmatch(r"[a-z_][a-z0-9_-]{0,31}", str(cfg.network.router_user)):
            raise ConfigError("network.router_user is not a user name")
        if isinstance(cfg.network.router_port, bool) or not isinstance(cfg.network.router_port, int) \
                or not 1 <= cfg.network.router_port <= 65535:
            raise ConfigError("network.router_port must be 1 to 65535")
    try:
        for part in cfg.network.home_net.split(","):
            ipaddress.ip_network(part.strip(), strict=False)
    except ValueError:
        raise ConfigError(f"network.home_net is not an address range: {cfg.network.home_net}") from None
    if cfg.screen.flip not in ("none", "vertical", "horizontal"):
        raise ConfigError("screen.flip must be one of none, vertical, horizontal")
    if cfg.executive.provider not in ("anthropic", "openrouter", "scripted"):
        raise ConfigError("executive.provider must be anthropic, openrouter or scripted")
    if not re.fullmatch(r"[a-z0-9_\-]{1,40}/[A-Za-z0-9_.:\-]{1,80}", str(cfg.executive.openrouter_model)):
        raise ConfigError("executive.openrouter_model must look like anthropic/claude-haiku-5.5")
    if cfg.executive.chatgpt_model and not re.fullmatch(r"[A-Za-z0-9_\-.:/]{1,80}", str(cfg.executive.chatgpt_model)):
        raise ConfigError("executive.chatgpt_model must be a model name from the ChatGPT account, or empty")
    for where, lang in (("executive.language", cfg.executive.language), ("screen.language", cfg.screen.language)):
        if lang not in ("en", "ko"):
            raise ConfigError(f"{where} must be en or ko")
    if not re.fullmatch(r"auto|\d{3,4}x\d{3,4}", str(cfg.screen.resolution)):
        raise ConfigError("screen.resolution must be auto or a size such as 800x480")
    if cfg.screen.view not in ("auto", "face", "home", "powers", "details"):
        raise ConfigError("screen.view must be one of auto, face, home, powers, details")
    if isinstance(cfg.screen.rotate_sec, bool) or not isinstance(cfg.screen.rotate_sec, (int, float)) \
            or not 0 <= cfg.screen.rotate_sec <= 600:
        raise ConfigError("screen.rotate_sec must be a number of seconds from 0 to 600")
    if isinstance(cfg.screen.port, bool) or not isinstance(cfg.screen.port, int) or not 1 <= cfg.screen.port <= 65535:
        raise ConfigError("screen.port must be 1 to 65535")

    if isinstance(cfg.app.port, bool) or not isinstance(cfg.app.port, int) or not 1 <= cfg.app.port <= 65535:
        raise ConfigError("app.port must be 1 to 65535")
    if cfg.app.port == cfg.screen.port:
        raise ConfigError("app.port must differ from screen.port")
    if isinstance(cfg.app.keep_days, bool) or not isinstance(cfg.app.keep_days, int) or not 1 <= cfg.app.keep_days <= 366:
        raise ConfigError("app.keep_days must be a whole number of days from 1 to 366")
    for key in ("enabled", "allow_text_input", "allow_ai_connect"):
        if not isinstance(getattr(cfg.app, key), bool):
            raise ConfigError(f"app.{key} must be true or false")
    try:
        ipaddress.ip_address(str(cfg.app.host))
    except ValueError:
        raise ConfigError("app.host must be an address such as 127.0.0.1 (this Mac only) or 0.0.0.0 (other Macs too)") from None
    if not isinstance(cfg.phone.enabled, bool):
        raise ConfigError("phone.enabled must be true or false")
    if isinstance(cfg.phone.port, bool) or not isinstance(cfg.phone.port, int) or not 1 <= cfg.phone.port <= 65535:
        raise ConfigError("phone.port must be 1 to 65535")
    if cfg.phone.port in (cfg.app.port, cfg.screen.port):
        raise ConfigError("phone.port must differ from app.port and screen.port")
    try:
        ipaddress.ip_address(str(cfg.phone.host))
    except ValueError:
        raise ConfigError("phone.host must be an address such as 0.0.0.0 (every network of this computer)") from None
    if not isinstance(cfg.phone.cert_dir, str):
        raise ConfigError("phone.cert_dir must be a folder path (or empty)")
    if not isinstance(cfg.speech.enabled, bool):
        raise ConfigError("speech.enabled must be true or false")
    if not isinstance(cfg.speech.model_dir, str):
        raise ConfigError("speech.model_dir must be a folder path (or empty)")
    if cfg.speech.style not in ("F1", "F2", "F3", "F4", "F5", "M1", "M2", "M3", "M4", "M5"):
        raise ConfigError("speech.style must be one of F1 to F5 or M1 to M5")
    if isinstance(cfg.speech.steps, bool) or not isinstance(cfg.speech.steps, int) or not 2 <= cfg.speech.steps <= 16:
        raise ConfigError("speech.steps must be a whole number from 2 to 16")
    if isinstance(cfg.speech.speed, bool) or not isinstance(cfg.speech.speed, (int, float)) \
            or not 0.7 <= float(cfg.speech.speed) <= 1.5:
        raise ConfigError("speech.speed must be a number from 0.7 to 1.5")

    # 행정 AI 가 만질 수 있는 것은 조명과 플러그뿐. 카메라를 넣으면 설계가 깨지므로 여기서 막는다.
    by_entity = {d.ha_entity: d for d in cfg.devices if d.ha_entity}
    for ent in cfg.home_assistant.allow_entities:
        ent = str(ent)
        dev = by_entity.get(ent)
        if ent.split(".")[0] not in ("light", "switch") or (dev and dev.kind in (DeviceKind.CAMERA, DeviceKind.ROUTER)):
            raise ConfigError(f"home_assistant.allow_entities: {ent} is not allowed here. "
                              "The executive AI may operate only lights (light.) and plugs (switch.), "
                              "and remote camera view happens only through button approval on the judge box")
    for rname, steps in (cfg.executive.routines or {}).items():
        if not isinstance(steps, list):
            raise ConfigError(f"executive.routines.{rname}: must be a list of steps")
        for step in steps:
            if (not isinstance(step, dict) or step.get("action") not in ("turn_on", "turn_off")
                    or cfg.device_by_name(str(step.get("device", ""))) is None):
                raise ConfigError(f"executive.routines.{rname}: each step must have the form "
                                  "{device: DEVICE_NAME, action: turn_on or turn_off}")
    return cfg


def load_config(path: str) -> Config:
    with open(path, "r", encoding="utf-8") as f:
        raw = yaml.safe_load(f)
    return parse_config(raw, base_dir=os.path.dirname(os.path.abspath(path)))
