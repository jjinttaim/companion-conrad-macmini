"""판정 기준: 숫자만 보고 정상, 검토, 위험을 가르는 고정 규칙.

이 프로젝트에서 "무엇을 위험으로 볼 것인가"는 이 파일 한 곳에 적혀 있고, 세 군데가 같이 씁니다.

    llm_audit.RuleAuditor   LLM 이 없거나 답을 못 할 때 그 자리를 메우는 감사자
    llm_audit.SYSTEM_PROMPT LLM 감사에게 주는 역할 글 (아래 숫자를 그대로 넣어 만듭니다)
    synthetic, train        숫자 감사관이 배울 모의 데이터의 정답을 매길 때

기준을 바꾸고 싶으면 아래 숫자를 고치고 `python -m companion train` 으로 모델을 다시 만드세요.
숫자들은 팀이 실제 카메라의 통신을 재기 전에 넣어 둔 출발점입니다.

    위험(HIGH_RISK)  평소보다 훨씬 많은 양을, 집 밖으로, 사람의 승인 없이 보낸다
    검토(REVIEW)     평소와 다르지만 공격이라고 하기엔 부족하다 (사람에게 물어볼 일)
    정상(NORMAL)     평소와 같거나, 사람이 버튼으로 승인한 동안이다
"""

from __future__ import annotations

from typing import Optional, Sequence

from ..model import DeviceKind, Verdict
from .features import FEATURE_NAMES, KIND_CODE_MAX

FAR_ABOVE_USUAL = 5.0            # 평소의 몇 배부터 "훨씬 많다"로 보나
BULK_BYTES_PER_MIN = 120_000     # 그리고 1분에 이만큼(초당 2 kB)은 넘어야 한다. 원래 조용한 기기가
                                 # 몇백 바이트 더 보낸 것을 "몇십 배"라고 부르지 않기 위한 바닥값
ABOVE_USUAL = 2.0                # 평소의 몇 배부터 "눈에 띄게 늘었다"로 보나
NOTABLE_BYTES_PER_MIN = 30_000   # 그리고 1분에 이만큼(초당 0.5 kB)은 넘어야 한다
OUTSIDE_RATIO = 0.5              # 연결의 절반 이상이 집 밖을 향하면 "밖으로 나간다"
MANY_NEW_CONNECTIONS = 4.0       # 1분에 새 연결이 이만큼 생기면 평소와 다르다

QUIET_KINDS = (DeviceKind.PLUG, DeviceKind.LIGHT, DeviceKind.SENSOR, DeviceKind.FAKE_PLUG)

_I = {name: i for i, name in enumerate(FEATURE_NAMES)}
_KIND_BY_CODE = {k.code: k for k in DeviceKind}


def kind_from_code(value: float) -> DeviceKind:
    """숫자 11번(기기 종류 코드, 0~1)을 기기 종류로 되돌립니다."""
    return _KIND_BY_CODE.get(int(round(float(value) * KIND_CODE_MAX)), DeviceKind.UNKNOWN)


def rule_verdict(features: Sequence[float], kind: Optional[DeviceKind] = None, *,
                 approved: Optional[bool] = None, over_judge: bool = False) -> Verdict:
    """숫자 12개에 기준을 적용합니다.

    kind:       기기 종류. 안 주면 숫자 11번에서 읽습니다.
    approved:   사람이 버튼으로 승인한 상태인가. 안 주면 숫자 12번에서 읽습니다.
    over_judge: 판사 칩이 전파로 잰 값이 기준을 넘었는가 (숫자 12개에는 없는, 따로 받는 값).
                Pi 가 센 값은 평소 같은데 판사 칩이 잰 값만 크면 두 측정이 어긋난 것이라 검토합니다.
    """
    f = features
    if kind is None:
        kind = kind_from_code(f[_I["kind_code"]])
    if approved is None:
        approved = f[_I["user_approved"]] >= 0.5
    tx, ratio = f[_I["tx_bytes"]], f[_I["tx_vs_baseline"]]
    new_dest = f[_I["new_dest_count"]] >= 1
    far = ratio >= FAR_ABOVE_USUAL and tx >= BULK_BYTES_PER_MIN
    above = ratio >= ABOVE_USUAL and tx >= NOTABLE_BYTES_PER_MIN
    outside = f[_I["external_ratio"]] >= OUTSIDE_RATIO or new_dest
    if approved:
        return Verdict.NORMAL
    if far and outside:
        return Verdict.HIGH_RISK
    if (far or over_judge or (above and (new_dest or kind in QUIET_KINDS))
            or f[_I["conn_rate"]] >= MANY_NEW_CONNECTIONS):
        return Verdict.REVIEW
    return Verdict.NORMAL


def prompt_criteria() -> str:
    """LLM 감사의 역할 글에 넣을 기준 문장 (영어). 위 숫자에서 만들어 서로 어긋나지 않게 합니다."""
    return (
        f"- HIGH_RISK: data is likely being taken out. All three together: upload far above usual "
        f"(tx_vs_usual of {FAR_ABOVE_USUAL:g} or more AND tx_bytes_per_min of {BULK_BYTES_PER_MIN} or more), "
        f"going outside the home (external_ratio of {OUTSIDE_RATIO:g} or more, or new_destinations of 1 or more), "
        f"and user_approved=0.\n"
        f"- REVIEW: unusual but not clearly an attack. Any one of: upload far above usual without going outside; "
        f"a noticeable increase (tx_vs_usual of {ABOVE_USUAL:g} or more AND tx_bytes_per_min of "
        f"{NOTABLE_BYTES_PER_MIN} or more) together with new_destinations of 1 or more, or on a device_kind "
        f"that is normally quiet (plug, light, sensor, fake_plug); new_connections_per_min of "
        f"{MANY_NEW_CONNECTIONS:g} or more; or two measurements that disagree "
        f"(judge_measured_bytes_per_sec above judge_limit_bytes_per_sec while tx_vs_usual looks normal).\n"
        f"- NORMAL: matches usual behaviour, or user_approved=1."
    )
