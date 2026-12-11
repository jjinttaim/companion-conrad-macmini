"""사건 기록. 덧붙이기만 하는 파일 두 개를 씁니다.

- judge_lines.log : 판사 칩이 보낸 줄을 받은 그대로 (앞에 받은 시각만 붙임). 서명 확인에 씁니다.
- cases.jsonl     : 사람이 읽을 기록. 누가(행정, 감사, 사법) 무엇을 했는지 한 줄에 하나씩.

이 기록은 Pi 에 있으므로 Pi 가 장악되면 지워질 수 있습니다. 판사 칩의 서명(선택 기능)은
"고친 기록"을 가려내 주지만 "지운 기록"까지 되살려 주지는 않습니다.
"""

from __future__ import annotations

import json
import os
import threading
import time
from typing import Optional


class CaseLog:
    def __init__(self, directory: Optional[str], max_bytes: int = 20_000_000):
        self.directory = directory
        self.max_bytes = max_bytes
        self._lock = threading.Lock()
        if directory:
            os.makedirs(directory, exist_ok=True)

    def _append(self, name: str, text: str) -> None:
        if not self.directory:
            return
        path = os.path.join(self.directory, name)
        with self._lock:
            try:
                if os.path.exists(path) and os.path.getsize(path) > self.max_bytes:
                    os.replace(path, path + ".1")          # 가득 차면 한 벌만 남기고 새로 시작
                with open(path, "a", encoding="utf-8") as f:
                    f.write(text + "\n")
            except OSError:
                pass                                        # 기록 실패로 보호 동작이 멈추면 안 된다

    def judge_line(self, raw: str) -> None:
        self._append("judge_lines.log", f"{time.time():.3f} {raw}")

    def case(self, branch: str, kind: str, **fields) -> None:
        rec = {"ts": round(time.time(), 3), "branch": branch, "kind": kind}
        rec.update(fields)
        self._append("cases.jsonl", json.dumps(rec, ensure_ascii=False, sort_keys=True))
