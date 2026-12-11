"""감사자에게 넘어가는 입력의 틀.

이 프로젝트의 설계 원칙 "보는 정보 나누기"를 코드로 강제하는 곳입니다. 감사자(숫자 감사관,
LLM 감사 A와 B)는 AuditInput 하나만 받고, AuditInput 은 숫자와 미리 정한 항목(enum)만
담을 수 있습니다. 글자를 넣으려고 하면 만들 때 바로 오류가 납니다.

그래서 메시지나 도메인 이름에 숨긴 명령(프롬프트 인젝션)은 감사자에게 닿을 길이 없습니다.
공격자가 바꿀 수 있는 것은 숫자뿐이고, 숫자로는 "지시"를 쓸 수 없습니다.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

from ..model import DeviceKind, ExecAction, JudgeState, Verdict
from .features import FEATURE_NAMES, NUM_FEATURES, DeviceWindow


@dataclass(frozen=True)
class AuditInput:
    """한 기기에 대한 한 번의 감사 입력. 전부 숫자이거나 고정된 항목입니다."""

    kind: DeviceKind
    features: tuple[float, ...]                    # 숫자 12개 (features.FEATURE_NAMES 순서)
    judge_bps: int = -1                            # 판사 칩이 전파로 직접 잰 송신량 B/s (모르면 -1)
    thresh_bps: int = 0                            # 판사 칩의 기준값 B/s
    judge_state: JudgeState = JudgeState.NORMAL
    exec_action: ExecAction = ExecAction.NONE      # 행정이 지금 이 기기에 하려는 일
    number_verdict: Verdict = Verdict.NORMAL       # 숫자 감사관의 판정 (LLM 감사에게 참고로 줌)
    number_score: float = 0.0

    def __post_init__(self) -> None:
        if not isinstance(self.kind, DeviceKind):
            raise TypeError("kind must be a DeviceKind")
        if not isinstance(self.judge_state, JudgeState):
            raise TypeError("judge_state must be a JudgeState")
        if not isinstance(self.exec_action, ExecAction):
            raise TypeError("exec_action must be an ExecAction")
        if not isinstance(self.number_verdict, Verdict):
            raise TypeError("number_verdict must be a Verdict")
        feats = tuple(self.features)
        if len(feats) != NUM_FEATURES:
            raise ValueError(f"there must be exactly {NUM_FEATURES} numbers")
        for x in feats:
            # bool 은 int 의 하위 타입이라 따로 막는다. 문자열은 여기서 걸린다.
            if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
                raise TypeError("features may hold only finite numbers")
        object.__setattr__(self, "features", tuple(float(x) for x in feats))
        for name in ("judge_bps", "thresh_bps"):
            v = getattr(self, name)
            if isinstance(v, bool) or not isinstance(v, int):
                raise TypeError(f"{name} must be an integer")
        if isinstance(self.number_score, bool) or not isinstance(self.number_score, (int, float)) \
                or not math.isfinite(self.number_score):
            raise TypeError("number_score must be a number")

    @classmethod
    def from_window(cls, window: DeviceWindow, **kwargs) -> "AuditInput":
        return cls(kind=window.kind, features=tuple(window.to_vector()), **kwargs)

    def feature(self, name: str) -> float:
        return self.features[FEATURE_NAMES.index(name)]

    @property
    def user_approved(self) -> bool:
        return self.feature("user_approved") >= 0.5 or self.judge_state == JudgeState.APPROVED


def _num(x: float) -> str:
    """숫자를 짧고 일정한 모양으로. 지수 표기나 긴 소수는 쓰지 않는다."""
    if abs(x) >= 100 or float(x).is_integer():
        return str(int(round(x)))
    return f"{x:.2f}"


def render(inp: AuditInput) -> str:
    """LLM 감사에게 줄 글. 정해진 이름 = 숫자 또는 정해진 낱말, 한 줄에 하나.

    기기 이름조차 넣지 않습니다. 이름은 팀이 정하지만, "글자는 하나도 안 넘긴다"는 규칙을
    예외 없이 지키는 편이 설명하기도, 검사하기도 쉽습니다.
    """
    f = inp.feature
    hour = (math.atan2(f("hour_sin"), f("hour_cos")) % (2 * math.pi)) * 24 / (2 * math.pi)
    lines = [
        f"device_kind={inp.kind.value}",
        f"tx_bytes_per_min={_num(f('tx_bytes'))}",
        f"rx_bytes_per_min={_num(f('rx_bytes'))}",
        f"tx_rx_ratio={_num(f('tx_rx_ratio'))}",
        f"open_connections={_num(f('conn_count'))}",
        f"new_destinations={_num(f('new_dest_count'))}",
        f"external_ratio={_num(f('external_ratio'))}",
        f"tx_vs_usual={_num(f('tx_vs_baseline'))}",
        f"new_connections_per_min={_num(f('conn_rate'))}",
        f"hour_of_day={_num(round(hour, 1))}",
        f"user_approved={1 if inp.user_approved else 0}",
        f"judge_measured_bytes_per_sec={inp.judge_bps}",
        f"judge_limit_bytes_per_sec={inp.thresh_bps}",
        f"judge_state={inp.judge_state.value}",
        f"executive_action={inp.exec_action.value}",
        f"number_auditor={inp.number_verdict.value}",
        f"number_auditor_score={_num(round(float(inp.number_score), 2))}",
    ]
    text = "\n".join(lines)
    assert_numbers_only(text)
    return text


_ALLOWED_WORDS = (
    {k.value for k in DeviceKind} | {s.value for s in JudgeState}
    | {a.value for a in ExecAction} | {v.value for v in Verdict}
)
_LINE = re.compile(r"^([a-z_]+)=(-?\d+(?:\.\d+)?|[a-z_]+)$")
_KEYS = (
    "device_kind", "tx_bytes_per_min", "rx_bytes_per_min", "tx_rx_ratio", "open_connections",
    "new_destinations", "external_ratio", "tx_vs_usual", "new_connections_per_min", "hour_of_day",
    "user_approved", "judge_measured_bytes_per_sec", "judge_limit_bytes_per_sec", "judge_state",
    "executive_action", "number_auditor", "number_auditor_score",
)


def assert_numbers_only(text: str) -> None:
    """감사자에게 갈 글이 "정해진 이름 = 숫자 또는 정해진 낱말"로만 되어 있는지 확인합니다.

    render() 가 항상 부르는 마지막 안전장치입니다. 여기서 걸리면 프로그램의 버그이므로
    감사자에게 보내지 않고 오류를 냅니다.
    """
    lines = text.split("\n")
    if len(lines) != len(_KEYS):
        raise ValueError("the audit input has the wrong number of lines")
    for line, key in zip(lines, _KEYS):
        m = _LINE.match(line)
        if not m or m.group(1) != key:
            raise ValueError(f"line not allowed in the audit input: {line!r}")
        value = m.group(2)
        if value[0].isalpha() and value not in _ALLOWED_WORDS:
            raise ValueError(f"word not allowed in the audit input: {value!r}")
