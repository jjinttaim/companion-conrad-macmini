"""시험용 가짜 서버: Home Assistant REST 와 Anthropic Messages API 의 모양만 흉내 냅니다.

진짜 서비스의 동작을 보증하지는 않습니다. 우리 코드가 "어떤 주소로, 어떤 머리말과 본문을 보내는지"를
확인하고, 정해 둔 답을 돌려주는 용도입니다.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class _Server:
    def __init__(self):
        self.requests: list[dict] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _handle(self):
                n = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(n) if n else b""
                try:
                    body = json.loads(raw) if raw else None
                except ValueError:
                    body = raw.decode("utf-8", "replace")
                rec = {"method": self.command, "path": self.path, "headers": dict(self.headers), "body": body}
                outer.requests.append(rec)
                status, payload = outer.respond(rec)
                data = json.dumps(payload).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = _handle

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        self._thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self._thread.start()

    def respond(self, rec: dict):
        raise NotImplementedError

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()


class FakeHA(_Server):
    """Home Assistant REST API 흉내: /api/, /api/states, /api/services/<domain>/<service>."""

    TOKEN = "test-long-lived-token"

    def __init__(self):
        self.entities = {
            "light.desk_lamp": {"state": "off", "attributes": {"friendly_name": "Desk lamp"}},
            "switch.desk_plug": {"state": "on", "attributes": {"friendly_name": "Desk plug"}},
            "camera.living": {"state": "idle", "attributes": {"friendly_name": "Living room camera"}},
            "lock.front_door": {"state": "locked", "attributes": {"friendly_name": "Front door"}},
        }
        super().__init__()

    def respond(self, rec):
        if rec["headers"].get("Authorization") != f"Bearer {self.TOKEN}":
            return 401, {"message": "Unauthorized"}
        path = rec["path"]
        if rec["method"] == "GET" and path == "/api/":
            return 200, {"message": "API running."}
        if rec["method"] == "GET" and path == "/api/states":
            return 200, [{"entity_id": e, **v} for e, v in self.entities.items()]
        if rec["method"] == "POST" and path.startswith("/api/services/"):
            _, _, _, domain, service = path.split("/")
            ent = (rec["body"] or {}).get("entity_id")
            if ent not in self.entities or not ent.startswith(domain + "."):
                return 400, {"message": "bad entity"}
            self.entities[ent]["state"] = "on" if service == "turn_on" else "off"
            if "brightness_pct" in rec["body"]:
                self.entities[ent]["attributes"]["brightness"] = round(rec["body"]["brightness_pct"] * 255 / 100)
            return 200, []
        return 404, {"message": "not found"}


def text_block(text: str) -> dict:
    return {"type": "text", "text": text}


def tool_block(name: str, args: dict, id_: str = "toolu_01") -> dict:
    return {"type": "tool_use", "id": id_, "name": name, "input": args}


class FakeAnthropic(_Server):
    """Messages API 흉내. script 에 넣어 둔 답을 요청마다 차례로 돌려줍니다.

    script 항목: (content 블록 목록, stop_reason) 또는 (HTTP 상태 번호, 오류 본문).
    """

    def __init__(self, script):
        self.script = list(script)
        super().__init__()

    def respond(self, rec):
        if rec["path"] != "/v1/messages" or rec["method"] != "POST":
            return 404, {"type": "error", "error": {"type": "not_found_error", "message": "no"}}
        if not self.script:
            return 500, {"type": "error", "error": {"type": "api_error", "message": "script empty"}}
        item = self.script.pop(0)
        if isinstance(item[0], int):
            return item[0], {"type": "error", "error": item[1]}
        content, stop = item
        return 200, {"id": f"msg_{len(self.requests):04d}", "type": "message", "role": "assistant",
                     "model": rec["body"].get("model", ""), "content": content, "stop_reason": stop,
                     "stop_sequence": None, "usage": {"input_tokens": 120, "output_tokens": 30}}
