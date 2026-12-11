"""단계별(계단식) 감사: 숫자 감사관 → 기기 안 LLM 감사 A → 클라우드 LLM 감사 B.

싸고 빠른 감사자가 먼저 보고, 이상할 때만 더 비싼 감사자를 부릅니다.

    숫자 감사관 (항상, 수 밀리초)
        위험  → 바로 CUT 요청 (LLM 을 기다리지 않음)
        검토  → LLM 감사 A (Pi 안, 수 초)
                    A 가 정상이라 함        → 검토 유지: REQ (사람에게 묻기)
                    A 가 검토나 위험이라 함 → LLM 감사 B (클라우드, 있을 때만)
                    A 가 답을 못 함         → LLM 감사 B (있을 때만)
        정상  → 가끔(무작위 점검) LLM 하나에게 물어봄

의견을 합치는 규칙은 combine() 한 곳에 있습니다. 기술 기준 문서에서 "미정"인 부분이라
팀이 바꿀 수 있게 따로 뺐고, tests/test_cascade.py 에 표로 시험해 두었습니다.

어떤 결과가 나와도 판사 칩에 보낼 수 있는 것은 CUT(끊어 줘)과 REQ(사람에게 물어봐 줘)뿐입니다.
감사가 틀렸을 때의 최악은 "잘못 끊고, 사람이 버튼으로 되돌리기"입니다.
"""

from __future__ import annotations

import random
import time
from dataclasses import dataclass, field
from typing import Optional

from ..model import Verdict
from .audit_input import AuditInput
from .llm_audit import LLMAuditor, LLMOpinion


def combine(number: Verdict, opinions: list[Optional[Verdict]]) -> Verdict:
    """숫자 감사관의 판정과 LLM 감사들의 의견(없으면 None)을 하나로 합칩니다.

    - 숫자 감사관이 위험이면 위험.
    - 숫자 감사관이 검토이면: LLM 중 누군가 위험이라 하고 아무도 정상이라고 반대하지 않으면 위험,
      그 밖에는 검토. LLM 이 모두 정상이라 해도 검토는 그대로 둡니다 (LLM 은 판정을 낮추지 못함).
    - 숫자 감사관이 정상이면(무작위 점검): LLM 이 위험이라 해도 검토까지만 올립니다
      (LLM 혼자서는 전원을 끊지 못함).
    """
    given = [o for o in opinions if o is not None]
    highs = sum(1 for o in given if o == Verdict.HIGH_RISK)
    normals = sum(1 for o in given if o == Verdict.NORMAL)
    if number == Verdict.HIGH_RISK:
        return Verdict.HIGH_RISK
    if number == Verdict.REVIEW:
        return Verdict.HIGH_RISK if highs >= 1 and normals == 0 else Verdict.REVIEW
    return Verdict.REVIEW if highs >= 1 else Verdict.NORMAL


ACTION_FOR = {Verdict.NORMAL: "none", Verdict.REVIEW: "req", Verdict.HIGH_RISK: "cut"}


@dataclass
class Stage:
    auditor: str                    # number, llm_a, llm_b, rule
    verdict: Optional[Verdict]      # None = 의견 없음
    score: float = 0.0
    latency_ms: float = 0.0
    error: str = ""

    def to_dict(self) -> dict:
        return {"auditor": self.auditor, "verdict": self.verdict.value if self.verdict else None,
                "score": round(self.score, 4), "latency_ms": round(self.latency_ms, 1),
                "error": self.error}


@dataclass
class CascadeResult:
    final: Verdict
    action: str                     # none, req, cut
    stages: list[Stage] = field(default_factory=list)
    threshold: float = 0.0

    @property
    def number(self) -> Stage:
        return self.stages[0]

    @property
    def last_auditor(self) -> str:
        """마지막으로 의견을 낸 감사자 (화면의 감사 칸에 표시)."""
        for s in reversed(self.stages):
            if s.verdict is not None:
                return s.auditor
        return self.stages[0].auditor

    @property
    def latency_ms(self) -> float:
        return sum(s.latency_ms for s in self.stages)


class Cascade:
    """단계별 감사를 한 번 돌립니다.

    number_auditor: MLPClassifier 나 Autoencoder (audit(vector) → AuditResult)
    llm_a, llm_b:   LLM 감사. 없으면 None
    spot_check_rate: 숫자 감사관이 정상이라 한 것 중 LLM 에게도 물어볼 비율 (0~1)
    rotate:         검토 단계에서 A 와 B 중 누가 먼저 볼지 무작위로 바꿉니다 (예측을 어렵게 하는 보조 장치)
    """

    def __init__(self, number_auditor, llm_a: Optional[LLMAuditor] = None,
                 llm_b: Optional[LLMAuditor] = None, spot_check_rate: float = 0.0,
                 rotate: bool = False, rng: Optional[random.Random] = None):
        self.number_auditor = number_auditor
        self.llm_a = llm_a
        self.llm_b = llm_b
        self.spot_check_rate = spot_check_rate
        self.rotate = rotate
        self.rng = rng or random.Random()

    def _ask(self, auditor: LLMAuditor, inp: AuditInput, stages: list[Stage]) -> LLMOpinion:
        op = auditor.audit(inp)
        stages.append(Stage(op.auditor, op.verdict, latency_ms=op.latency_ms, error=op.error))
        return op

    def evaluate(self, inp: AuditInput) -> CascadeResult:
        t0 = time.monotonic()
        nr = self.number_auditor.audit(inp.features)
        stages = [Stage("number", nr.verdict, nr.score, (time.monotonic() - t0) * 1000)]
        # LLM 에게는 숫자 감사관의 판정도 참고로 넘긴다 (이것도 정해진 낱말과 숫자뿐)
        inp = AuditInput(kind=inp.kind, features=inp.features, judge_bps=inp.judge_bps,
                         thresh_bps=inp.thresh_bps, judge_state=inp.judge_state,
                         exec_action=inp.exec_action, number_verdict=nr.verdict,
                         number_score=float(nr.score))
        opinions: list[Optional[Verdict]] = []
        llms = [x for x in (self.llm_a, self.llm_b) if x is not None]

        if nr.verdict == Verdict.REVIEW and llms:
            if self.rotate and len(llms) == 2 and self.rng.random() < 0.5:
                llms.reverse()
            first = self._ask(llms[0], inp, stages)
            opinions.append(first.verdict)
            # 첫 감사자가 "정상"이라고 분명히 답했을 때만 둘째를 부르지 않는다
            if len(llms) == 2 and first.verdict != Verdict.NORMAL:
                opinions.append(self._ask(llms[1], inp, stages).verdict)
        elif nr.verdict == Verdict.NORMAL and llms and self.rng.random() < self.spot_check_rate:
            pick = self.rng.choice(llms) if self.rotate else llms[0]
            opinions.append(self._ask(pick, inp, stages).verdict)

        final = combine(nr.verdict, opinions)
        return CascadeResult(final=final, action=ACTION_FOR[final], stages=stages,
                             threshold=float(nr.threshold))
