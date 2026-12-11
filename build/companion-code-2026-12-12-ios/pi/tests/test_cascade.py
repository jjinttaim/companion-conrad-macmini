"""단계별 감사 시험: 의견을 합치는 규칙과, 누구를 언제 부르는지."""

from __future__ import annotations

import random

import pytest

from companion.audit.audit_input import AuditInput
from companion.audit.cascade import Cascade, combine
from companion.audit.llm_audit import ScriptedAuditor
from companion.audit.number_auditor import AuditResult
from companion.model import DeviceKind, Verdict

N, R, H = Verdict.NORMAL, Verdict.REVIEW, Verdict.HIGH_RISK


@pytest.mark.parametrize("number,opinions,expected", [
    # 숫자 감사관이 위험이면 LLM 이 뭐라 하든 위험
    (H, [], H), (H, [N, N], H),
    # 검토: LLM 이 위험이라 하고 아무도 정상이라 하지 않으면 위험
    (R, [H], H), (R, [H, H], H), (R, [H, R], H), (R, [R, H], H), (R, [None, H], H),
    # 검토: 의견이 갈리면 사람에게 묻는다
    (R, [H, N], R),
    # 검토: LLM 은 판정을 낮추지 못한다
    (R, [N], R), (R, [N, N], R), (R, [R], R), (R, [], R), (R, [None, None], R),
    # 정상(무작위 점검): LLM 혼자서는 전원을 끊지 못한다
    (N, [H], R), (N, [R], N), (N, [N], N), (N, [], N), (N, [None], N),
])
def test_combine_table(number, opinions, expected):
    assert combine(number, opinions) == expected


class FixedNumber:
    """정해 둔 판정을 내는 숫자 감사관 대역."""

    def __init__(self, verdict, score=0.5):
        self.verdict, self.score = verdict, score

    def audit(self, vector):
        assert len(vector) == 12
        return AuditResult(self.verdict, self.score, 0.5, "mlp")


INP = AuditInput(kind=DeviceKind.CAMERA, features=tuple([1.0] * 12))


def test_high_risk_does_not_wait_for_llm():
    a, b = ScriptedAuditor([N], "llm_a"), ScriptedAuditor([N], "llm_b")
    r = Cascade(FixedNumber(H, 0.97), a, b).evaluate(INP)
    assert (r.final, r.action) == (H, "cut")
    assert a.calls == [] and b.calls == []
    assert r.last_auditor == "number" and r.number.score == 0.97


def test_review_goes_to_a_then_b_only_if_a_is_worried():
    a, b = ScriptedAuditor([N], "llm_a"), ScriptedAuditor([H], "llm_b")
    r = Cascade(FixedNumber(R), a, b).evaluate(INP)
    assert (r.final, r.action) == (R, "req")          # A 가 정상이라 해도 검토는 유지
    assert len(a.calls) == 1 and b.calls == []        # 클라우드는 부르지 않음 (비용 절약)

    a, b = ScriptedAuditor([R], "llm_a"), ScriptedAuditor([H], "llm_b")
    r = Cascade(FixedNumber(R), a, b).evaluate(INP)
    assert (r.final, r.action) == (H, "cut")
    assert [s.auditor for s in r.stages] == ["number", "llm_a", "llm_b"]
    assert r.last_auditor == "llm_b"
    # LLM 에게는 숫자 감사관의 판정도 함께 넘어간다
    assert b.calls[0].number_verdict == R


def test_llm_failure_falls_through():
    a, b = ScriptedAuditor([None], "llm_a"), ScriptedAuditor([H], "llm_b")
    r = Cascade(FixedNumber(R), a, b).evaluate(INP)
    assert r.final == H and r.stages[1].error == "timeout"      # A 가 답을 못 해 B 에게 물음
    r = Cascade(FixedNumber(R), ScriptedAuditor([None], "llm_a"), None).evaluate(INP)
    assert (r.final, r.action) == (R, "req") and r.last_auditor == "number"
    r = Cascade(FixedNumber(R)).evaluate(INP)                    # LLM 이 아예 없어도 돈다
    assert (r.final, r.action) == (R, "req")


def test_normal_is_spot_checked_at_the_given_rate():
    a = ScriptedAuditor([H], "llm_a")
    c = Cascade(FixedNumber(N), a, None, spot_check_rate=0.25, rng=random.Random(1))
    results = [c.evaluate(INP) for _ in range(400)]
    checked = len(a.calls)
    assert 70 <= checked <= 130                                  # 약 25%
    assert sum(1 for r in results if r.final == R) == checked    # 점검에서 위험이 나오면 검토로
    assert all(r.action in ("none", "req") for r in results)     # 끊지는 않는다

    never = ScriptedAuditor([H], "llm_a")
    c = Cascade(FixedNumber(N), never, None, spot_check_rate=0.0)
    assert all(c.evaluate(INP).final == N for _ in range(50)) and never.calls == []


def test_rotation_changes_who_goes_first():
    firsts = set()
    for seed in range(20):
        a, b = ScriptedAuditor([R], "llm_a"), ScriptedAuditor([R], "llm_b")
        r = Cascade(FixedNumber(R), a, b, rotate=True, rng=random.Random(seed)).evaluate(INP)
        firsts.add(r.stages[1].auditor)
        assert len(r.stages) == 3
    assert firsts == {"llm_a", "llm_b"}
