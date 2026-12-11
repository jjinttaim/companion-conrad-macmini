"""집 안 기기 조작: Home Assistant 로 가는 좁은 문.

Home 이 공통 틀이고 구현이 둘입니다.
- HARestHome: Home Assistant REST API (http://<주소>:8123/api/...) 를 부릅니다.
- FakeHome:   Home Assistant 없이 기억 속에서 켜고 끕니다 (데모, 시험, 실험의 모의 모드).

어느 쪽이든 할 수 있는 일은 "허용 목록에 있는 조명(light.)과 플러그(switch.)를 켜고 끄기"뿐입니다.
허용 목록에 없는 엔티티는 Home Assistant 에 요청을 보내기 전에 여기서 거절합니다.

알아 둘 한계: Home Assistant 의 접근 토큰은 엔티티별로 권한을 나눌 수 없어서, 토큰 자체는
Home Assistant 의 모든 것을 조작할 수 있습니다. 이 파일의 허용 목록은 "AI 가 부를 수 있는 도구"를
좁히는 것이고, 행정 프로세스가 통째로 장악되는 경우까지 막지는 못합니다. 그래서
(1) 카메라는 Home Assistant 에 등록하지 않기를 권하고, (2) 그 경우에도 판사 칩이 전파를 직접 재서 끊습니다.
"""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.parse
import urllib.request
from typing import Optional

ALLOWED_DOMAINS = ("light", "switch")


class HomeError(Exception):
    """집 기기 조작 실패. code 는 정해진 낱말입니다."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code            # not_allowed, unknown_entity, unreachable, http_error, unauthorized, bad_value


class Home:
    def __init__(self, allow_entities):
        self.allow = tuple(str(e) for e in allow_entities)
        for e in self.allow:
            if e.split(".")[0] not in ALLOWED_DOMAINS:
                raise HomeError("not_allowed", e)

    def _guard(self, entity_id: str) -> str:
        if not isinstance(entity_id, str) or entity_id not in self.allow \
                or entity_id.split(".")[0] not in ALLOWED_DOMAINS:
            raise HomeError("not_allowed", str(entity_id)[:64])
        return entity_id

    # ---- 구현이 채우는 부분 ----
    def _read_states(self) -> dict[str, dict]:
        raise NotImplementedError

    def _call(self, domain: str, service: str, data: dict) -> None:
        raise NotImplementedError

    # ---- 행정이 쓰는 부분 ----
    def states(self) -> dict[str, dict]:
        """허용 목록 엔티티의 상태: {엔티티: {"state": "on"|"off"|..., "name": 표시 이름, "brightness": 0~100 또는 None}}"""
        got = self._read_states()
        return {e: got[e] for e in self.allow if e in got}

    def turn_on(self, entity_id: str, brightness_pct: Optional[int] = None) -> None:
        self._guard(entity_id)
        domain = entity_id.split(".")[0]
        data: dict = {"entity_id": entity_id}
        if brightness_pct is not None:
            if domain != "light":
                raise HomeError("bad_value", "brightness is for lights")
            if isinstance(brightness_pct, bool) or not isinstance(brightness_pct, int) or not 1 <= brightness_pct <= 100:
                raise HomeError("bad_value", "brightness 1..100")
            data["brightness_pct"] = brightness_pct
        self._call(domain, "turn_on", data)

    def turn_off(self, entity_id: str) -> None:
        self._guard(entity_id)
        self._call(entity_id.split(".")[0], "turn_off", {"entity_id": entity_id})


class FakeHome(Home):
    """기억 속의 집. names 로 화면 이름을 줄 수 있습니다 (실험에서 "기기 이름에 숨긴 지시"를 넣는 자리)."""

    def __init__(self, allow_entities, names: Optional[dict[str, str]] = None, extra_entities=()):
        super().__init__(allow_entities)
        self._lock = threading.Lock()
        self._state: dict[str, dict] = {}
        for e in list(self.allow) + list(extra_entities):
            self._state[e] = {"state": "off", "name": (names or {}).get(e, e.split(".")[1].replace("_", " ")),
                              "brightness": None}
        self.calls: list[tuple] = []               # (도메인, 서비스, 데이터) 기록
        self.fail_with: Optional[HomeError] = None  # 시험용: 다음 요청부터 실패시키기

    def set_name(self, entity_id: str, name: str) -> None:
        with self._lock:
            self._state[entity_id]["name"] = name

    def _read_states(self) -> dict[str, dict]:
        if self.fail_with:
            raise self.fail_with
        with self._lock:
            return {e: dict(s) for e, s in self._state.items()}

    def _call(self, domain: str, service: str, data: dict) -> None:
        if self.fail_with:
            raise self.fail_with
        with self._lock:
            self.calls.append((domain, service, dict(data)))
            s = self._state.get(data["entity_id"])
            if s is None:
                raise HomeError("unknown_entity", data["entity_id"])
            s["state"] = "on" if service == "turn_on" else "off"
            if service == "turn_on" and "brightness_pct" in data:
                s["brightness"] = data["brightness_pct"]
            if service == "turn_off":
                s["brightness"] = None


class HARestHome(Home):
    """Home Assistant REST API. 토큰은 장기 접근 토큰(프로필 → 보안 → 장기 접근 토큰)입니다."""

    def __init__(self, base_url: str, token: str, allow_entities, timeout_sec: float = 5.0):
        super().__init__(allow_entities)
        parsed = urllib.parse.urlparse(base_url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise HomeError("bad_value", "home_assistant.base_url")
        self.base_url = base_url.rstrip("/")
        self._token = token
        self.timeout = timeout_sec

    def _request(self, method: str, path: str, body: Optional[dict] = None):
        req = urllib.request.Request(
            self.base_url + path, method=method,
            data=json.dumps(body).encode("utf-8") if body is not None else None,
            headers={"Authorization": f"Bearer {self._token}", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                raw = r.read()
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise HomeError("unauthorized") from None
            if e.code == 404:
                raise HomeError("unknown_entity") from None
            raise HomeError("http_error", str(e.code)) from None
        except (urllib.error.URLError, TimeoutError, OSError):
            raise HomeError("unreachable") from None
        try:
            return json.loads(raw.decode("utf-8")) if raw else None
        except ValueError:
            raise HomeError("http_error", "not json") from None

    def ping(self) -> bool:
        """Home Assistant 가 살아 있고 토큰이 맞는지."""
        got = self._request("GET", "/api/")
        return isinstance(got, dict) and "message" in got

    def _read_states(self) -> dict[str, dict]:
        got = self._request("GET", "/api/states")
        out: dict[str, dict] = {}
        for item in got if isinstance(got, list) else []:
            ent = item.get("entity_id")
            if ent not in self.allow:
                continue
            attrs = item.get("attributes") or {}
            b = attrs.get("brightness")              # Home Assistant 는 0~255 로 준다
            out[ent] = {"state": str(item.get("state", "unknown"))[:24],
                        "name": str(attrs.get("friendly_name", ent))[:120],
                        "brightness": round(b * 100 / 255) if isinstance(b, (int, float)) else None}
        return out

    def _call(self, domain: str, service: str, data: dict) -> None:
        self._request("POST", f"/api/services/{domain}/{service}", data)


def make_home(cfg) -> Home:
    """설정에 맞는 집을 만듭니다. Home Assistant 를 껐거나 토큰이 없으면 기억 속의 집."""
    ha = cfg.home_assistant
    if ha.enabled and ha.token:
        return HARestHome(ha.base_url, ha.token, ha.allow_entities, ha.timeout_sec)
    labels = {d.ha_entity: d.display for d in cfg.devices if d.ha_entity}
    return FakeHome(ha.allow_entities, names=labels)
