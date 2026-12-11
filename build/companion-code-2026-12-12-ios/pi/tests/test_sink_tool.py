"""받는 쪽 바이트 세기 도구(tools/sink.py)의 시험."""

from __future__ import annotations

import csv
import importlib.util
import os
import socket
import subprocess
import sys
import threading
import time

import pytest

TOOL = os.path.join(os.path.dirname(__file__), "..", "tools", "sink.py")
spec = importlib.util.spec_from_file_location("sink_tool", TOOL)
sink_tool = importlib.util.module_from_spec(spec)
sys.modules["sink_tool"] = sink_tool          # dataclass 가 자기 모듈을 찾을 수 있게
spec.loader.exec_module(sink_tool)

Meter, Sink, counted = sink_tool.Meter, sink_tool.Sink, sink_tool.counted
DEV = "192.168.50.23"


def meter(**kw) -> "sink_tool.Meter":
    return Meter(1000.0, clock_text=lambda t: f"t={t - 1000.0:.0f}", **kw)


def feed(m, sender, start, seconds, bps, packets_per_sec=20):
    """start 초부터 seconds 초 동안 bps 로 고르게 보낸 것처럼 넣습니다."""
    size = bps // packets_per_sec
    for s in range(seconds):
        for k in range(packets_per_sec):
            m.add(sender, size, 1000.0 + start + s + k / packets_per_sec)
    return size * packets_per_sec * seconds


# ---------------------------------------------------------------- 어느 주소를 세는가
@pytest.mark.parametrize("ip, ok", [
    ("192.168.50.23", True), ("10.0.0.7", True), ("172.16.4.1", True), ("172.31.255.1", True),
    ("127.0.0.1", True), ("169.254.3.4", True), ("::ffff:192.168.0.5", True),
    ("::1", True), ("fd12:3456::7", True), ("fe80::1%eth0", True),
    ("8.8.8.8", False), ("172.32.0.1", False), ("172.15.0.1", False), ("203.0.113.9", False),
    ("100.64.0.1", False), ("192.169.0.1", False), ("::ffff:8.8.8.8", False), ("2001:db8::1", False),
    ("not-an-address", False), ("", False),
])
def test_only_home_network_senders_are_counted(ip, ok):
    assert counted(ip) is ok


def test_outside_sender_is_not_counted_only_noted():
    m = meter()
    assert m.add("8.8.8.8", 1400, 1000.5) is False
    assert m.add(DEV, 100, 1000.5) is True
    m.tick(1005.0)
    assert list(m.senders) == [DEV]
    assert m.ignored_packets == 1
    assert any(line.startswith("not counted") and line.endswith(": 1") for line in m.totals())


# ---------------------------------------------------------------- 전송 가려내기
def test_steady_upload_becomes_one_run_with_exact_bytes():
    m = meter()
    sent = feed(m, DEV, start=2, seconds=30, bps=210_000)
    lines = m.tick(1000.0 + 40)
    runs = m.take_finished()
    assert len(runs) == 1
    r = runs[0]
    assert (r.sender, r.bytes) == (DEV, sent) and sent == 6_300_000
    assert r.seconds == 30 and r.avg_bps == 210_000
    assert r.packets == 30 * 20
    per_second = [x for x in lines if "this second" in x]
    assert len(per_second) == 30
    assert "210,000 B (210.0 kB/s)" in per_second[0]
    assert "this transfer so far 6,300,000 B" in per_second[-1]
    end = [x for x in lines if "transfer ended" in x]
    assert end == [f"[t=32] transfer ended  {DEV}  bytes received 6,300,000  duration 30 s  average 210.0 kB/s"]
    assert m.take_finished() == []                    # 한 번만 내준다


def test_status_reports_alone_are_not_a_run():
    """5초마다 오는 75바이트 상태 보고는 전송이 아니라 평소 통신이다."""
    m = meter()
    for k in range(24):
        m.add(DEV, 75, 1000.0 + 5 * k + 0.3)
    assert m.tick(1000.0 + 200) == []
    assert m.take_finished() == []
    s = m.senders[DEV]
    assert (s.total_bytes, s.background, s.runs) == (24 * 75, 24 * 75, [])
    assert m.totals() == [f"total  {DEV}  bytes received 1,800  (transfers: 0, bytes in transfers: 0, usual traffic: 1,800)"]


def test_slow_leak_above_the_floor_is_still_a_run():
    """판사 칩 기준(5 kB/s) 아래로 조금씩 새는 3 kB/s 도 받는 쪽에서는 전송으로 센다."""
    m = meter()
    sent = feed(m, DEV, start=1, seconds=60, bps=3000)
    m.tick(1000.0 + 70)
    (r,) = m.take_finished()
    assert r.bytes == sent == 180_000 and r.seconds == 60


def test_status_reports_around_a_run_stay_out_of_it():
    m = meter()
    m.add(DEV, 75, 1000.2)                             # 전송 전의 상태 보고
    sent = feed(m, DEV, start=5, seconds=10, bps=100_000)
    m.add(DEV, 75, 1000.0 + 16.5)                      # 전송이 끝난 뒤 조용한 동안 온 상태 보고
    m.tick(1000.0 + 30)
    (r,) = m.take_finished()
    assert r.bytes == sent
    s = m.senders[DEV]
    assert s.background == 150 and s.total_bytes == sent + 150


def test_short_pauses_stay_inside_one_run_and_long_pauses_split_it():
    m = meter(gap=3)
    a = feed(m, DEV, start=0, seconds=2, bps=200_000)
    m.add(DEV, 75, 1000.0 + 2.5)                       # 쉬는 동안 온 상태 보고 (전송 안에 든다)
    b = feed(m, DEV, start=4, seconds=2, bps=200_000)   # 2초 쉬고 다시: 같은 전송
    c = feed(m, DEV, start=20, seconds=2, bps=200_000)  # 14초 쉬고 다시: 새 전송
    m.tick(1000.0 + 40)
    r1, r2 = m.take_finished()
    assert r1.bytes == a + b + 75 and r1.seconds == 6
    assert r2.bytes == c and r2.seconds == 2
    assert [x.started - 1000.0 for x in (r1, r2)] == [0, 20]


def test_two_senders_are_kept_apart():
    m = meter()
    a = feed(m, "192.168.50.23", start=0, seconds=5, bps=50_000)
    b = feed(m, "192.168.50.24", start=1, seconds=3, bps=20_000)
    m.tick(1000.0 + 20)
    runs = {r.sender: r for r in m.take_finished()}
    assert runs["192.168.50.23"].bytes == a and runs["192.168.50.24"].bytes == b
    assert len(m.totals()) == 2


def test_flush_closes_a_run_that_is_still_going_and_reset_clears():
    m = meter()
    sent = feed(m, DEV, start=0, seconds=4, bps=80_000)
    assert m.take_finished() == []                     # 아직 진행 중
    lines = m.flush(1000.0 + 4.0)
    (r,) = m.take_finished()
    assert r.bytes == sent and r.seconds == 4
    assert any("transfer ended" in x for x in lines)
    assert "transfers: 1, bytes in transfers: 320,000" in m.totals()[0]
    m.reset()
    assert m.totals() == ["total  nothing received yet"]


def test_totals_include_a_run_in_progress():
    m = meter()
    feed(m, DEV, start=0, seconds=3, bps=40_000)
    m.tick(1000.0 + 3.5)
    assert "transfers: 1, bytes in transfers: 120,000" in m.totals()[0]


def test_long_quiet_stretch_does_not_cost_time():
    """몇 시간 조용하다가 다시 와도 빈 1초를 하나씩 세지 않는다."""
    m = meter()
    m.add(DEV, 75, 1000.5)
    t0 = time.perf_counter()
    m.add(DEV, 75, 1000.0 + 10_000_000)
    m.tick(1000.0 + 20_000_000)
    assert time.perf_counter() - t0 < 0.5
    assert m.senders[DEV].background == 150


def test_bad_settings_are_refused():
    with pytest.raises(ValueError):
        Meter(0.0, floor=0)
    with pytest.raises(ValueError):
        Meter(0.0, gap=0.2)


# ---------------------------------------------------------------- 실제 소켓으로
class Running:
    def __init__(self, **kw):
        self.lines: list[str] = []
        self.sink = Sink("127.0.0.1", 0, out=self.lines.append, **kw)
        self.thread = threading.Thread(target=self.sink.serve, daemon=True)
        self.thread.start()

    def stop(self):
        self.sink.stop()
        self.thread.join(timeout=5)
        assert not self.thread.is_alive()


def send_udp(port, total_seconds, bps, size=500):
    tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sent, t0 = 0, time.time()
    try:
        while time.time() - t0 < total_seconds:
            due = int((time.time() - t0) * bps)
            while sent < due:
                tx.sendto(b"\xa5" * size, ("127.0.0.1", port))
                sent += size
            time.sleep(0.01)
    finally:
        tx.close()
    return sent


def test_udp_bytes_arrive_and_are_counted(tmp_path):
    out_csv = tmp_path / "runs.csv"
    run = Running(gap=1, csv_path=str(out_csv))
    try:
        sent = send_udp(run.sink.port, total_seconds=2.3, bps=60_000)
        deadline = time.time() + 6
        while time.time() < deadline and not any("transfer ended" in x for x in run.lines):
            time.sleep(0.1)
    finally:
        run.stop()
    ends = [x for x in run.lines if "transfer ended" in x]
    assert len(ends) == 1 and "127.0.0.1" in ends[0]
    assert f"bytes received {sent:,}" in ends[0]                     # 보낸 만큼 그대로 셌다
    assert any(x.startswith("total  127.0.0.1") and f"bytes received {sent:,}" in x for x in run.lines)
    rows = list(csv.reader(out_csv.open(encoding="utf-8")))
    assert rows[0] == ["ended_at", "sender", "bytes", "seconds", "avg_bytes_per_sec", "packets"]
    assert len(rows) == 2 and rows[1][1] == "127.0.0.1" and int(rows[1][2]) == sent
    assert int(rows[1][5]) == sent // 500


def test_reset_shows_totals_then_starts_from_zero():
    run = Running(gap=1)
    try:
        sent = send_udp(run.sink.port, total_seconds=1.2, bps=40_000)
        time.sleep(0.4)
        run.sink.request_reset()
        deadline = time.time() + 3
        while time.time() < deadline and not any("reset to 0" in x for x in run.lines):
            time.sleep(0.05)
        before = list(run.lines)
        assert any(f"bytes received {sent:,}" in x and x.startswith("total") for x in before)
        assert before[-1] == "Totals reset to 0."
    finally:
        run.stop()
    assert run.lines[-1] == "total  nothing received yet"


def test_tcp_bytes_are_counted_too():
    run = Running(gap=1, tcp=True)
    try:
        payload = b"\xa5" * 150_000
        with socket.create_connection(("127.0.0.1", run.sink.port), timeout=3) as c:
            c.sendall(payload)
        deadline = time.time() + 6
        while time.time() < deadline and not any("transfer ended" in x for x in run.lines):
            time.sleep(0.1)
    finally:
        run.stop()
    assert any("transfer ended" in x and "bytes received 150,000" in x for x in run.lines)


def test_quiet_mode_shows_only_finished_runs():
    run = Running(gap=1, quiet=True)
    try:
        send_udp(run.sink.port, total_seconds=1.3, bps=40_000)
        deadline = time.time() + 5
        while time.time() < deadline and not any("transfer ended" in x for x in run.lines):
            time.sleep(0.1)
    finally:
        run.stop()
    assert not any("this second" in x for x in run.lines)
    assert any("transfer ended" in x for x in run.lines)


# ---------------------------------------------------------------- 명령으로
def test_command_line_help_and_busy_port():
    help_run = subprocess.run([sys.executable, TOOL, "--help"], capture_output=True, text=True, timeout=30)
    assert help_run.returncode == 0 and "--tcp" in help_run.stdout and "--csv" in help_run.stdout

    busy = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    busy.bind(("127.0.0.1", 0))
    try:
        port = busy.getsockname()[1]
        r = subprocess.run([sys.executable, TOOL, "--bind", "127.0.0.1", "--port", str(port)],
                           capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)
        assert r.returncode == 2 and "Cannot listen on port" in r.stderr and "Traceback" not in r.stderr
    finally:
        busy.close()

    bad = subprocess.run([sys.executable, TOOL, "--port", "70000"], capture_output=True, text=True, timeout=30)
    assert bad.returncode == 2 and "65535" in bad.stderr
    bad_gap = subprocess.run([sys.executable, TOOL, "--bind", "127.0.0.1", "--port", "0", "--gap", "0"],
                             capture_output=True, text=True, timeout=30)
    assert bad_gap.returncode == 2 and "Traceback" not in bad_gap.stderr


def test_command_line_counts_and_exits_cleanly_on_interrupt(tmp_path):
    import signal

    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()
    proc = subprocess.Popen([sys.executable, "-u", TOOL, "--bind", "127.0.0.1", "--port", str(port), "--gap", "1"],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, stdin=subprocess.DEVNULL)
    try:
        first = proc.stdout.readline()
        assert f"UDP 127.0.0.1:{port}" in first
        sent = send_udp(port, total_seconds=1.3, bps=40_000)
        time.sleep(2.5)
        proc.send_signal(signal.SIGINT)
        out, err = proc.communicate(timeout=10)
    finally:
        if proc.poll() is None:
            proc.kill()
    assert proc.returncode == 0 and "Traceback" not in err
    assert f"bytes received {sent:,}" in out and "total  127.0.0.1" in out


# ---------------------------------------------------------------- 주소 여럿에서 기다리기
def _second_loopback_usable() -> bool:
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.bind(("127.0.0.2", 0))
        return True
    except OSError:
        return False
    finally:
        probe.close()


def _send_to(addr: str, port: int, packets: int, size: int = 1000) -> int:
    tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        for _ in range(packets):
            tx.sendto(b"\xa5" * size, (addr, port))
            time.sleep(0.002)
    finally:
        tx.close()
    return packets * size


@pytest.mark.skipif(not _second_loopback_usable(), reason="127.0.0.2 cannot be used on this system")
def test_several_addresses_are_counted_together_and_others_are_not_heard():
    lines: list[str] = []
    sink = Sink(["127.0.0.2", "127.0.0.3"], 0, out=lines.append)
    thread = threading.Thread(target=sink.serve, daemon=True)
    thread.start()
    try:
        assert len(sink.udps) == 2 and sink.udps[1].getsockname()[1] == sink.port
        sent = _send_to("127.0.0.2", sink.port, 40) + _send_to("127.0.0.3", sink.port, 40)
        _send_to("127.0.0.1", sink.port, 40)          # "평소 서버" 주소로 간 것: 듣지 않는다
        time.sleep(0.6)
    finally:
        sink.stop()
        thread.join(timeout=5)
    assert not thread.is_alive()
    total = [line for line in lines if line.startswith("total")]
    assert len(total) == 1 and f"{sent:,}" in total[0], lines


def test_bind_list_must_be_sensible():
    with pytest.raises(ValueError):
        Sink([], 0)
    with pytest.raises(ValueError):
        Sink(["127.0.0.1", "127.0.0.1"], 0)


def test_cli_reports_an_address_this_computer_does_not_have(capsys):
    assert sink_tool.main(["--bind", "192.0.2.77", "--port", "59999"]) == 2
    assert "192.0.2.77" in capsys.readouterr().err
