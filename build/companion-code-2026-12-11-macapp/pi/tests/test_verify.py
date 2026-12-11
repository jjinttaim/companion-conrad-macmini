"""판사 칩 사건 기록의 서명 사슬 확인.

시뮬레이터(보드와 같은 C 코드 + OpenSSL 로 서명)로 기록을 만들고, 고치거나 빼거나 순서를
바꾼 기록이 걸리는지 봅니다. 진짜 보드의 ATECC608 서명은 보드에서 따로 확인해야 합니다.
"""

from __future__ import annotations

import subprocess

import pytest

from companion.judiciary.judge_link import SimJudgeLink
from companion.judiciary.verify import HAVE_CRYPTO, ChainVerifier, chain_digest, verify_lines

pytestmark = pytest.mark.skipif(not HAVE_CRYPTO, reason="cryptography is not installed")


@pytest.fixture
def signed_log(sim_binary, tmp_path):
    """서명이 붙은 기록 한 벌: 차단, 복구, 재부팅, 요청까지."""
    key = tmp_path / "judge_test_key.pem"
    subprocess.run(["openssl", "ecparam", "-name", "prime256v1", "-genkey", "-noout", "-out", str(key)],
                   check=True, capture_output=True)
    j = SimJudgeLink(sim_binary, grace=5, sign_key=str(key), state_file=str(tmp_path / "state.bin"))
    try:
        for name in ("living", "fakeplug", "door"):
            j.set_air(name, 2000)
        j.advance(6000)
        j.set_air("living", 150_000)
        j.advance(4000)
        j.set_air("living", 2000)
        j.press_button()
        j.advance(2000)
        j.reboot()
        j.advance(6000)
        j.request("door")
        j.advance(31_000)
        lines = list(j.lines)
    finally:
        j.close()
    pub = [ln.split(",")[1] for ln in lines if ln.startswith("PUBKEY,")]
    if not pub:
        pytest.skip("the simulator was built without OpenSSL")
    return lines, pub[0]


def test_untouched_log_verifies(signed_log):
    lines, pub = signed_log
    rep = verify_lines(lines, pub)
    assert rep.ok, rep.problems
    assert rep.signed_ok >= 6 and rep.unsigned_events == 0
    assert len(rep.boots) == 2 and rep.boots[1] == rep.boots[0] + 1
    assert any("cut_unapproved_upload" in ln for ln in lines)


def test_log_with_timestamps_from_caselog_verifies(signed_log):
    lines, pub = signed_log
    stamped = [f"1765200000.{i:03d} {ln}" for i, ln in enumerate(lines)]
    assert verify_lines(stamped, pub).ok


def _events(lines):
    return [i for i, ln in enumerate(lines) if ln.startswith("EVENT,")]


def test_edited_event_is_caught(signed_log):
    lines, pub = signed_log
    i = next(i for i in _events(lines) if "cut_unapproved_upload" in lines[i])
    forged = list(lines)
    forged[i] = forged[i].replace("cut_unapproved_upload", "approved_by_button")
    rep = verify_lines(forged, pub)
    assert not rep.ok and rep.problems[0][1] == "bad_signature"


def test_removed_record_is_caught(signed_log):
    lines, pub = signed_log
    i = next(i for i in _events(lines) if "cut_unapproved_upload" in lines[i])
    cut = lines[:i] + lines[i + 2:]                     # 사건 줄과 그 서명 줄을 함께 지움
    rep = verify_lines(cut, pub)
    assert not rep.ok and "missing_records" in [p[1] for p in rep.problems]


def test_swapped_records_are_caught(signed_log):
    lines, pub = signed_log
    ev = [i for i in _events(lines) if lines[i + 1].startswith("SIG,")]
    a, b = ev[1], ev[2]
    swapped = list(lines)
    swapped[a], swapped[a + 1], swapped[b], swapped[b + 1] = lines[b], lines[b + 1], lines[a], lines[a + 1]
    assert not verify_lines(swapped, pub).ok


def test_signature_from_another_key_is_caught(signed_log, sim_binary, tmp_path):
    lines, pub = signed_log
    other = "11" * 32 + "22" * 32                        # 곡선 위에 없는 값은 키로 읽히지 않는다
    with pytest.raises(ValueError):
        verify_lines(lines, other)
    key2 = tmp_path / "other.pem"
    subprocess.run(["openssl", "ecparam", "-name", "prime256v1", "-genkey", "-noout", "-out", str(key2)],
                   check=True, capture_output=True)
    j = SimJudgeLink(sim_binary, grace=5, sign_key=str(key2))
    try:
        pub2 = [ln.split(",")[1] for ln in j.lines if ln.startswith("PUBKEY,")][0]
    finally:
        j.close()
    rep = verify_lines(lines, pub2)
    assert not rep.ok and rep.signed_ok == 0 and rep.problems[0][1] == "bad_signature"


def test_stripped_signatures_are_counted(signed_log):
    lines, pub = signed_log
    rep = verify_lines([ln for ln in lines if not ln.startswith("SIG,")], pub)
    assert rep.signed_ok == 0 and rep.unsigned_events == len(_events(lines))


def test_dropped_boot_is_noticed(signed_log):
    lines, pub = signed_log
    v = ChainVerifier(pub)
    for ln in lines:
        v.feed(ln)
    boot = v.report.boots[-1]
    # 다음 부팅을 건너뛰고 그다음 부팅의 기록이 온 것처럼
    v.feed("EVENT,10,-,boot_channel_6_guard_on")
    assert v.feed(f"SIG,{boot + 2},1,{'00' * 64}") == "bad_signature"
    assert "boot_count_jump" in [p[1] for p in v.report.problems]


def test_malformed_signature_lines():
    v = ChainVerifier()
    assert v.feed("SIG,1,1,zz") == "bad_sig_line"
    assert v.feed("SIG,1,1," + "00" * 64) == "signature_without_event"
    v.feed("EVENT,1,-,boot_channel_6_guard_on")
    assert v.feed("SIG,1,1," + "00" * 64) == "no_public_key"
    v.feed("EVENT,2,living,cut_by_pi_request")
    assert v.feed("SIGERR,1,2") == "sign_failed_on_chip"
    assert v.feed("STAT,1,living,0,0,0,normal,camera,0,0,0") is None


def test_chain_digest_layout():
    """사슬 계산식이 문서에 적은 그대로인지 (보드 쪽 C 코드와 같은 식)."""
    import hashlib
    prev = bytes(range(32))
    line = "EVENT,1234,living,cut_unapproved_upload"
    want = hashlib.sha256(b"\x00\x00\x00\x07" + b"\x00\x00\x00\x02" + prev + line.encode()).digest()
    assert chain_digest(7, 2, prev, line) == want
