#!/usr/bin/env python3
"""기기 안 감사 A(Ollama)의 Modelfile 을 만듭니다.

    python tools/make_modelfile.py > ../deploy/ollama/Modelfile
    python tools/make_modelfile.py --base qwen3.5:2b        # 더 큰 모델로 시험할 때
    python tools/make_modelfile.py --check ../deploy/ollama/Modelfile   # 들어 있는 파일이 코드와 같은지 확인

역할 글은 코드(companion/audit/llm_audit.py 의 SYSTEM_PROMPT)에서 그대로 가져옵니다. 판정 기준은
companion/audit/rule.py 한 곳에만 있고, 그 값이 바뀌면 이 파일을 다시 만들어야 합니다 (시험이 알려 줍니다).
학습(파인튜닝)은 하지 않습니다. 기본 모델에 역할 글과 답 길이만 정해 줍니다.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from companion.audit.llm_audit import SYSTEM_PROMPT  # noqa: E402

DEFAULT_BASE = "qwen3.5:0.8b"


def modelfile(base: str = DEFAULT_BASE) -> str:
    if '"""' in SYSTEM_PROMPT:
        raise ValueError("the role text holds three quotes in a row, so it cannot go into a Modelfile")
    return (
        "# CompAnIon on-device audit A. This file is made by pi/tools/make_modelfile.py. Do not edit it by hand.\n"
        "#   ollama pull " + base + "\n"
        "#   ollama create companion-audit -f Modelfile\n"
        "# The input is only numbers and fixed words, and the answer is one word: NORMAL, REVIEW or HIGH_RISK.\n"
        f"FROM {base}\n"
        "PARAMETER temperature 0\n"
        "PARAMETER num_predict 16\n"
        f'SYSTEM """{SYSTEM_PROMPT}"""\n'
    )


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="make the Ollama Modelfile for audit A")
    ap.add_argument("--base", default=DEFAULT_BASE, help=f"base model (default: {DEFAULT_BASE})")
    ap.add_argument("--check", metavar="FILE", help="only check that this file matches what the code makes now")
    a = ap.parse_args(argv)
    text = modelfile(a.base)
    if a.check:
        with open(a.check, "r", encoding="utf-8") as f:
            same = f.read() == text
        print("same" if same else f"different: make it again with python tools/make_modelfile.py > {a.check}")
        return 0 if same else 1
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
