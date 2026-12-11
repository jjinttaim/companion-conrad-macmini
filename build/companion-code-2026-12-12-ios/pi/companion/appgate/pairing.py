"""연결 코드와 앱 세션: 같은 집의 사람이 연 앱만 창구에 붙게 합니다.

처음 켜질 때 앱 서비스가 연결 코드 하나(예: K7QF-3MZD-P2XW)를 만들어 자기 폴더에 적어 둡니다.
사람은 맥미니에서 코드를 확인하고(`companionctl.sh app-code`), 앱의 첫 실행 화면에 한 번 입력합니다.
맞으면 앱마다 긴 세션 열쇠를 쿠키로 받습니다. 그 뒤로는 코드를 다시 묻지 않습니다.

- 코드는 32자 중에서 12자(약 60비트)입니다. 틀린 시도는 1분에 5번까지만 받고, 그 뒤로는 잠시 거절합니다.
- 세션 열쇠는 파일에 그대로 두지 않고 SHA-256 값만 둡니다.
- `app-code --new` 는 코드를 바꾸고 모든 앱의 세션을 지웁니다 (모든 앱이 새 코드로 다시 연결해야 함).
- 같은 맥에서 여는 앱도 코드를 거칩니다. 그 맥의 다른 프로그램(예: 감사 서비스)이 앱인 척 행정에게
  글을 보내지 못하게 하려는 것입니다.
- iPhone 앱은 같은 코드를 쓰되, 코드를 그대로 보내지 않고 "코드로 서명한 값"을 보냅니다 (pair_bound, phone.py).
  그 값에는 폰이 본 HTTPS 인증서가 묶여 있어서, 중간에 끼어든 기계는 통과하지 못합니다.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from collections import deque
from typing import Callable, Optional

ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"     # 헷갈리는 I, O, 0, 1 은 뺐습니다
CODE_LEN = 12
FAIL_WINDOW_SEC = 60.0
FAIL_MAX = 5
MAX_SESSIONS = 32
NONCE_MEMORY = 256


def new_code() -> str:
    raw = "".join(secrets.choice(ALPHABET) for _ in range(CODE_LEN))
    return "-".join(raw[i:i + 4] for i in range(0, CODE_LEN, 4))


def normalize(code: str) -> str:
    """사람이 친 코드에서 띄어쓰기와 줄표를 빼고 대문자로 (소문자로 쳐도, 줄표를 빼고 쳐도 맞게)."""
    return "".join(ch for ch in str(code).upper() if ch.isascii() and ch.isalnum())


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class Pairing:
    def __init__(self, directory: Optional[str], now: Callable[[], float] = time.time):
        self.dir = directory
        self.now = now
        self._lock = threading.Lock()
        self._fails: deque = deque()
        self._nonces: deque = deque(maxlen=NONCE_MEMORY)    # 폰 연결에 이미 쓰인 nonce (같은 값 다시 쓰기 막기)
        self._code = ""
        self._sessions: dict[str, dict] = {}
        self._mtime = 0.0
        self._memory_only = not directory
        if directory:
            os.makedirs(directory, exist_ok=True)
            try:
                os.chmod(directory, 0o700)
            except OSError:
                pass
        self._reload(create=True)

    # ------------------------------------------------------------------
    @property
    def _file(self) -> Optional[str]:
        return os.path.join(self.dir, "pairing.json") if self.dir else None

    def _reload(self, create: bool = False) -> None:
        path = self._file
        if path is None:
            if not self._code:
                self._code = new_code()
            return
        try:
            st = os.stat(path)
            if st.st_mtime == self._mtime and self._code:
                return
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self._code = str(data.get("code", ""))
            self._sessions = {k: v for k, v in (data.get("sessions") or {}).items() if isinstance(v, dict)}
            self._mtime = st.st_mtime
        except (OSError, ValueError):
            if create and not os.path.exists(path):
                self._code = new_code()
                self._sessions = {}
                self._save()

    def _save(self) -> None:
        path = self._file
        if path is None:
            return
        tmp = path + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"code": self._code, "sessions": self._sessions}, f, ensure_ascii=False, indent=1)
        os.replace(tmp, path)
        try:
            self._mtime = os.stat(path).st_mtime
        except OSError:
            pass

    # ------------------------------------------------------------------
    @property
    def code(self) -> str:
        with self._lock:
            self._reload()
            return self._code

    def rotate(self) -> str:
        """새 코드를 만들고 모든 세션을 지웁니다."""
        with self._lock:
            self._code = new_code()
            self._sessions = {}
            self._save()
            return self._code

    def retry_after(self) -> float:
        """지금 시도를 받지 않는다면 몇 초 뒤에 다시 받는지 (0 이면 받음)."""
        now = self.now()
        while self._fails and now - self._fails[0] > FAIL_WINDOW_SEC:
            self._fails.popleft()
        if len(self._fails) >= FAIL_MAX:
            return max(1.0, FAIL_WINDOW_SEC - (now - self._fails[0]))
        return 0.0

    def pair(self, code: str, name: str = "") -> tuple[str, str]:
        """(결과, 세션 열쇠). 결과는 ok, wrong_code, too_many_tries 중 하나."""
        with self._lock:
            self._reload()
            if self.retry_after() > 0:
                return "too_many_tries", ""
            if not hmac.compare_digest(normalize(code).encode(), normalize(self._code).encode()):
                self._fails.append(self.now())
                return "wrong_code", ""
            return "ok", self._new_session(name, "Mac", "mac")

    def pair_bound(self, nonce: str, client_proof: str, fingerprint: str, name: str = "") -> tuple[str, str, str]:
        """폰용 연결 (phone.py 의 설명). (결과, 세션 열쇠, 서버의 서명). 결과는 ok, wrong_code, too_many_tries, reused."""
        from .phone import proof

        with self._lock:
            self._reload()
            if self.retry_after() > 0:
                return "too_many_tries", "", ""
            if nonce in self._nonces:
                return "reused", "", ""
            expected = proof(self._code, fingerprint, nonce, "client")
            if not hmac.compare_digest(expected.encode(), str(client_proof).lower().encode()):
                # 코드가 틀렸거나, 폰과 이 서버 사이에 다른 인증서를 내민 기계가 있다 (둘은 구별할 수 없음)
                self._fails.append(self.now())
                return "wrong_code", "", ""
            self._nonces.append(nonce)
            token = self._new_session(name, "iPhone", "phone")
            return "ok", token, proof(self._code, fingerprint, nonce, "server")

    def _new_session(self, name: str, default: str, kind: str) -> str:
        """새 세션 열쇠를 만들어 표에 넣습니다 (잠금을 잡은 채로 부름)."""
        token = secrets.token_urlsafe(32)
        name = " ".join(str(name).split())[:40] or default
        now = round(self.now(), 1)
        self._sessions[_digest(token)] = {"name": name, "created": now, "seen": now, "kind": kind}
        if len(self._sessions) > MAX_SESSIONS:          # 오래 안 쓴 것부터 지운다
            for key, _ in sorted(self._sessions.items(), key=lambda kv: kv[1].get("seen", 0))[:-MAX_SESSIONS]:
                del self._sessions[key]
        self._save()
        return token

    def check(self, token: Optional[str]) -> Optional[dict]:
        """세션 열쇠가 맞으면 그 세션의 정보, 아니면 None."""
        if not token or len(token) > 200:
            return None
        with self._lock:
            self._reload()
            key = _digest(token)
            sess = self._sessions.get(key)
            if sess is None:
                return None
            now = self.now()
            if now - float(sess.get("seen", 0)) > 3600:      # 마지막으로 본 때를 한 시간에 한 번만 적는다
                sess["seen"] = round(now, 1)
                try:
                    self._save()
                except OSError:
                    pass
            return dict(sess)

    def forget(self, token: Optional[str]) -> None:
        if not token:
            return
        with self._lock:
            self._reload()
            if self._sessions.pop(_digest(token), None) is not None:
                self._save()

    def sessions(self) -> list[dict]:
        with self._lock:
            self._reload()
            return sorted((dict(v) for v in self._sessions.values()), key=lambda s: s.get("created", 0))
