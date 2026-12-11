"""통신 통계 수집 시험. conntrack 과 ip neigh 의 글자 출력을 직접 넣어 확인합니다."""

from __future__ import annotations

from companion.audit.collect import Baseline, Collector, parse_conntrack, parse_ip_neigh
from companion.model import Device, DeviceKind

CAM = Device(name="living", kind=DeviceKind.CAMERA, mac="aa:bb:cc:00:00:01", relay_channel=0)
PLUG = Device(name="fakeplug", kind=DeviceKind.FAKE_PLUG, mac="aa:bb:cc:00:00:02", relay_channel=1)

NEIGH = """\
192.168.50.21 dev wlan0 lladdr AA:BB:CC:00:00:01 REACHABLE
192.168.50.22 dev wlan0 lladdr aa:bb:cc:00:00:02 STALE
192.168.50.99 dev wlan0 lladdr 11:22:33:44:55:66 REACHABLE
192.168.50.50 dev wlan0  FAILED
"""


def flow(src, dst, sport, dport, tx, rx, proto="tcp", reply_src=None, reply_dst="10.0.0.5"):
    """conntrack -L -o extended 한 줄을 만듭니다 (Pi 가 NAT 를 하는 모양 그대로)."""
    num = {"tcp": 6, "udp": 17}[proto]
    state = "ESTABLISHED " if proto == "tcp" else ""
    return (f"ipv4     2 {proto}      {num} 431999 {state}src={src} dst={dst} sport={sport} dport={dport} "
            f"packets=10 bytes={tx} src={reply_src or dst} dst={reply_dst} sport={dport} dport={sport} "
            f"packets=8 bytes={rx} [ASSURED] mark=0 use=1")


def test_parse_conntrack_both_directions():
    e = parse_conntrack(flow("192.168.50.21", "52.1.2.3", 40000, 443, 1200, 9000))[0]
    assert (e.proto, e.orig_src, e.orig_dst, e.orig_bytes) == ("tcp", "192.168.50.21", "52.1.2.3", 1200)
    assert (e.reply_src, e.reply_dst, e.reply_bytes) == ("52.1.2.3", "10.0.0.5", 9000)
    assert e.has_bytes
    # 바이트 세기가 꺼져 있을 때
    line = "ipv4 2 udp 17 29 src=192.168.50.21 dst=8.8.8.8 sport=5 dport=53 src=8.8.8.8 dst=10.0.0.5 sport=53 dport=5 mark=0 use=1"
    e = parse_conntrack(line)[0]
    assert not e.has_bytes and e.orig_bytes == 0
    assert parse_conntrack("garbage line\n\nconntrack v1.4.7: 3 flow entries have been shown.\n") == []


def test_parse_ip_neigh():
    table = parse_ip_neigh(NEIGH)
    assert table["192.168.50.21"] == "aa:bb:cc:00:00:01"       # 소문자로 맞춘다
    assert "192.168.50.50" not in table                          # 주소를 못 얻은 줄은 뺀다


def test_first_snapshot_only_primes():
    """프로그램을 켜기 전부터 쌓여 있던 바이트를 이번 구간의 통신으로 세면 안 된다."""
    c = Collector([CAM, PLUG])
    w = c.collect(flow("192.168.50.21", "52.1.2.3", 40000, 443, 5_000_000, 9000), NEIGH, 12.0)
    assert w["living"].tx_bytes == 0 and w["living"].new_conn_count == 0
    assert w["living"].new_dest_count == 0
    assert w["living"].conn_count == 1


def test_outbound_delta_and_external():
    c = Collector([CAM, PLUG], home_net="192.168.50.0/24")
    snap1 = "\n".join([
        flow("192.168.50.21", "52.1.2.3", 40000, 443, 1000, 500),
        flow("192.168.50.99", "1.1.1.1", 1, 443, 999999, 1),       # 목록에 없는 기기: 무시
    ])
    c.collect(snap1, NEIGH, 12.0, now=0.0)
    snap2 = "\n".join([
        flow("192.168.50.21", "52.1.2.3", 40000, 443, 4000, 700),          # 이어지는 연결
        flow("192.168.50.21", "203.0.113.9", 40001, 8080, 600_000, 100),   # 새 연결, 처음 보는 곳
        flow("192.168.50.21", "192.168.50.1", 40002, 53, 80, 120, proto="udp", reply_dst="192.168.50.21"),
        flow("192.168.50.99", "1.1.1.1", 1, 443, 9999999, 1),
    ])
    w = c.collect(snap2, NEIGH, 12.0, now=60.0)["living"]
    assert w.tx_bytes == 3000 + 600_000 + 80
    assert w.rx_bytes == 200 + 100 + 120
    assert w.conn_count == 3
    assert w.new_conn_count == 2
    assert w.external_dest_count == 2          # 52.1.2.3 과 203.0.113.9. Pi(192.168.50.1)는 집 안
    assert w.new_dest_count == 2               # 203.0.113.9 와 192.168.50.1 (52.1.2.3 은 이미 본 곳)
    assert w.to_vector()[5] == 2 / 3           # external_ratio


def test_private_address_outside_iot_net_is_external():
    """윗단 공유기 뒤의 팀 노트북(사설 주소)으로 보내는 것도 "집 밖"으로 센다."""
    c = Collector([CAM], home_net="192.168.50.0/24")
    c.collect("", NEIGH, 1.0, now=0.0)
    w = c.collect(flow("192.168.50.21", "192.168.0.10", 5000, 9999, 700_000, 0, proto="udp"),
                  NEIGH, 1.0, now=60.0)["living"]
    assert w.external_dest_count == 1 and w.tx_bytes == 700_000


def test_inbound_connection_counts_reply_bytes_as_device_tx():
    """밖에서 카메라로 들어온 연결(포트 포워딩): 카메라가 보낸 것은 응답 방향 바이트다."""
    c = Collector([CAM], home_net="192.168.50.0/24")
    c.collect("", NEIGH, 1.0, now=0.0)
    inbound = flow("198.51.100.7", "10.0.0.5", 51000, 554, 2_000, 9_000_000,
                   reply_src="192.168.50.21", reply_dst="198.51.100.7")
    w = c.collect(inbound, NEIGH, 1.0, now=60.0)["living"]
    assert w.tx_bytes == 9_000_000 and w.rx_bytes == 2_000
    assert w.external_dest_count == 1 and w.new_dest_count == 1 and w.new_conn_count == 1


def test_relay_on_the_pi_shows_as_the_camera_sending_to_the_pi():
    """Pi 의 중계(view_relay)가 카메라 영상을 끌어올 때: Pi 가 건 연결이고, 상대는 Pi 의 IoT 쪽 주소다.

    카메라가 보낸 양은 그대로 세지만 "집 밖"은 아니다. 처음이면 "처음 보는 상대"로는 센다.
    """
    c = Collector([CAM], home_net="192.168.50.0/24")
    c.collect("", NEIGH, 1.0, now=0.0)
    relay = flow("192.168.50.1", "192.168.50.21", 40222, 554, 3_000, 12_000_000,
                 reply_src="192.168.50.21", reply_dst="192.168.50.1")
    w = c.collect(relay, NEIGH, 1.0, now=60.0)["living"]
    assert w.tx_bytes == 12_000_000 and w.rx_bytes == 3_000
    assert w.external_dest_count == 0 and w.new_dest_count == 1
    again = flow("192.168.50.1", "192.168.50.21", 40222, 554, 6_000, 24_000_000,
                 reply_src="192.168.50.21", reply_dst="192.168.50.1")
    w = c.collect(again, NEIGH, 1.0, now=120.0)["living"]
    assert w.tx_bytes == 12_000_000 and w.new_dest_count == 0


def test_simulated_records_have_the_shape_of_real_ones():
    """모의 통신 기록: 집 안에서 걸어 온 연결(중계)과 집 밖에서 들어온 연결(포트 포워딩)의 모양이 다르다.

    같은 상대, 같은 포트의 연결 둘은 이름(conn)으로 갈라 따로 센다.
    """
    from companion.audit.simsource import SimTraffic

    net = SimTraffic([CAM], "192.168.50.0/24")
    cam_ip = net.ips["living"]
    net.set_flow("living", "192.168.50.1", 220_000, 4_000, dport=554, inbound=True)                 # 승인된 보기
    net.set_flow("living", "192.168.50.1", 32_000, 600, dport=554, inbound=True, conn="left_open")  # 따로 열린 길
    net.set_flow("living", "198.51.100.7", 10_000, 200, dport=554, inbound=True)                    # 포트 포워딩
    net.advance(10)
    text, neigh = net.read()
    entries = parse_conntrack(text)
    assert len(entries) == 3
    by_src = {}
    for e in entries:
        by_src.setdefault(e.orig_src, []).append(e)
    assert all(e.orig_dst == cam_ip and e.reply_src == cam_ip for e in by_src["192.168.50.1"])
    assert sorted(e.reply_bytes for e in by_src["192.168.50.1"]) == [320_000, 2_200_000]
    assert len({e.orig_sport for e in by_src["192.168.50.1"]}) == 2                  # 서로 다른 연결
    (fwd,) = by_src["198.51.100.7"]
    assert fwd.orig_dst == net.wan_ip and fwd.reply_src == cam_ip
    assert net.sent_bytes("living", "192.168.50.1", 554) == 2_200_000
    assert net.sent_bytes("living", "192.168.50.1", 554, conn="left_open") == 320_000
    assert net.total_tx_bps("living") == 262_000
    # 승인이 끝나 보기 연결을 닫아도 다른 연결은 그대로다
    net.set_flow("living", "192.168.50.1", 0, 0, dport=554, inbound=True)
    assert net.total_tx_bps("living") == 42_000
    net.end_flow("living", "192.168.50.1", 554, conn="left_open")
    assert net.total_tx_bps("living") == 10_000
    # 수집기는 세 연결을 모두 카메라의 송신으로 센다
    c = Collector([CAM], home_net="192.168.50.0/24")
    c.collect("", neigh, 1.0, now=0.0)
    w = c.collect(text, neigh, 1.0, now=60.0)["living"]
    assert w.tx_bytes == 2_200_000 + 320_000 + 100_000 and w.external_dest_count == 1


def test_scaling_to_per_minute_and_counter_reset():
    c = Collector([CAM])
    c.collect(flow("192.168.50.21", "52.1.2.3", 40000, 443, 1000, 0), NEIGH, 1.0, now=100.0)
    # 10초 뒤: 10초 동안 50,000 바이트 → 분당 300,000
    w = c.collect(flow("192.168.50.21", "52.1.2.3", 40000, 443, 51_000, 0), NEIGH, 1.0, now=110.0)["living"]
    assert w.tx_bytes == 300_000
    # 같은 번호의 연결이 새로 생겨 누적값이 줄어든 경우: 음수가 되지 않고 처음부터 다시 센다
    w = c.collect(flow("192.168.50.21", "52.1.2.3", 40000, 443, 2_000, 0), NEIGH, 1.0, now=170.0)["living"]
    assert w.tx_bytes == 2_000 and w.new_conn_count == 1


def test_baseline_roundtrip_and_known_destinations(tmp_path):
    path = tmp_path / "baseline.json"
    b = Baseline(str(path))
    c = Collector([CAM], baseline=b)
    c.collect("", NEIGH, 9.5, now=0.0)
    c.collect(flow("192.168.50.21", "52.1.2.3", 40000, 443, 400_000, 0), NEIGH, 9.5,
              update_baseline=True, now=60.0)
    assert b.get(CAM.mac, 9, -1) == 400_000
    b.save()
    raw = path.read_text()
    assert "52.1.2.3" not in raw                       # 목적지 주소 자체는 파일에 남기지 않는다

    b2 = Baseline(str(path))
    assert b2.get(CAM.mac, 9, -1) == 400_000
    c2 = Collector([CAM], baseline=b2)
    c2.collect("", NEIGH, 9.5, now=0.0)
    w = c2.collect(flow("192.168.50.21", "52.1.2.3", 40005, 443, 800_000, 0), NEIGH, 9.5, now=60.0)["living"]
    assert w.new_dest_count == 0                       # 다시 켜도 본 적 있는 곳은 기억한다
    assert w.tx_baseline == 400_000
    assert abs(w.to_vector()[6] - 2.0) < 0.01          # 평소의 2배


def test_acct_disabled_is_detected():
    c = Collector([CAM])
    line = "ipv4 2 udp 17 29 src=192.168.50.21 dst=8.8.8.8 sport=5 dport=53 src=8.8.8.8 dst=10.0.0.5 sport=53 dport=5 mark=0 use=1"
    c.collect(line, NEIGH, 1.0)
    assert c.acct_enabled is False
    assert c.seen_devices == {"living"}


# ---------------------------------------------------------------- 실제 명령을 부르는 쪽
def _fake_command(tmp_path, name, body):
    """PATH 맨 앞에 둘 가짜 명령을 만듭니다."""
    path = tmp_path / name
    path.write_text("#!/bin/sh\n" + body + "\n", encoding="utf-8")
    path.chmod(0o755)
    return path


def test_system_source_reads_both_commands(tmp_path, monkeypatch):
    from companion.audit.collect import SystemSource

    _fake_command(tmp_path, "conntrack", 'echo "ct $*"; echo "0 flow entries have been shown." >&2')
    _fake_command(tmp_path, "ip", 'echo "ip $*"')
    monkeypatch.setenv("PATH", f"{tmp_path}:/usr/bin:/bin")
    ct, ng = SystemSource("wlan0").read()
    assert ct.strip() == "ct -L -o extended"
    assert ng.strip() == "ip neigh show dev wlan0"
    assert SystemSource().read()[1].strip() == "ip neigh show"


def test_system_source_says_why_instead_of_returning_nothing(tmp_path, monkeypatch):
    """명령이 없거나 실패했을 때 빈 글을 돌려주면 "통신 없음"으로 읽힌다. 까닭을 말하며 멈춰야 한다."""
    import pytest

    from companion.audit.collect import CollectError, SystemSource

    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    with pytest.raises(CollectError, match="the conntrack command is missing"):
        SystemSource("wlan0").read()

    # 권한이 없을 때의 conntrack: 글은 stderr 로, 종료 값은 0 이 아님
    _fake_command(tmp_path, "conntrack",
                  'echo "conntrack v1.4.8 (conntrack-tools): Operation failed: Operation not permitted" >&2; exit 1')
    _fake_command(tmp_path, "ip", 'echo "192.168.50.21 dev wlan0 lladdr aa:bb:cc:00:00:01 REACHABLE"')
    monkeypatch.setenv("PATH", f"{tmp_path}:/usr/bin:/bin")
    with pytest.raises(CollectError, match="Operation not permitted"):
        SystemSource("wlan0").read()

    # 핫스팟을 아직 만들지 않아 wlan0 이 없을 때의 ip
    _fake_command(tmp_path, "conntrack", "exit 0")
    _fake_command(tmp_path, "ip", 'echo "Cannot find device \\"wlan0\\"" >&2; exit 1')
    with pytest.raises(CollectError, match="ip neigh show dev wlan0.*Cannot find device"):
        SystemSource("wlan0").read()

    # 끝나지 않는 명령
    _fake_command(tmp_path, "conntrack", "sleep 5")
    monkeypatch.setattr(SystemSource, "_run", staticmethod(
        lambda cmd, timeout, hint, _real=SystemSource._run: _real(cmd, 0.2, hint)))
    with pytest.raises(CollectError, match="did not finish within"):
        SystemSource("wlan0").read()
