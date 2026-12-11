"""판정 기준(rule.py): 문서에 적은 기준이 코드에서 그대로 나오는지 표로 확인합니다."""

from __future__ import annotations

import pytest

from companion.audit import rule
from companion.audit.features import DeviceWindow
from companion.audit.llm_audit import SYSTEM_PROMPT
from companion.model import DeviceKind, Verdict

N, R, H = Verdict.NORMAL, Verdict.REVIEW, Verdict.HIGH_RISK
CAM, PLUG = DeviceKind.CAMERA, DeviceKind.PLUG


def vec(kind=CAM, usual=350_000, times=1.0, conns=2, outside=2, new_dest=0, new_conns=0, approved=False):
    return DeviceWindow(tx_bytes=usual * times, rx_bytes=100_000, conn_count=conns, new_dest_count=new_dest,
                        external_dest_count=outside, new_conn_count=new_conns, tx_baseline=usual,
                        hour_of_day=12.0, kind=kind, user_approved=approved).to_vector()


@pytest.mark.parametrize("why, kwargs, expected", [
    ("usual", dict(), N),
    ("4 times the usual (uploading a clip), to the usual place", dict(times=4.0), N),
    ("6 times the usual, going outside", dict(times=6.0), H),
    ("40 times the usual, going outside", dict(times=40.0), H),
    ("40 times the usual, but while the person approved", dict(times=40.0, approved=True), N),
    ("40 times the usual, but only inside the home", dict(times=40.0, outside=0), R),
    ("only inside the home, then a place never seen before appears", dict(times=40.0, outside=0, new_dest=1), H),
    ("a little more than usual, and a place never seen before appears", dict(times=2.5, new_dest=1), R),
    ("a place never seen before appears, but the amount is as usual", dict(new_dest=1), N),
    ("suddenly many new connections", dict(new_conns=6), R),
    ("plug, usual", dict(kind=PLUG, usual=2_400), N),
    ("plug at 3 times the usual, but a very small amount", dict(kind=PLUG, usual=2_400, times=3.0), N),
    ("plug at 20 times the usual (48 kB per minute)", dict(kind=PLUG, usual=2_400, times=20.0), R),
    ("plug at 100 times the usual (240 kB per minute), going outside", dict(kind=PLUG, usual=2_400, times=100.0), H),
    ("camera at 3 times the usual, to the usual place", dict(times=3.0), N),
])
def test_rule_table(why, kwargs, expected):
    assert rule.rule_verdict(vec(**kwargs)) == expected, why


def test_judge_disagreement_asks_for_review():
    """Pi 가 센 값은 평소 같은데 판사 칩이 전파로 잰 값이 기준을 넘는다: 두 측정이 어긋난 것."""
    assert rule.rule_verdict(vec(), over_judge=True) == R
    assert rule.rule_verdict(vec(approved=True), over_judge=True) == N


def test_explicit_arguments_override_the_vector():
    v = vec(times=40.0)
    assert rule.rule_verdict(v, approved=True) == N
    assert rule.rule_verdict(vec(kind=CAM, usual=2_400, times=20.0), PLUG) == R


@pytest.mark.parametrize("kind", list(DeviceKind))
def test_kind_code_round_trip(kind):
    assert rule.kind_from_code(vec(kind=kind)[10]) == kind


def test_prompt_states_the_same_numbers():
    for value in (rule.FAR_ABOVE_USUAL, rule.BULK_BYTES_PER_MIN, rule.ABOVE_USUAL,
                  rule.NOTABLE_BYTES_PER_MIN, rule.OUTSIDE_RATIO, rule.MANY_NEW_CONNECTIONS):
        assert f"{value:g}" in SYSTEM_PROMPT
