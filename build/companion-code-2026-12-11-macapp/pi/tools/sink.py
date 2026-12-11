#!/usr/bin/env python3
"""받는 쪽 바이트 세기 도구: 팀 노트북이 "바깥 서버" 역할을 할 때, 실제로 도착한 바이트 수를 셉니다.

    python tools/sink.py                     # UDP 9999 번에서 기다림
    python tools/sink.py --tcp               # TCP 로 오는 것도 같이 셈
    python tools/sink.py --csv runs.csv      # 전송 하나가 끝날 때마다 파일에 한 줄 추가
    python tools/sink.py --bind 192.168.0.11 --bind 192.168.0.12     # 이 주소들로 온 것만 모아서 셈

감염 흉내 기기(firmware/fake_iot_device_v2)가 보내는 의미 없는 바이트를 받아서 세고 버립니다.
내용은 저장하지 않고, 아무 답도 보내지 않습니다. 파이썬만 있으면 되고 다른 설치는 필요 없습니다.

실험에서 쓰는 법
    1. 시나리오를 시작하기 전에 Enter 를 눌러 합계(total)를 0 으로 맞춥니다.
    2. 전송이 끝나면 "transfer ended" 줄의 "bytes received" 숫자를 실험 실행기가 물을 때 그대로 적습니다.
       기기가 말한 sent_bytes 보다 작으면, 그 차이가 판사 칩이 끊어서 도착하지 못한 양입니다.

"전송"은 한 보낸 쪽에서 1초에 --floor 바이트(기본 500) 넘게 오기 시작해서, --gap 초(기본 3) 동안
그 아래로 조용해질 때까지입니다. 5초마다 오는 작은 상태 보고는 전송으로 치지 않고 "평소 통신"에 따로 셉니다.

감염 흉내 기기가 카메라 자리를 대신할 때 (docs/EXPERIMENT.md)
    기기가 평소에도 계속 보내는 양(BASE)은 "평소 서버" 주소로 가고, 빼돌리는 전송은 "처음 보는 서버" 주소로 갑니다.
    --bind 에 "처음 보는 서버" 주소들만 적으면 빼돌린 양만 깨끗하게 셀 수 있습니다.
    평소 서버 주소로 가는 전송(TARGET USUAL)을 셀 때는 --floor 를 평소 송신량보다 크게 줍니다 (예: --floor 8000).
    그때 받은 바이트에는 그동안의 평소 송신도 섞여 있습니다.

집 안 망(사설 주소)에서 온 것만 셉니다. 다른 주소에서 온 것은 세지 않고 몇 개였는지만 알려 줍니다.
팀 소유 기기와 팀 IoT 망 안에서만 쓰세요.
"""

from __future__ import annotations

import argparse
import csv
import ipaddress
import os
import selectors
import socket
import sys
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

DEFAULT_PORT = 9999
DEFAULT_FLOOR = 500          # 바이트/초. 이보다 적으면 평소 통신으로 봅니다
DEFAULT_GAP = 3.0            # 초. 이만큼 조용하면 전송이 끝난 것으로 봅니다


# 세는 주소: 집 안 망(사설 주소), 이 컴퓨터 자신, 공유기 없이 바로 이은 선. 기기 펌웨어의 isPrivate 와 같은 뜻입니다.
HOME_NETWORKS = tuple(ipaddress.ip_network(n) for n in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8", "169.254.0.0/16",
    "::1/128", "fc00::/7", "fe80::/10"))


def counted(ip: str) -> bool:
    """이 주소에서 온 것을 셀지. 이 컴퓨터 자신과 집 안 망(사설 주소)만 셉니다."""
    try:
        addr = ipaddress.ip_address(ip.split("%", 1)[0])
    except ValueError:
        return False
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        addr = addr.ipv4_mapped
    return any(addr.version == net.version and addr in net for net in HOME_NETWORKS)


def _n(value: float) -> str:
    return f"{int(round(value)):,}"


def _rate(bps: float) -> str:
    return f"{bps / 1000:.1f} kB/s" if bps >= 1000 else f"{int(round(bps))} B/s"


@dataclass
class Run:
    """끝난 전송 하나."""

    sender: str
    started: float          # 처음으로 많이 오기 시작한 1초의 시작 시각
    ended: float            # 마지막으로 많이 온 1초의 끝 시각
    bytes: int
    packets: int

    @property
    def seconds(self) -> float:
        return max(1.0, self.ended - self.started)

    @property
    def avg_bps(self) -> float:
        return self.bytes / self.seconds


@dataclass
class _Sender:
    idx: int = -1                    # 지금 채우고 있는 1초의 번호
    sec_bytes: int = 0
    sec_packets: int = 0
    total_bytes: int = 0             # 합계를 0 으로 맞춘 뒤 받은 전부
    total_packets: int = 0
    background: int = 0              # 전송으로 치지 않은 평소 통신
    in_run: bool = False
    run_start: int = 0
    run_last_high: int = 0
    run_bytes: int = 0
    run_packets: int = 0
    tail_bytes: int = 0              # 마지막으로 많이 온 뒤의 조용한 1초들에 온 양
    tail_packets: int = 0
    low: int = 0
    runs: list = field(default_factory=list)


class Meter:
    """보낸 쪽마다 1초 단위로 세고, 전송의 시작과 끝을 가려냅니다. 시계는 밖에서 넣습니다(시험하기 쉽게)."""

    def __init__(self, origin: float, floor: float = DEFAULT_FLOOR, gap: float = DEFAULT_GAP,
                 clock_text: Optional[Callable[[float], str]] = None):
        if floor <= 0 or gap < 1:
            raise ValueError("floor must be greater than 0 and gap at least 1 second")
        self.origin, self.floor, self.gap_secs = float(origin), float(floor), max(1, int(round(gap)))
        self.senders: dict[str, _Sender] = {}
        self.ignored_packets = 0             # 사설 주소가 아니라서 세지 않은 묶음
        self.lines: list[str] = []           # 아직 보여 주지 않은 줄
        self.finished: list[Run] = []        # 아직 내주지 않은 끝난 전송
        self._clock_text = clock_text or (lambda t: time.strftime("%H:%M:%S", time.localtime(t)))

    # ---- 받기 ----
    def add(self, sender: str, nbytes: int, now: float) -> bool:
        """받은 묶음 하나를 적습니다. 세지 않는 주소면 False."""
        if not counted(sender):
            self.ignored_packets += 1
            return False
        s = self.senders.setdefault(sender, _Sender())
        idx = self._idx(now)
        self._roll(sender, s, idx)
        s.sec_bytes += nbytes
        s.sec_packets += 1
        s.total_bytes += nbytes
        s.total_packets += 1
        return True

    def tick(self, now: float) -> list[str]:
        """지나간 1초들을 마감하고, 새로 보여 줄 줄을 돌려줍니다."""
        idx = self._idx(now)
        for sender, s in self.senders.items():
            self._roll(sender, s, idx)
        out, self.lines = self.lines, []
        return out

    def take_finished(self) -> list[Run]:
        out, self.finished = self.finished, []
        return out

    def flush(self, now: float) -> list[str]:
        """끝낼 때: 지금 채우던 1초와 진행 중인 전송을 마감합니다."""
        idx = self._idx(now) + 1
        for sender, s in self.senders.items():
            self._roll(sender, s, idx)
            if s.in_run:
                self._end_run(sender, s)
        out, self.lines = self.lines, []
        return out

    def reset(self) -> None:
        """합계를 0 으로 (시나리오 사이에). 세지 않은 묶음 수도 같이 지웁니다."""
        self.senders.clear()
        self.ignored_packets = 0
        self.lines.clear()
        self.finished.clear()

    def totals(self) -> list[str]:
        lines = []
        for sender in sorted(self.senders):
            s = self.senders[sender]
            run_bytes = sum(r.bytes for r in s.runs) + (s.run_bytes if s.in_run else 0)
            lines.append(f"total  {sender}  bytes received {_n(s.total_bytes)}  (transfers: {len(s.runs) + int(s.in_run)}, "
                         f"bytes in transfers: {_n(run_bytes)}, usual traffic: {_n(s.total_bytes - run_bytes)})")
        if not lines:
            lines.append("total  nothing received yet")
        if self.ignored_packets:
            lines.append(f"not counted  packets from addresses that are not private: {_n(self.ignored_packets)}")
        return lines

    # ---- 안쪽 ----
    def _idx(self, now: float) -> int:
        return max(0, int(now - self.origin))

    def _t(self, idx: int) -> float:
        return self.origin + idx

    def _roll(self, sender: str, s: _Sender, idx: int) -> None:
        """idx 보다 앞선 1초들을 마감합니다."""
        if s.idx < 0:
            s.idx = idx
            return
        while s.idx < idx:
            self._close_second(sender, s)
            s.idx += 1
            if not s.in_run and s.idx < idx:
                s.idx = idx                  # 전송 중이 아니면 빈 1초들은 건너뜁니다

    def _close_second(self, sender: str, s: _Sender) -> None:
        b, p = s.sec_bytes, s.sec_packets
        s.sec_bytes = s.sec_packets = 0
        if b >= self.floor:
            if not s.in_run:
                s.in_run, s.run_start = True, s.idx
                s.run_bytes = s.run_packets = 0
            s.run_bytes += s.tail_bytes + b
            s.run_packets += s.tail_packets + p
            s.tail_bytes = s.tail_packets = s.low = 0
            s.run_last_high = s.idx
            self.lines.append(f"[{self._clock_text(self._t(s.idx + 1))}] {sender}  this second {_n(b)} B ({_rate(b)})"
                              f"  this transfer so far {_n(s.run_bytes)} B")
        elif s.in_run:
            s.tail_bytes += b
            s.tail_packets += p
            s.low += 1
            if s.low >= self.gap_secs:
                self._end_run(sender, s)
        else:
            s.background += b

    def _end_run(self, sender: str, s: _Sender) -> None:
        run = Run(sender, self._t(s.run_start), self._t(s.run_last_high + 1), s.run_bytes, s.run_packets)
        s.runs.append(run)
        self.finished.append(run)
        s.background += s.tail_bytes
        s.in_run = False
        s.tail_bytes = s.tail_packets = s.low = 0
        self.lines.append(f"[{self._clock_text(run.ended)}] transfer ended  {sender}  bytes received {_n(run.bytes)}"
                          f"  duration {int(round(run.seconds))} s  average {_rate(run.avg_bps)}")


class Sink:
    """UDP(와 원하면 TCP)로 받아서 Meter 에 넘깁니다. 받은 내용은 세기만 하고 버립니다."""

    def __init__(self, bind="0.0.0.0", port: int = DEFAULT_PORT, *, tcp: bool = False,
                 floor: float = DEFAULT_FLOOR, gap: float = DEFAULT_GAP, csv_path: Optional[str] = None,
                 out: Callable[[str], None] = print, quiet: bool = False, now: Callable[[], float] = time.time):
        """bind 는 주소 하나 또는 주소 여럿(목록). 여럿이면 그 주소들로 온 것만 모아서 셉니다."""
        binds = [bind] if isinstance(bind, str) else [str(b) for b in bind]
        if not binds:
            raise ValueError("there must be at least one address to listen on")
        if len(set(binds)) != len(binds):
            raise ValueError("the same address is given twice")
        self.out, self.quiet, self.now, self.csv_path = out, quiet, now, csv_path
        self.meter = Meter(now(), floor, gap)
        self._sel = selectors.DefaultSelector()
        self._stop = threading.Event()
        self._reset = threading.Event()
        self._lock = threading.Lock()
        self.binds = binds
        self.port = port
        self.udps: list[socket.socket] = []
        self.tcps: list[socket.socket] = []
        try:
            for addr in binds:
                udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                self.udps.append(udp)
                try:
                    udp.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 * 1024 * 1024)   # 한꺼번에 몰려와도 덜 놓치게
                except OSError:
                    pass
                udp.bind((addr, self.port))
                udp.setblocking(False)
                self.port = udp.getsockname()[1]          # 포트 0 으로 열었으면 첫 주소가 받은 번호를 나머지도 씁니다
                self._sel.register(udp, selectors.EVENT_READ, ("udp", None))
                if tcp:
                    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                    self.tcps.append(srv)
                    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                    srv.bind((addr, self.port))
                    srv.listen(8)
                    srv.setblocking(False)
                    self._sel.register(srv, selectors.EVENT_READ, ("listen", None))
        except OSError:
            for sock in self.udps + self.tcps:
                sock.close()
            self._sel.close()
            raise
        self.udp = self.udps[0]
        self.tcp = self.tcps[0] if self.tcps else None

    # ---- 밖에서 부르는 것 ----
    def request_reset(self) -> None:
        self._reset.set()

    def stop(self) -> None:
        self._stop.set()

    def serve(self) -> None:
        """멈추라고 할 때까지 받습니다."""
        try:
            while not self._stop.is_set():
                for key, _mask in self._sel.select(timeout=0.2):
                    kind, peer = key.data
                    if kind == "udp":
                        self._read_udp(key.fileobj)
                    elif kind == "listen":
                        self._accept(key.fileobj)
                    else:
                        self._read_tcp(key.fileobj, peer)
                self._housekeeping()
        finally:
            self._finish()

    # ---- 안쪽 ----
    def _read_udp(self, sock: socket.socket) -> None:
        for _ in range(256):                      # 한 번 깨어났을 때 쌓인 것을 모아서 읽습니다
            try:
                data, addr = sock.recvfrom(65535)
            except (BlockingIOError, InterruptedError):
                return
            except OSError:
                return
            with self._lock:
                self.meter.add(addr[0], len(data), self.now())

    def _accept(self, srv: socket.socket) -> None:
        try:
            conn, addr = srv.accept()
        except OSError:
            return
        if not counted(addr[0]):
            with self._lock:
                self.meter.ignored_packets += 1
            conn.close()
            return
        conn.setblocking(False)
        self._sel.register(conn, selectors.EVENT_READ, ("tcp", addr[0]))

    def _read_tcp(self, conn: socket.socket, peer: str) -> None:
        try:
            data = conn.recv(65536)
        except (BlockingIOError, InterruptedError):
            return
        except OSError:
            data = b""
        if not data:
            self._sel.unregister(conn)
            conn.close()
            return
        with self._lock:
            self.meter.add(peer, len(data), self.now())

    def _housekeeping(self) -> None:
        with self._lock:
            if self._reset.is_set():
                self._reset.clear()
                lines = self.meter.flush(self.now()) + self.meter.totals() + ["Totals reset to 0."]
                runs = self.meter.take_finished()
                self.meter.reset()
            else:
                lines = self.meter.tick(self.now())
                runs = self.meter.take_finished()
        self._show(lines)
        self._save(runs)

    def _finish(self) -> None:
        with self._lock:
            lines = self.meter.flush(self.now()) + self.meter.totals()
            runs = self.meter.take_finished()
        self._show(lines)
        self._save(runs)
        for key in list(self._sel.get_map().values()):
            try:
                key.fileobj.close()
            except OSError:
                pass
        self._sel.close()

    def _show(self, lines: list[str]) -> None:
        for line in lines:
            if self.quiet and "this second" in line:
                continue
            self.out(line)

    def _save(self, runs: list[Run]) -> None:
        if not self.csv_path or not runs:
            return
        new = not os.path.exists(self.csv_path) or os.path.getsize(self.csv_path) == 0
        with open(self.csv_path, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["ended_at", "sender", "bytes", "seconds", "avg_bytes_per_sec", "packets"])
            for r in runs:
                w.writerow([time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(r.ended)), r.sender, r.bytes,
                            int(round(r.seconds)), int(round(r.avg_bps)), r.packets])


def _watch_enter(sink: Sink) -> None:
    """Enter 를 누르면 합계를 보여 주고 0 으로 맞춥니다 (터미널에서 켰을 때만)."""
    try:
        for _line in sys.stdin:
            sink.request_reset()
    except (OSError, ValueError):
        pass


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="count bytes on the receiving side (team laptop, inside the team IoT network only)")
    ap.add_argument("--bind", action="append", metavar="ADDRESS",
                    help="address to listen on (default: every address of this computer). Given several times, only what arrives at those addresses is counted together")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT, help=f"port (default {DEFAULT_PORT}, the same as SINK_PORT in the device firmware)")
    ap.add_argument("--tcp", action="store_true", help="also count what arrives over TCP on the same port")
    ap.add_argument("--floor", type=float, default=DEFAULT_FLOOR, help="more than this many bytes in one second counts as a transfer")
    ap.add_argument("--gap", type=float, default=DEFAULT_GAP, help="this many quiet seconds counts as the end of a transfer")
    ap.add_argument("--csv", help="file to append one line to whenever a transfer ends")
    ap.add_argument("--quiet", action="store_true", help="leave out the per-second lines and show only the transfer-ended lines")
    a = ap.parse_args(argv)
    if not 1 <= a.port <= 65535:
        ap.error("the port must be between 1 and 65535")
    binds = a.bind or ["0.0.0.0"]
    where = ", ".join(binds)
    try:
        sink = Sink(binds, a.port, tcp=a.tcp, floor=a.floor, gap=a.gap, csv_path=a.csv, quiet=a.quiet)
    except ValueError as e:
        ap.error(str(e))
    except OSError as e:
        print(f"Cannot listen on port {a.port} of {where} ({e}). Check whether another program is using this port and "
              "whether the address you gave belongs to this computer.", file=sys.stderr)
        return 2
    print("Listening on UDP " + ", ".join(f"{b}:{sink.port}" for b in binds) + (" and TCP" if a.tcp else "") + ". "
          "Enter = show the totals and reset to 0, Ctrl+C = quit")
    if sys.stdin is not None and sys.stdin.isatty():
        threading.Thread(target=_watch_enter, args=(sink,), name="enter", daemon=True).start()
    try:
        sink.serve()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
