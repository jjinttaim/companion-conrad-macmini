"""설치된 맥미니에서 감사를 실험용 옵션(감사자 대역, 기기가 알려 온 이름)과 함께 잠깐 다시 켜기.

라즈베리파이판의 dropin.py 와 같은 일을 맥의 launchd 로 합니다. 받는 옵션과 검사 규칙은 dropin.check_options
그대로라서, 같은 시나리오는 두 판에서 같은 옵션으로 돕니다.

맥에서 감사는 LaunchDaemon (/Library/LaunchDaemons/com.companion.audit.plist) 으로 돕니다. 실험 때는 그 작업을
내리고, 명령 끝에 옵션만 덧붙인 작업 글을 /var/run 아래에 두고 그것을 올립니다.
    - 이름표(Label)가 제품 작업과 같아서, 제품 감사와 실험 감사가 동시에 돌 수 없습니다.
    - 사용자, 그룹, 열쇠 파일, 기록 파일은 제품 작업의 것을 그대로 물려받습니다.
    - /var/run 은 재부팅하면 비워지므로, 끄는 것을 잊어도 다시 켜면 제품 상태로 돌아옵니다.
    - 걸려 있는 동안에는 deploy/macos/check_install_mac.sh 가 PROBLEM 으로 알려 줍니다.

이 파일은 옵션을 검사하고 작업 글(plist)을 만듭니다. 파일을 쓰고 launchctl 을 부르는 일은
deploy/macos/audit_experiment_mac.sh 가 합니다 (root 권한이 필요한 일은 그 스크립트에만 있습니다).

실제 맥에서는 아직 돌려 보지 못했습니다 (docs/VERIFICATION.md section 14).
"""

from __future__ import annotations

import plistlib
from typing import Optional

from .dropin import check_options, extra_args

LABEL = "com.companion.audit"
PRODUCT_PLIST = "/Library/LaunchDaemons/com.companion.audit.plist"
EXPERIMENT_DIR = "/var/run/companion-experiment"
EXPERIMENT_PLIST = EXPERIMENT_DIR + "/com.companion.audit.plist"
# deploy/macos/launchd/com.companion.audit.plist 의 ProgramArguments 와 같아야 합니다 (시험이 확인합니다)
PROGRAM = ["/opt/companion/venv/bin/python", "-m", "companion", "audit", "--config", "/etc/companion/config.yaml"]
MARK_ENV = "COMPANION_EXPERIMENT"        # 실험 작업임을 알아보는 표시 (launchctl print 에서 보입니다)


def describe(standins: dict, reported: dict) -> str:
    return ", ".join([f"{k}={standins[k]}" for k in sorted(standins)]
                     + [f"name of {d} overridden" for d in sorted(reported)])


def audit_job(standins: dict, reported: dict, cfg=None, base: Optional[bytes] = None) -> bytes:
    """감사 작업의 명령 끝에 실험용 옵션을 붙인 plist (XML). 틀린 옵션이면 ValueError.

    base 는 제품 작업의 plist 내용입니다 (설치된 /Library/LaunchDaemons 의 것). 명령이 제품의 것과 다르면
    멈춥니다. 손으로 고친 작업 위에 실험 옵션을 얹으면 무엇이 돌고 있는지 알 수 없게 되기 때문입니다.
    """
    check_options(standins, reported, cfg)
    if base is None:
        raise ValueError("the product job file is needed (--base /Library/LaunchDaemons/com.companion.audit.plist)")
    try:
        job = plistlib.loads(base)
    except Exception as e:
        raise ValueError(f"the product job file is not a property list ({e})") from None
    if not isinstance(job, dict) or job.get("Label") != LABEL:
        raise ValueError(f"the product job file is not the audit job (its Label must be {LABEL})")
    if job.get("ProgramArguments") != PROGRAM:
        raise ValueError("the audit job's command is not the product command (" + " ".join(PROGRAM) + "). "
                         "Run deploy/macos/setup_mac.sh again to put the product job back")
    job["ProgramArguments"] = PROGRAM + extra_args(standins, reported)
    env = dict(job.get("EnvironmentVariables") or {})
    env[MARK_ENV] = describe(standins, reported)
    job["EnvironmentVariables"] = env
    return plistlib.dumps(job, fmt=plistlib.FMT_XML, sort_keys=False)


def applied(text: bytes) -> str:
    """실험 작업의 글에서 "무엇이 걸려 있는지" 한 줄을 꺼냅니다 (status 용). 알아볼 수 없으면 빈 글."""
    try:
        job = plistlib.loads(text)
        return str((job.get("EnvironmentVariables") or {}).get(MARK_ENV, ""))
    except Exception:
        return ""
