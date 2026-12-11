"""행정 AI 의 클라우드 키를 쉽게 넣는 일.

두 곳에서 씁니다.
  - 맥미니: sudo bash deploy/macos/companionctl.sh set-key
    키를 가려서 받고, Anthropic 에 한 번 물어 맞는 키인지 확인한 뒤 /etc/companion/exec.env 에 넣고 행정을 다시 켭니다.
  - 데모(python -m companion demo): 시작할 때 키를 묻고, 원하면 맥의 키체인에 넣어 두어 다음부터 묻지 않습니다.

키는 표준 입력으로만 받습니다. 명령줄 인자에 두면 ps 와 셸 기록에 남기 때문입니다.
화면, 로그 어디에도 키 전체를 찍지 않습니다(끝 네 글자만 보여 줍니다).
맥 키체인은 macOS 의 security 명령으로 다룹니다. 키를 넣을 때도 인자가 아니라 security -i 의 표준 입력으로 넘깁니다.

실제 맥에서는 아직 돌려 보지 못했습니다(키체인 부분).
"""

from __future__ import annotations

import os
import re
import shutil
import stat
import subprocess
import sys
from typing import Callable, Optional

KEY_RE = re.compile(r"sk-ant-[A-Za-z0-9_\-]{20,400}")
KEYCHAIN_SERVICE = "CompAnIon"
KEYCHAIN_ACCOUNT = "anthropic-api-key"

# check() 가 돌려주는 값과 사람에게 보일 뜻
RESULTS = {
    "ok": "Anthropic accepted the key.",
    "busy": "The key is right, but Anthropic is busy right now (rate limit). It will work in a moment.",
    "rejected": "Anthropic refused this key. Copy it again from console.anthropic.com > API keys.",
    "no_access": "Anthropic knows this key but it may not use the model. Check the key's workspace and billing.",
    "unreachable": "Could not reach Anthropic (no internet, or something is blocking api.anthropic.com).",
    "error": "Anthropic answered with an error. Try again in a minute.",
    "sdk_missing": "The anthropic package is not installed (pip install -r requirements.txt).",
}
GOOD = ("ok", "busy")


def clean(raw: str) -> str:
    """붙여 넣은 글에서 키만 남깁니다: 앞뒤 빈칸, 따옴표, 'ANTHROPIC_API_KEY=' 같은 앞부분을 뗍니다."""
    s = (raw or "").strip()
    if "=" in s and not s.startswith("sk-"):
        s = s.partition("=")[2].strip()
    return s.strip("'\"").strip()


def looks_right(key: str) -> bool:
    return bool(KEY_RE.fullmatch(key or ""))


def tail(key: str) -> str:
    """사람에게 보여 줄 때 쓰는 끝 네 글자."""
    return "…" + key[-4:] if key and len(key) >= 8 else "…"


def check(key: str, timeout: float = 15.0, make_client: Optional[Callable] = None) -> str:
    """Anthropic 에 모델 목록을 한 번 물어 키가 맞는지 봅니다. 돈이 드는 요청이 아닙니다. RESULTS 의 이름을 돌려줍니다."""
    try:
        import anthropic
    except ImportError:
        return "sdk_missing"
    client = make_client(key) if make_client else anthropic.Anthropic(api_key=key, timeout=timeout, max_retries=0)
    try:
        client.models.list(limit=1)
        return "ok"
    except anthropic.AuthenticationError:
        return "rejected"
    except anthropic.PermissionDeniedError:
        return "no_access"
    except anthropic.RateLimitError:
        return "busy"
    except anthropic.APIConnectionError:          # 시간 초과도 여기에 들어온다
        return "unreachable"
    except anthropic.AnthropicError:
        return "error"


def save_env(path: str, key: str, name: str = "ANTHROPIC_API_KEY") -> None:
    """이름=값 파일에서 그 이름의 줄만 바꿉니다(없으면 끝에 더함). 다른 줄, 주석, 소유자, 권한은 그대로 둡니다.

    새 파일을 같은 폴더에 만든 뒤 바꿔 끼우므로, 중간에 멈춰도 반쯤 쓴 파일이 남지 않습니다.
    """
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
        raise ValueError("bad variable name")
    if not looks_right(key):
        raise ValueError("that does not look like an Anthropic key")
    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = f.read().splitlines()
        st = os.stat(path)
    except FileNotFoundError:
        lines, st = [], None
    out, done = [], False
    for ln in lines:
        s = ln.strip()
        if s and not s.startswith("#") and "=" in s and s.partition("=")[0].strip() == name:
            if not done:
                out.append(f"{name}={key}")
                done = True
            continue                              # 같은 이름이 또 있으면 지웁니다(먼저 나온 줄이 이기지 않게)
        out.append(ln)
    if not done:
        out.append(f"{name}={key}")
    tmp = path + ".new"
    try:
        os.unlink(tmp)
    except FileNotFoundError:
        pass
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write("\n".join(out) + "\n")
            f.flush()
            os.fsync(f.fileno())
        if st is not None:
            if hasattr(os, "chown") and os.geteuid() == 0:
                os.chown(tmp, st.st_uid, st.st_gid)
            os.chmod(tmp, stat.S_IMODE(st.st_mode))
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
        raise


# ---- 맥 키체인 (데모용) ----

def keychain_available() -> bool:
    return sys.platform == "darwin" and shutil.which("security") is not None


def keychain_get(run=subprocess.run, account: str = KEYCHAIN_ACCOUNT, valid=None) -> str:
    """키체인에 넣어 둔 데모 키. 없거나 맥이 아니면 빈 글. account 로 항목을 고릅니다(OpenRouter 키는 다른 항목)."""
    valid = valid or looks_right
    if not keychain_available():
        return ""
    try:
        r = run(["security", "find-generic-password", "-s", KEYCHAIN_SERVICE, "-a", account, "-w"],
                capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return ""
    key = clean(r.stdout) if r.returncode == 0 else ""
    return key if valid(key) else ""


def keychain_put(key: str, run=subprocess.run, account: str = KEYCHAIN_ACCOUNT, valid=None) -> bool:
    """키를 키체인에 넣습니다(있으면 바꿈). 키는 인자가 아니라 표준 입력으로 넘깁니다."""
    valid = valid or looks_right
    if not keychain_available() or not valid(key) or not re.fullmatch(r"[a-z0-9\-]{1,40}", account):
        return False
    line = f"add-generic-password -U -s {KEYCHAIN_SERVICE} -a {account} -l {KEYCHAIN_SERVICE} -w {key}\n"
    try:
        r = run(["security", "-i"], input=line, capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return False
    return r.returncode == 0 and keychain_get(run, account, valid) == key


def keychain_forget(run=subprocess.run, account: str = KEYCHAIN_ACCOUNT) -> bool:
    if not keychain_available():
        return False
    try:
        r = run(["security", "delete-generic-password", "-s", KEYCHAIN_SERVICE, "-a", account],
                capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return False
    return r.returncode == 0


# ---- python -m companion api-key ... (companionctl.sh set-key 가 부름) ----

def cli(args, stdin=None, out=print) -> int:
    """api-key check: 표준 입력의 키를 확인. api-key save --env-file F: 표준 입력의 키를 F 에 넣음.

    끝 번호: 0 됨, 2 키 모양이 아님, 3 Anthropic 이 거절, 4 확인하지 못함(인터넷 등).
    """
    stdin = stdin or sys.stdin
    key = clean(stdin.readline())
    if not looks_right(key):
        out("That does not look like an Anthropic API key. It starts with sk-ant- and has no spaces.")
        return 2
    if args.action == "check":
        res = check(key)
        out(f"{RESULTS[res]} (key ending in {tail(key)})")
        if res in GOOD:
            return 0
        return 3 if res in ("rejected", "no_access") else 4
    # save
    name, provider = "ANTHROPIC_API_KEY", "anthropic"
    if args.config and os.path.exists(args.config):
        from .config import load_config
        cfg = load_config(args.config)
        name, provider = cfg.executive.api_key_env, cfg.executive.provider
    save_env(args.env_file, key, name)
    out(f"Saved in {args.env_file} as {name} (key ending in {tail(key)}).")
    if provider != "anthropic":
        out(f"Note: executive.provider is {provider} in {args.config}, so the key is not used until it says anthropic.")
    return 0
