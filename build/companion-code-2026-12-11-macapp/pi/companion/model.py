"""세 권력이 공유하는 데이터 모델.

여기 있는 타입은 전부 "숫자와 미리 정한 항목"만 담습니다. 감사자에게 넘어가는
어떤 구조에도 사람이 쓴 자유 글자(메시지 원문, 도메인 이름 등)를 넣지 않는 것이
설계 원칙입니다. 그래서 DeviceKind, Branch, Verdict 같은 것은 모두 고정된 집합의
enum 이고, 기기 식별은 이름과 MAC 같은 미리 정한 값만 씁니다.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from typing import Optional


class Branch(enum.Enum):
    """삼권분립의 세 권력."""

    EXECUTIVE = "exec"   # 중심 AI + Home Assistant
    AUDIT = "audit"      # 숫자 감사관 + LLM 감사
    JUDICIARY = "judge"  # 판사 칩 + 물리 버튼


class DeviceKind(enum.Enum):
    """지키거나 관리하는 기기의 종류. 숫자 감사관의 입력 11번(기기 종류 코드)이 됩니다."""

    CAMERA = "camera"       # IP 카메라. 실험 수치의 유일한 출처
    PLUG = "plug"           # 스마트 플러그 (220V, 판사 칩은 측정과 알림만)
    LIGHT = "light"         # 스마트 전구 (220V, 측정과 알림만)
    SENSOR = "sensor"       # 저전압 센서/허브
    FAKE_PLUG = "fake_plug" # 데모용 가짜 감염 IoT 기기 (ESP32, USB 5V)
    ROUTER = "router"       # 공유기. 차단 대상 아님(감시와 알림만)
    UNKNOWN = "unknown"

    @property
    def code(self) -> int:
        """숫자 감사관에 넣을 종류 코드 (0~1 사이로 정규화해서 씀)."""
        order = [
            DeviceKind.UNKNOWN,
            DeviceKind.CAMERA,
            DeviceKind.PLUG,
            DeviceKind.LIGHT,
            DeviceKind.SENSOR,
            DeviceKind.FAKE_PLUG,
            DeviceKind.ROUTER,
        ]
        return order.index(self)

    @property
    def is_low_voltage(self) -> bool:
        """저전압 DC 기기만 판사 칩의 릴레이로 전원을 끊을 수 있습니다(220V 금지)."""
        return self in (DeviceKind.CAMERA, DeviceKind.FAKE_PLUG, DeviceKind.SENSOR)


class Verdict(enum.Enum):
    """감사자의 판정. 세 단계뿐입니다 (숫자 감사관 출력 3개와 같음)."""

    NORMAL = "normal"        # 정상
    REVIEW = "review"        # 검토 필요 → 더 비싼 감사자나 사람에게
    HIGH_RISK = "high_risk"  # 위험 → 판사 칩에 CUT 요청

    @property
    def rank(self) -> int:
        return {"normal": 0, "review": 1, "high_risk": 2}[self.value]


class ExecAction(enum.Enum):
    """행정이 기기에 하려는 일의 종류. 감사에게는 이 코드만 넘어갑니다(글자 설명은 안 넘어감)."""

    NONE = "none"
    STATUS = "status"                # 상태 보기
    TURN_ON = "turn_on"
    TURN_OFF = "turn_off"
    SET_LIGHT = "set_light"          # 밝기 바꾸기
    RUN_ROUTINE = "run_routine"
    INSPECT = "inspect"              # 설치 점검
    REMOTE_VIEW = "remote_view"      # 카메라 원격 보기. 위험: 버튼 승인 뒤에만
    RESTORE_POWER = "restore_power"  # 끊긴 전원 되돌리기. 위험: 버튼으로만

    @property
    def is_dangerous(self) -> bool:
        """사람이 판사 박스의 버튼을 눌러야만 되는 일인가."""
        return self in (ExecAction.REMOTE_VIEW, ExecAction.RESTORE_POWER)


class JudgeState(enum.Enum):
    """판사 칩이 보고하는 기기별 상태 (판사 칩 펌웨어의 STATE_NAME과 같음)."""

    NORMAL = "normal"
    APPROVED = "approved"  # 버튼으로 승인됨. 일정 시간 동안 대량 송신 허용
    CUT = "cut"            # 전원 차단됨. 버튼을 눌러야 복구


@dataclass(frozen=True)
class Device:
    """지키거나 관리하는 기기 하나. 전부 미리 정한 값입니다."""

    name: str                 # 판사 칩/시리얼에서 부르는 이름 (예: "living"). 소문자, 숫자, 밑줄 15자 이내
    kind: DeviceKind
    mac: str = ""             # 소문자 콜론 표기 "aa:bb:cc:dd:ee:ff". 팀 소유 기기만
    label: str = ""           # 화면과 대화에서 부르는 이름 (예: "Living room camera"). 비면 name
    ha_entity: str = ""       # Home Assistant 엔티티 id (예: "light.desk")
    relay_channel: Optional[int] = None  # 판사 칩 judge_config.h 의 relay 번호와 같은 값(0부터). None이면 차단 불가
    thresh_bps: int = 50_000  # 판사 칩 기준 송신량(B/s). 기기마다 측정해서 정함
    sustain_sec: int = 3      # 기준을 몇 초 연속 넘기면 대량 송신으로 볼지
    silent_sec: int = 20      # 이만큼 조용하면 판사 칩이 채널을 훑어 찾는다 (0 이면 안 함)
    enrolled: bool = False    # 판사 칩 버튼으로 등록한 기기 (config.yaml 이 아니라 판사 칩 목록에서 옴, enrolled.py)

    @property
    def can_cut(self) -> bool:
        """판사 칩이 이 기기의 전원을 끊을 수 있는가(저전압 + 릴레이 채널 있음)."""
        return self.kind.is_low_voltage and self.relay_channel is not None

    @property
    def display(self) -> str:
        return self.label or self.name


@dataclass
class DeviceStatus:
    """한 기기의 현재 상태. 세 권력의 판단을 한데 모읍니다(상태 화면이 이걸 보여 줌)."""

    device: Device
    judge_state: JudgeState = JudgeState.NORMAL
    last_verdict: Verdict = Verdict.NORMAL
    last_auditor: str = ""           # 어느 감사자가 마지막 판정을 냈나
    executive_note: str = ""         # 행정이 사람에게 할 한 줄 설명(글자, 화면 표시용)
    measured_bps: int = 0            # 판사 칩이 직접 잰 송신량
    approval_pending: bool = False   # 버튼 승인 대기 중인가


@dataclass
class Case:
    """한 사건의 기록. 판사 칩이 ATECC608로 서명할 대상이기도 합니다.

    자유 글자는 executive_note 하나뿐이고, 그것은 화면 표시용입니다. 감사와 판사의
    판단 근거는 전부 숫자입니다.
    """

    case_id: str
    device_name: str
    at_ms: int
    exec_proposed: str = ""          # 행정이 제안한 행동 코드 (예: "isolate_camera")
    exec_reason: str = ""            # 행정이 든 이유 코드 (예: "unknown_login")
    exec_confidence: float = 0.0
    audit_verdict: Verdict = Verdict.NORMAL
    audit_score: float = 0.0
    audit_threshold: float = 0.0
    audit_inputs: int = 12
    judge_measured_bps: int = 0
    judge_limit_bps: int = 0
    judge_over_sec: int = 0
    outcome: str = ""                # cut / approved / ignored ...
    signature: str = ""              # 판사 칩 서명(16진). 비면 미서명
    radio: str = ""                  # 예: "2.4GHz ch6"
