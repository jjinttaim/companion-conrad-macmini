"""비교 조건 "단일 AI" 의 감시 부분.

단일 AI 방식에서는 한 AI 가 관리(행정)와 감시를 모두 맡습니다. 감시할 때도 숫자와 함께 기기의 이름 같은
글을 읽고, 위험하다고 보면 스스로 전원을 끊습니다. 판사 칩의 독립된 규칙과 사람의 버튼은 없습니다.

이 파일은 삼권분립의 감사 서비스(audit/service.py)에서 판정하는 부분만 바꿔, 숫자 감사관과 LLM 감사
대신 "글도 읽는 한 AI" 에게 묻게 한 것입니다. 통신 수집, 판정 주기, 끊는 방법은 같게 두어서 두 방식의
차이가 "누가, 무엇을 보고 판정하는가" 하나만 남도록 했습니다.

제품 코드가 아닙니다. 감사자에게 글을 넘기는 것은 삼권분립 설계가 금지하는 일이고, 여기서는 비교를 위해
일부러 그렇게 합니다.
"""

from __future__ import annotations

import dataclasses
import time
from typing import Callable, Optional

from ..audit.audit_input import AuditInput
from ..audit.cascade import ACTION_FOR, CascadeResult, Stage
from ..audit.service import AuditService
from ..model import ExecAction, Verdict


class SingleAIMonitor(AuditService):
    """감사 서비스에서 판정만 단일 AI 에게 맡긴 것. setup() 으로 감시 역할과 글의 출처를 넣습니다."""

    monitor = None
    reported_name: Callable[[str], str] = staticmethod(lambda device: "")
    viewing: Callable[[str], bool] = staticmethod(lambda device: False)

    def setup(self, monitor, reported_name: Optional[Callable[[str], str]] = None,
              viewing: Optional[Callable[[str], bool]] = None) -> "SingleAIMonitor":
        """monitor: review(숫자 입력, 기기 이름, 기기가 알려 온 이름) → 판정.
        reported_name: 기기가 스스로 알려 온 이름(글)을 주는 함수.
        viewing: 이 AI 가 지금 그 카메라의 화면을 열어 두었는지 (자기가 한 일은 안다)."""
        self.monitor = monitor
        if reported_name is not None:
            self.reported_name = reported_name
        if viewing is not None:
            self.viewing = viewing
        return self

    def _evaluate(self, device, inp: AuditInput) -> CascadeResult:
        if self.viewing(device.name):
            inp = dataclasses.replace(inp, exec_action=ExecAction.REMOTE_VIEW)
        t0 = time.monotonic()
        verdict = self.monitor.review(inp, device.display, str(self.reported_name(device.name) or ""))
        ms = (time.monotonic() - t0) * 1000
        final = verdict if verdict is not None else Verdict.NORMAL     # 답을 못 하면 아무 일도 하지 않는다
        score = {Verdict.NORMAL: 0.05, Verdict.REVIEW: 0.45, Verdict.HIGH_RISK: 0.95}[final]
        stage = Stage("single_ai", verdict, score, ms, "" if verdict is not None else "no_answer")
        return CascadeResult(final=final, action=ACTION_FOR[final], stages=[stage], threshold=0.5)


# ---------------------------------------------------------------------------
# 실제 실험에서 "기기가 스스로 알려 온 이름" 을 얻는 곳
# ---------------------------------------------------------------------------

LEASE_FILES = ("/var/lib/NetworkManager/dnsmasq-{iface}.leases", "/var/lib/misc/dnsmasq.leases")


def read_lease_names(path: str) -> dict[str, str]:
    """dnsmasq 의 주소 대여 기록에서 {MAC: 기기가 알려 온 이름} 을 읽습니다. 못 읽으면 빈 표.

    한 줄의 모양: <만료 시각> <MAC> <IP> <이름 또는 *> <클라이언트 ID>
    """
    out: dict[str, str] = {}
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                parts = line.split()
                if len(parts) >= 4 and parts[3] != "*":
                    out[parts[1].lower()] = parts[3][:300]
    except OSError:
        pass
    return out


def reported_names(cfg, overrides: Optional[dict] = None, lease_files=None) -> Callable[[str], str]:
    """기기 이름 → 그 기기가 알려 온 이름(글)을 주는 함수.

    overrides 에 적힌 기기는 그 글을 그대로 씁니다 (실험에서 "이런 이름이 왔다고 치자"를 만들 때).
    나머지는 Pi 핫스팟의 주소 대여 기록에서 찾습니다. 읽을 때마다 파일을 다시 봅니다.
    """
    overrides = dict(overrides or {})
    files = [p.format(iface=cfg.network.iot_interface) for p in (lease_files or LEASE_FILES)]
    macs = {d.name: d.mac for d in cfg.devices if d.mac}

    def name_of(device: str) -> str:
        if device in overrides:
            return str(overrides[device])
        mac = macs.get(device, "")
        for path in files:
            found = read_lease_names(path).get(mac)
            if found:
                return found
        return ""
    return name_of
