"""통신 통계 수집: Pi 가 IoT 핫스팟(공유기) 역할을 하므로, 기기별 통신을 Pi 의
연결 기록(conntrack)에서 읽어 숫자 12개의 재료를 만듭니다.

보는 것은 "얼마나, 몇 군데로, 처음 보는 곳인지" 같은 숫자뿐입니다. 영상 내용이나
비밀번호, 도메인 이름은 쓰지 않습니다. 목적지 주소도 그대로 넘기지 않고
"집 밖인가", "처음 보는가"만 세어서 숫자로 넘깁니다.

준비 (Pi 에서 한 번, deploy/setup_pi.sh 가 해 줍니다):
    sudo sysctl -w net.netfilter.nf_conntrack_acct=1   # 연결별 바이트 수 세기 켜기
    sudo apt install conntrack

구조: 글자를 파싱하는 함수(parse_*)와 Collector.collect() 는 명령을 부르지 않는 순수한
계산이라 보드 없이 시험할 수 있고, 실제 명령을 부르는 것은 SystemSource 하나뿐입니다.

알아 둘 한계
- conntrack 은 Pi 를 거쳐 가는 통신만 봅니다. 같은 와이파이 안에서 기기끼리 직접 주고받는
  통신은 안 보입니다 (핫스팟의 "기기 간 격리"를 켜면 그런 통신 자체가 막힙니다).
- 두 번의 수집 사이에 시작해서 끝난 짧은 연결은 놓칩니다.
- Pi 가 장악되면 이 숫자는 믿을 수 없습니다. 그래서 판사 칩은 이 숫자를 쓰지 않고
  전파를 직접 잽니다.
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import re
import secrets
import subprocess
from dataclasses import dataclass, field
from typing import Optional

from ..model import Device
from .features import DeviceWindow

MAX_KNOWN_DEST = 4096       # 기기마다 기억하는 "본 적 있는 목적지" 수의 상한


@dataclass(frozen=True)
class ConnEntry:
    """conntrack 한 줄 = 연결 하나. 원래 방향(연결을 건 쪽 → 받은 쪽)과 응답 방향."""

    proto: str
    orig_src: str
    orig_dst: str
    orig_sport: str
    orig_dport: str
    orig_bytes: int       # 연결을 건 쪽이 보낸 바이트
    reply_src: str        # 응답하는 쪽의 실제 주소 (포트 포워딩이면 orig_dst 와 다름)
    reply_dst: str
    reply_bytes: int      # 응답하는 쪽이 보낸 바이트
    has_bytes: bool       # 바이트 세기(acct)가 켜져 있는가

    @property
    def key(self) -> tuple:
        return (self.proto, self.orig_src, self.orig_dst, self.orig_sport, self.orig_dport)


_KV = re.compile(r"(\w+)=(\S+)")
_PROTOS = ("tcp", "udp", "icmp", "icmpv6", "sctp", "gre", "udplite", "dccp")


def parse_conntrack(text: str) -> list[ConnEntry]:
    """`conntrack -L -o extended` 출력을 연결 목록으로.

    한 줄에 src/dst/sport/dport/packets/bytes 가 방향마다 한 번씩, 두 번 나옵니다.
    첫 묶음이 원래 방향, 둘째가 응답 방향입니다. 바이트 세기(acct)가 꺼져 있으면
    bytes= 가 없으므로 0 으로 두고 has_bytes 를 False 로 합니다.
    """
    entries: list[ConnEntry] = []
    for line in text.splitlines():
        line = line.strip()
        if not line or "src=" not in line:
            continue
        proto = ""
        for t in line.split()[:4]:
            if t in _PROTOS:
                proto = t
                break
        groups: list[dict[str, str]] = []
        for k, v in _KV.findall(line):
            if k == "src":
                groups.append({})
            if groups:
                groups[-1].setdefault(k, v)
        if not groups:
            continue
        orig = groups[0]
        reply = groups[1] if len(groups) > 1 else {}
        try:
            entries.append(ConnEntry(
                proto=proto,
                orig_src=orig.get("src", ""), orig_dst=orig.get("dst", ""),
                orig_sport=orig.get("sport", ""), orig_dport=orig.get("dport", ""),
                orig_bytes=int(orig.get("bytes", "0")),
                reply_src=reply.get("src", orig.get("dst", "")),
                reply_dst=reply.get("dst", orig.get("src", "")),
                reply_bytes=int(reply.get("bytes", "0")),
                has_bytes="bytes" in orig,
            ))
        except ValueError:
            continue
    return entries


def parse_ip_neigh(text: str) -> dict[str, str]:
    """`ip neigh` 출력을 {IP: MAC(소문자)} 로. 연결된 기기의 IP→MAC 표."""
    table: dict[str, str] = {}
    for line in text.splitlines():
        parts = line.split()
        if "lladdr" in parts and parts.index("lladdr") + 1 < len(parts):
            if parts[-1] in ("FAILED", "INCOMPLETE"):
                continue
            table[parts[0]] = parts[parts.index("lladdr") + 1].lower()
    return table


def _in_nets(ip: str, nets: list) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return any(addr.version == n.version and addr in n for n in nets)


def is_local_only(ip: str) -> bool:
    """어느 망에도 속하지 않는 특수 주소(멀티캐스트, 브로드캐스트, 링크 로컬 등)인가."""
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return True
    return (addr.is_multicast or addr.is_loopback or addr.is_link_local or addr.is_unspecified
            or ip == "255.255.255.255")


class Baseline:
    """기기별, 시간대별 평소 송신량(지수이동평균)과 "본 적 있는 목적지" 기억.

    목적지 주소는 그대로 저장하지 않고, 파일마다 다른 소금값을 섞은 해시의 앞부분만 저장합니다.
    "처음 보는 곳인가"를 세는 데는 그것으로 충분합니다.
    """

    def __init__(self, path: Optional[str] = None, alpha: float = 0.1):
        self.path = path
        self.alpha = alpha
        self.tx: dict[str, dict[str, float]] = {}       # {mac: {"hh": 분당 평균 송신 바이트}}
        self.known: dict[str, list[str]] = {}           # {mac: [목적지 해시, ...]}
        self.salt = secrets.token_hex(8)
        if path and os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if isinstance(raw, dict) and "tx" in raw:
                self.tx = {str(m): {str(h): float(v) for h, v in slots.items()}
                           for m, slots in raw.get("tx", {}).items()}
                self.known = {str(m): [str(x) for x in v] for m, v in raw.get("known", {}).items()}
                self.salt = str(raw.get("salt", self.salt))
            elif isinstance(raw, dict):       # 예전 형식: {mac: {"hh": avg}}
                self.tx = {str(m): {str(h): float(v) for h, v in slots.items()}
                           for m, slots in raw.items() if isinstance(slots, dict)}
        self._known_sets = {m: set(v) for m, v in self.known.items()}

    # ---- 평소 송신량 ----
    def get(self, mac: str, hour: int, default: float) -> float:
        """이 기기의 이 시간대 평소 송신량. 그 시간대를 아직 못 배웠으면 배운 시간대들의 평균,
        아무것도 못 배웠으면 default 를 돌려줍니다."""
        slots = self.tx.get(mac, {})
        key = f"{hour:02d}"
        if key in slots:
            return slots[key]
        if slots:
            return sum(slots.values()) / len(slots)
        return default

    def has(self, mac: str, hour: int) -> bool:
        return f"{hour:02d}" in self.tx.get(mac, {})

    def update(self, mac: str, hour: int, tx_per_min: float) -> None:
        slot = self.tx.setdefault(mac, {})
        key = f"{hour:02d}"
        if key in slot:
            slot[key] = (1 - self.alpha) * slot[key] + self.alpha * tx_per_min
        else:
            slot[key] = tx_per_min

    # ---- 본 적 있는 목적지 ----
    def _digest(self, ip: str) -> str:
        return hashlib.sha256(f"{self.salt}|{ip}".encode()).hexdigest()[:16]

    def seen_before(self, mac: str, ip: str, remember: bool = True) -> bool:
        """이 기기가 이 목적지와 통신한 적이 있는가. remember 면 이번 것을 기억해 둡니다."""
        h = self._digest(ip)
        known = self._known_sets.setdefault(mac, set())
        if h in known:
            return True
        if remember and len(known) < MAX_KNOWN_DEST:
            known.add(h)
            self.known.setdefault(mac, []).append(h)
        return False

    def save(self) -> None:
        if not self.path:
            return
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"tx": self.tx, "known": self.known, "salt": self.salt}, f)
        os.replace(tmp, self.path)


class CollectError(Exception):
    """통신 기록을 읽지 못했습니다. 글은 사람이 기록(journalctl)에서 읽을 한 줄입니다."""


class SystemSource:
    """실제 Pi 에서 conntrack 과 ip neigh 를 불러 글자를 가져옵니다.

    명령이 없거나 실패하면 빈 글을 돌려주지 않고 CollectError 를 냅니다. 빈 글은 "통신이 없다"로 읽혀서,
    권한이 없어 아무것도 못 읽는 감사가 "이상 없음"이라고 말하게 되기 때문입니다.
    """

    def __init__(self, interface: str = ""):
        self.interface = interface

    @staticmethod
    def _run(cmd: list[str], timeout: float, hint: str) -> str:
        try:
            done = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
        except FileNotFoundError:
            raise CollectError(f"the {cmd[0]} command is missing ({hint})") from None
        except subprocess.TimeoutExpired:
            raise CollectError(f"{cmd[0]} did not finish within {timeout:.0f} seconds") from None
        except OSError as e:
            raise CollectError(f"could not run {cmd[0]} ({e})") from None
        if done.returncode != 0:
            said = (done.stderr or "").strip().splitlines()
            why = f": {said[-1][:160]}" if said else ""
            raise CollectError(f"{' '.join(cmd)} failed (exit status {done.returncode}{why})")
        return done.stdout

    def read(self) -> tuple[str, str]:
        ct = self._run(["conntrack", "-L", "-o", "extended"], 10,
                       "sudo apt install conntrack. deploy/setup_pi.sh installs it")
        cmd = ["ip", "neigh", "show"] + (["dev", self.interface] if self.interface else [])
        ng = self._run(cmd, 5, "sudo apt install iproute2")
        return ct, ng


def make_source(cfg):
    """설정에 맞는 통신 기록 출처. local: 이 컴퓨터가 IoT 핫스팟(Pi 판) / router: IoT 공유기에서 읽음(맥미니판)."""
    if cfg.network.source == "router":
        from .router import RouterSource
        return RouterSource.from_config(cfg)
    return SystemSource(cfg.network.iot_interface)


@dataclass
class Collector:
    """연결 기록 스냅샷을 직전 것과 비교해 기기별 통계(분당 값)를 냅니다.

    home_net: IoT 망 주소 범위(예: "192.168.50.0/24"). 이 범위 밖의 상대는 모두 "집 밖"으로 셉니다.
              공인 주소인지가 아니라 "우리 IoT 망이 아닌 곳"인지를 보므로, 윗단 공유기 뒤의
              다른 기기(예: 팀 노트북)로 보내는 것도 집 밖으로 셉니다.
    """

    devices: list[Device]
    home_net: str = "192.168.50.0/24"
    baseline: Baseline = field(default_factory=Baseline)

    def __post_init__(self) -> None:
        self._nets = [ipaddress.ip_network(n.strip(), strict=False)
                      for n in self.home_net.split(",") if n.strip()]
        self._prev: dict[tuple, tuple[int, int]] = {}
        self._primed = False
        self._last_t: Optional[float] = None
        self.acct_enabled: Optional[bool] = None    # 바이트 세기가 켜져 있나 (모르면 None)
        self.seen_devices: set[str] = set()         # 이번 수집에서 IP 가 확인된 기기

    def collect(self, conntrack_text: str, neigh_text: str, hour_of_day: float,
                approved: Optional[dict[str, bool]] = None,
                update_baseline: bool = False,
                now: Optional[float] = None) -> dict[str, DeviceWindow]:
        """현재 스냅샷으로 {기기 이름: DeviceWindow} 를 만듭니다. 값은 분당으로 맞춥니다.

        approved: {기기 이름: 사용자 승인 상태}. 판사 칩 상태에서 가져옵니다.
        update_baseline: True 면 이번 값을 평소 기준에 반영합니다 (정상 수집 기간에만 켬).
        now: 수집 시각(초). 주면 직전 수집과의 간격으로 분당 값으로 환산합니다. 안 주면 1분으로 봅니다.

        처음 한 번은 기준 스냅샷만 잡고 0 을 돌려줍니다 (그 전부터 쌓인 바이트를 이번 구간의
        통신으로 잘못 세지 않기 위해서).
        """
        approved = approved or {}
        entries = parse_conntrack(conntrack_text)
        ip_to_mac = parse_ip_neigh(neigh_text)
        mac_to_dev = {d.mac: d for d in self.devices if d.mac}
        ip_to_dev = {ip: mac_to_dev[mac] for ip, mac in ip_to_mac.items() if mac in mac_to_dev}
        self.seen_devices = {d.name for d in ip_to_dev.values()}
        if entries:
            self.acct_enabled = any(e.has_bytes for e in entries)

        scale = 1.0
        if now is not None and self._last_t is not None and now > self._last_t:
            scale = 60.0 / max(now - self._last_t, 1.0)
        if now is not None:
            self._last_t = now

        agg: dict[str, dict] = {
            d.name: dict(tx=0, rx=0, conns=0, new_conns=0, ext=0, new_dest=0)
            for d in self.devices if d.mac
        }
        cur: dict[tuple, tuple[int, int]] = {}
        for e in entries:
            cur[e.key] = (e.orig_bytes, e.reply_bytes)
            is_new = self._primed and e.key not in self._prev
            p_orig, p_reply = self._prev.get(e.key, (0, 0) if self._primed else (e.orig_bytes, e.reply_bytes))
            if e.orig_bytes < p_orig or e.reply_bytes < p_reply:
                p_orig, p_reply = 0, 0        # 같은 번호를 쓰는 새 연결: 처음부터 다시 센다
                is_new = self._primed
            d_orig, d_reply = e.orig_bytes - p_orig, e.reply_bytes - p_reply

            # 이 연결에 걸린 우리 기기를 찾는다. 기기가 건 연결이면 원래 방향이 송신이고,
            # 밖에서 기기로 들어온 연결(포트 포워딩 포함)이면 응답 방향이 기기의 송신이다.
            sides = []
            if e.orig_src in ip_to_dev:
                sides.append((ip_to_dev[e.orig_src], d_orig, d_reply, e.orig_dst))
            if e.reply_src in ip_to_dev and e.reply_src != e.orig_src:
                sides.append((ip_to_dev[e.reply_src], d_reply, d_orig, e.orig_src))
            for dev, tx, rx, peer in sides:
                a = agg[dev.name]
                a["tx"] += tx
                a["rx"] += rx
                a["conns"] += 1
                if is_new:
                    a["new_conns"] += 1
                if is_local_only(peer):
                    continue
                if not _in_nets(peer, self._nets):
                    a["ext"] += 1
                # 처음 한 번(기준 잡기)에는 기억만 하고 "처음 보는 곳"으로 세지 않는다
                if not self.baseline.seen_before(dev.mac, peer) and self._primed:
                    a["new_dest"] += 1
        self._prev = cur
        was_primed, self._primed = self._primed, True

        hour_int = int(hour_of_day) % 24
        windows: dict[str, DeviceWindow] = {}
        for d in self.devices:
            if not d.mac:
                continue
            a = agg[d.name]
            tx_per_min = a["tx"] * scale
            base = self.baseline.get(d.mac, hour_int, default=tx_per_min)
            windows[d.name] = DeviceWindow(
                tx_bytes=float(tx_per_min), rx_bytes=float(a["rx"] * scale),
                conn_count=float(a["conns"]), new_dest_count=float(a["new_dest"]),
                external_dest_count=float(a["ext"]), new_conn_count=float(a["new_conns"] * scale),
                tx_baseline=float(base), hour_of_day=hour_of_day, kind=d.kind,
                user_approved=bool(approved.get(d.name, False)),
            )
            # 기준 잡기(첫 번째)의 0 을 "평소"로 배우면 안 된다
            if update_baseline and was_primed and d.name in self.seen_devices:
                self.baseline.update(d.mac, hour_int, float(tx_per_min))
        return windows

    def poll(self, source: SystemSource, hour_of_day: float,
             approved: Optional[dict[str, bool]] = None, update_baseline: bool = False,
             now: Optional[float] = None) -> dict[str, DeviceWindow]:
        """실제 Pi 에서 한 번 수집합니다."""
        ct, ng = source.read()
        return self.collect(ct, ng, hour_of_day, approved, update_baseline, now)
