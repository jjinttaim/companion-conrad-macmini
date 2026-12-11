"""행정 키를 넣는 일: 키 모양, 키 파일 한 줄만 바꾸기, Anthropic 답 풀이, 맥 키체인, 데모의 키 고르기."""

from __future__ import annotations

import argparse
import io
import subprocess
import sys

import pytest

from companion import apikey
from companion.demo import SceneAwareBrain, choose_key, demo_config, scene_lines

KEY = "sk-ant-api03-" + "Zx9-" * 20
OTHER = "sk-ant-api03-" + "Qq7_" * 20


def test_clean_takes_the_key_out_of_what_was_pasted():
    for raw in (KEY, f"  {KEY}\n", f'"{KEY}"', f"ANTHROPIC_API_KEY={KEY}", f"export ANTHROPIC_API_KEY='{KEY}'"):
        assert apikey.clean(raw) == KEY, raw
    assert apikey.looks_right(KEY) and not apikey.looks_right("sk-ant-short") and not apikey.looks_right(KEY + " x")
    assert not apikey.looks_right("sk-proj-" + "a" * 40)                    # 다른 회사의 키
    assert apikey.tail(KEY) == "…" + KEY[-4:] and KEY not in apikey.tail(KEY)


def test_save_env_changes_only_that_line(tmp_path):
    f = tmp_path / "exec.env"
    f.write_text("# 주석\nANTHROPIC_API_KEY=\nHA_TOKEN=abc\n# ANTHROPIC_API_KEY=old-comment\nANTHROPIC_API_KEY=dup\n")
    f.chmod(0o400)
    apikey.save_env(str(f), KEY)
    assert f.read_text().splitlines() == ["# 주석", f"ANTHROPIC_API_KEY={KEY}", "HA_TOKEN=abc", "# ANTHROPIC_API_KEY=old-comment"]
    assert oct(f.stat().st_mode & 0o777) == "0o400"                        # 권한은 그대로
    assert not (tmp_path / "exec.env.new").exists()
    new = tmp_path / "fresh.env"
    apikey.save_env(str(new), KEY, "OTHER_NAME")
    assert new.read_text() == f"OTHER_NAME={KEY}\n" and oct(new.stat().st_mode & 0o777) == "0o600"
    with pytest.raises(ValueError):
        apikey.save_env(str(new), "not a key")
    with pytest.raises(ValueError):
        apikey.save_env(str(new), KEY, "BAD NAME")


def _raises(cls):
    anthropic = pytest.importorskip("anthropic")
    err = cls.__new__(cls)                     # 진짜 응답 없이 만든 오류: except 가 종류로만 가르는지 본다

    class Models:
        def list(self, **kw):
            if cls is None:
                return []
            raise err

    class Client:
        models = Models()
    return Client(), anthropic


def test_check_reads_what_anthropic_answered():
    anthropic = pytest.importorskip("anthropic")
    table = [(anthropic.AuthenticationError, "rejected"), (anthropic.PermissionDeniedError, "no_access"),
             (anthropic.RateLimitError, "busy"), (anthropic.APIConnectionError, "unreachable"),
             (anthropic.InternalServerError, "error")]
    for cls, want in table:
        client, _ = _raises(cls)
        assert apikey.check(KEY, make_client=lambda k, c=client: c) == want, cls

    class Fine:
        class models:
            @staticmethod
            def list(**kw):
                return []
    assert apikey.check(KEY, make_client=lambda k: Fine()) == "ok"
    assert set(apikey.GOOD) <= set(apikey.RESULTS)


def test_cli_check_and_save(tmp_path):
    out = []
    ns = argparse.Namespace(action="check", env_file=None, config=None)
    assert apikey.cli(ns, stdin=io.StringIO("hello\n"), out=out.append) == 2
    f = tmp_path / "exec.env"
    f.write_text("HA_TOKEN=abc\n")
    ns = argparse.Namespace(action="save", env_file=str(f), config=None)
    assert apikey.cli(ns, stdin=io.StringIO(KEY + "\n"), out=out.append) == 0
    assert f.read_text() == f"HA_TOKEN=abc\nANTHROPIC_API_KEY={KEY}\n"
    assert not any(KEY in line for line in out) and "ending in …" in out[-1]


class FakeSecurity:
    """macOS security 명령 흉내: 받은 인자와 표준 입력을 적어 둔다."""

    def __init__(self):
        self.calls, self.saved = [], ""

    def __call__(self, argv, input=None, **kw):
        self.calls.append((list(argv), input))
        if argv[1] == "-i":
            self.saved = input.split(" -w ", 1)[1].strip()
            return subprocess.CompletedProcess(argv, 0, "security> ", "")
        if argv[1] == "find-generic-password":
            return subprocess.CompletedProcess(argv, 0 if self.saved else 44, self.saved + "\n" if self.saved else "", "")
        if argv[1] == "delete-generic-password":
            had, self.saved = bool(self.saved), ""
            return subprocess.CompletedProcess(argv, 0 if had else 44, "", "")
        raise AssertionError(argv)


def test_keychain_gets_the_key_on_stdin_only(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(apikey.shutil, "which", lambda name: "/usr/bin/" + name)
    sec = FakeSecurity()
    assert apikey.keychain_get(sec) == ""
    assert apikey.keychain_put(KEY, sec) and apikey.keychain_get(sec) == KEY
    assert all(KEY not in " ".join(argv) for argv, _ in sec.calls)          # 인자에는 키가 없다
    assert any(stdin and KEY in stdin for _, stdin in sec.calls)
    assert not apikey.keychain_put("not a key", sec)
    assert apikey.keychain_forget(sec) and apikey.keychain_get(sec) == ""
    monkeypatch.setattr(sys, "platform", "linux")
    assert apikey.keychain_get(sec) == "" and not apikey.keychain_put(KEY, sec)


def pick(no_key=False, environ=None, interactive=True, typed="", yes=True, kc=None, result="ok"):
    said, kc = [], kc if kc is not None else {}
    asked = []
    key, source = choose_key(
        no_key, environ or {}, interactive,
        ask=lambda q: (asked.append(q), typed)[1], ask_yes=lambda q: (asked.append(q), yes)[1], out=said.append,
        kc_get=lambda: kc.get("key", ""), kc_put=lambda k: kc.__setitem__("key", k) or True,
        kc_ready=lambda: True, check=lambda k: result)
    return key, source, said, asked, kc


def test_demo_picks_a_key_from_the_environment_the_keychain_or_asks():
    assert pick(no_key=True, environ={"ANTHROPIC_API_KEY": KEY})[:2] == ("", "off")
    assert pick(environ={"ANTHROPIC_API_KEY": KEY}, kc={"key": OTHER})[:2] == (KEY, "environment")
    key, source, _, asked, _ = pick(kc={"key": OTHER})
    assert (key, source, asked) == (OTHER, "keychain", [])                   # 넣어 둔 키가 있으면 묻지 않는다
    key, source, said, asked, kc = pick(typed=f"  {KEY}\n")
    assert (key, source, kc["key"]) == (KEY, "typed", KEY) and len(asked) == 2
    assert pick(typed=KEY, yes=False)[4] == {}                              # 저장은 물어보고 한다
    assert pick(typed="")[:2] == ("", "skipped")
    assert pick(typed="hello")[:2] == ("", "bad")
    assert pick(interactive=False)[:2] == ("", "none")                       # 터미널이 아니면 묻지 않는다
    key, source, said, _, _ = pick(kc={"key": OTHER}, result="rejected")
    assert (key, source) == ("", "refused") and any("--forget-key" in s for s in said)
    key, source, said, _, _ = pick(typed=KEY, result="unreachable")
    assert key == KEY and any("falls back to the stand-in" in s for s in said)
    assert all(KEY not in s for s in pick(typed=KEY)[2])


def test_scene_lines_go_to_the_stand_in_and_the_rest_to_the_model(tmp_path):
    cfg = demo_config(str(tmp_path))
    lines = scene_lines(cfg)
    assert lines == {"What is the status?", "Turn on the desk lamp.", "Show me the Living room camera."}

    class Brain:
        def __init__(self, name):
            self.name, self.heard = name, []

        def respond(self, text, toolbox):
            self.heard.append(text)
            return self.name

        def context_text(self):
            return "ctx-" + self.name

    real, stand_in = Brain("real"), Brain("stand-in")
    b = SceneAwareBrain(real, stand_in, lines)
    assert b.respond("Turn on the desk lamp.", None) == "stand-in"
    assert b.respond("turn on the desk lamp please", None) == "real"
    assert b.context_text() == "ctx-real" and b.name == "real"


def test_demo_forget_key_off_a_mac(monkeypatch, capsys):
    from companion.__main__ import main
    monkeypatch.setattr(sys, "platform", "linux")
    assert main(["demo", "--forget-key"]) == 0
    assert "no saved key" in capsys.readouterr().out
