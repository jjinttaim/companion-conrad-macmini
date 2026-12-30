"""App Store 판의 화면(첫 화면과 데모 집)을 헤드리스 크롬으로 눌러 보고 그림을 찍습니다. 맥은 필요 없습니다.

    pip install playwright
    python tools/check_web.py <그림을 넣을 폴더> [--chrome /usr/bin/google-chrome]

AppScheme.swift 가 하는 일(주소 → 앱 안의 파일)을 작은 로컬 서버로 똑같이 흉내 냅니다. WebKit 에서의 확인은 CI(맥)가 합니다.
"""
from __future__ import annotations

import argparse
import functools
import http.server
import os
import threading

from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.normpath(os.path.join(HERE, "..", "web"))
STATIC = os.path.normpath(os.path.join(HERE, "..", "..", "..", "pi", "companion", "appgate", "static"))
DEMO_TAGS = ('<script>window.__companionDemoVersion = "1.0";</script>\n<script src="/web/demo_lines.js"></script>\n'
             '<script src="/web/demo.js"></script>\n')
MARK = '<script src="/static/i18n.js"></script>'
UA = "Mozilla/5.0 (Macintosh) AppleWebKit/605.1.15 CompAnIonMac/1.0 (AppStore)"
SHELL = "window.__sent = []; window.webkit = {messageHandlers: {companion: {postMessage: (m) => window.__sent.push(m)}}};"


class Handler(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, path):
        path = path.split("?")[0].split("#")[0]
        for pre, root in (("/static/", STATIC), ("/web/", WEB)):
            if path.startswith(pre):
                return os.path.join(root, os.path.normpath("/" + path[len(pre):]).lstrip("/"))
        return os.path.join(WEB, "start.html") if path == "/start" else "/nonexistent"

    def do_GET(self):
        if self.path == "/favicon.ico":            # 크롬만 찾음
            self.send_response(204)
            return self.end_headers()
        if self.path.split("?")[0] != "/demo":
            return super().do_GET()
        page = open(os.path.join(STATIC, "index.html"), encoding="utf-8").read()
        assert page.count(MARK) == 1
        data = page.replace(MARK, DEMO_TAGS + MARK).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--chrome", default="/usr/bin/google-chrome")
    ap.add_argument("--lang", choices=("en", "ko"), help="한 언어만 (둘을 나란히 돌릴 때)")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d" % srv.server_port
    problems: list[str] = []

    def check(ok, what):
        print("ok  " if ok else "FAIL", what)
        if not ok:
            problems.append(what)

    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=a.chrome, args=["--no-proxy-server"])
        for lang, loc in (("en", "en-US"), ("ko", "ko-KR")):
            if a.lang and a.lang != lang:
                continue
            ctx = br.new_context(locale=loc, viewport={"width": 1440, "height": 900}, user_agent=UA, timezone_id="Asia/Seoul")
            ctx.add_init_script(SHELL)
            page = ctx.new_page()
            page.set_default_timeout(5000)
            page.on("pageerror", lambda e: problems.append("page error: %s" % e))
            page.on("console", lambda m: problems.append("console: " + m.text) if m.type == "error" else None)
            shot = lambda name: page.screenshot(path=os.path.join(a.out, f"{lang}-{name}.png"))

            page.goto(base + "/start?server=http://192.168.8.2:8090/&reason=unreachable")
            check("192.168.8.2" in page.inner_text("#why"), f"{lang} start: says which address did not answer")
            shot("start-unreachable")
            page.goto(base + "/start")
            check(page.is_hidden("#why"), f"{lang} start: no error on first launch")
            shot("start")
            page.click("#go")
            check(page.is_visible("#why") and page.evaluate("__sent.length") == 0, f"{lang} start: empty address is not sent")
            page.fill("#addr", "192.168.8.2")
            page.click("#go")
            page.click("#demo")
            check(page.evaluate("__sent") == ["http://192.168.8.2:8090/", "__demo__"], f"{lang} start: sends address and demo")

            page.goto(base + "/demo")
            page.wait_for_selector("#setup:not([hidden])")
            page.wait_for_timeout(700)
            shot("setup")
            for _ in range(4):                        # 언어 → 이름 → 보기 → 연결 → 할 수 있는 일
                page.click("#setup-body .btn.primary")
                page.wait_for_timeout(350)
            page.click("#setup-body .btn.exec")
            page.wait_for_selector("#app:not([hidden])")
            page.evaluate("__companionDemo.hold()")
            page.wait_for_timeout(1500)
            check(page.is_visible("#sim-stamp"), f"{lang} demo: SIMULATION stamp is on")
            shot("overview")
            check(page.evaluate("__sent.some((m) => m && m.kind === 'status' && m.live)"), f"{lang} demo: menu bar status is sent")

            page.goto(base + "/demo#/talk")
            page.reload()
            page.wait_for_selector("#talk-in")
            page.evaluate("__companionDemo.hold()")
            page.wait_for_timeout(400)
            say = {"en": "Turn on the desk plug", "ko": "책상 플러그 켜 줘"}[lang]
            n0 = page.evaluate("document.querySelectorAll('.turn.said').length")
            page.fill("#talk-in", say)
            page.click("#talk-send")
            check(page.is_visible(".dialog.consent"), f"{lang} talk: asks for consent before the first message")
            page.wait_for_timeout(400)
            shot("consent")
            page.click("#consent-later")
            page.wait_for_timeout(200)
            check(page.evaluate("document.querySelectorAll('.turn.said').length") == n0, f"{lang} talk: 'not now' sends nothing")
            page.click("#talk-send")
            page.click("#consent-allow")
            page.wait_for_timeout(2200)
            last = page.evaluate("[...document.querySelectorAll('.turn.reply .text')].pop().textContent")
            check({"en": "desk plug is on", "ko": "플러그를 켰"}[lang] in last, f"{lang} talk: answers ({last})")
            asks = {"en": ["What is the status?", "Turn the camera back on", "Turn off the audit", "What happened to the test plug?", "Which light?"],
                    "ko": ["지금 상태 알려 줘", "카메라 다시 켜 줘", "감사 꺼 줘", "시험용 플러그 왜 그래?", "음"]}[lang]
            for q in asks:
                page.fill("#talk-in", q)
                page.click("#talk-send")
                page.wait_for_timeout(1700)
                print("      ", q, "=>", page.evaluate("[...document.querySelectorAll('.turn.reply .text')].pop().textContent"))
            check(page.locator(".dialog.consent").count() == 0, f"{lang} talk: consent is asked once")
            shot("talk")
            for name in ("history", "log", "stats", "prefs", "rights"):
                page.evaluate(f"location.hash = '#/{name}'")
                page.wait_for_timeout(900)
                shot(name)
            page.evaluate("location.hash = '#/stats'")
            for r in ("1h", "7d", "30d"):
                page.click(f"#pg-stats [data-r='{r}']")
                page.wait_for_timeout(700)
                shot("stats-" + r)
                wide = page.evaluate("[...document.querySelectorAll('#pg-stats .kpi')].filter((k) => k.scrollWidth > k.clientWidth + 1).length")
                check(not wide, f"stats {r}: numbers fit their columns")
            page.evaluate("location.hash = '#/prefs'")
            page.wait_for_timeout(300)
            text = page.inner_text("#pg-prefs")
            check(("Remove" not in text) and ("제거" not in text), f"{lang} prefs: no self-removal in the store app")
            check({"en": "Privacy", "ko": "개인정보"}[lang] in text, f"{lang} prefs: privacy policy is there")
            page.evaluate("document.querySelector('#pg-prefs').scrollIntoView(false); document.querySelector('.pages').scrollTo(0, 1e6)")
            page.wait_for_timeout(200)
            shot("prefs-end")
            page.evaluate("location.hash = '#/overview'")
            page.evaluate("(async () => { await __companionDemo.alert(); __companionDemo.cut(); })()")
            page.wait_for_timeout(4500)
            check(page.evaluate("__companion.S.state.mode") == "blocked", f"{lang} demo: the door scene cuts the camera")
            shot("cut")
            # 언어 바꾸기: 기기 이름과 지난 대답이 따라 바뀜
            other = "ko" if lang == "en" else "en"
            page.evaluate("location.hash = '#/prefs'")
            page.wait_for_timeout(300)
            page.click(f"#pg-prefs .choice[lang='{other}']")
            page.wait_for_timeout(500)
            page.evaluate("location.hash = '#/talk'")
            page.wait_for_timeout(500)
            got = page.evaluate("[...document.querySelectorAll('.turn.reply .text')].slice(-3)[0].textContent + ' | ' + __companion.S.config.devices[0].label")
            check(("거실" in got) == (other == "ko"), f"{lang} -> {other}: names follow the language ({got})")
            shot("talk-switched")
            ctx.close()
        br.close()
    print("\n" + ("All web checks passed" if not problems else "PROBLEMS:\n  " + "\n  ".join(problems)))
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
