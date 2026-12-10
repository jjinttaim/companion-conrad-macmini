"""가짜 통신 기록: 보드와 카메라 없이 감사 쪽을 끝까지 돌려 보기 위한 것.

실제 Pi 에서는 collect.SystemSource 가 `conntrack -L` 과 `ip neigh` 를 부릅니다. 이 파일은
같은 모양의 글자를 지어내는 대역입니다. 데모(judge.mode: sim), 실험 실행기의 모의 모드,
시험에서 씁니다. 여기서 나온 수치는 실험 결과가 아닙니다.
"""

from __future__ import annotations

import ipaddress
import threading
from typing import Optional

from ..model import Device


class SimTraffic:
    """기기별 "연결"을 들고 있다가, 시간이 흐른 만큼 바이트를 쌓아 conntrack 글자로 보여 줍니다."""

    def __init__(self, devices: list[Device], home_net: str = "192.168.50.0/24",
                 wan_ip: str = "10.0.0.5", interface: str = "wlan0"):
        net = ipaddress.ip_network(home_net.split(",")[0].strip(), strict=False)
        hosts = net.hosts()
        next(hosts)                                    # .1 은 Pi(공유기) 몫
        self.ips: dict[str, str] = {}
        self.macs: dict[str, str] = {}
        for d in devices:
            if d.mac:
                for _ in range(10 if not self.ips else 1):
                    ip = str(next(hosts))
                self.ips[d.name] = ip
                self.macs[d.name] = d.mac
        self.wan_ip = wan_ip
        self.interface = interface
        self._net = net
        # (기기, 상대, 포트, 연결 이름) → [tx_bps, rx_bps, tx, rx, sport, proto, inbound, visible]
        self._flows: dict[tuple, list] = {}
        self._next_sport = 40000
        self._offline: set[str] = set()
        self._lock = threading.Lock()

    def set_flow(self, device: str, dest_ip: str, tx_bps: float, rx_bps: Optional[float] = None,
                 dport: int = 443, proto: str = "tcp", inbound: bool = False,
                 visible: bool = True, conn: str = "") -> None:
        """기기가 dest_ip 로 초당 tx_bps 바이트를 보내는 연결을 만들거나 속도를 바꿉니다.

        inbound: 상대가 기기로 걸어 들어온 연결 (예: Pi 의 중계가 카메라 영상을 끌어오는 경우,
                 포트 포워딩으로 밖에서 받아 가는 경우). 기기가 보내는 양은 같지만 연결 기록에는
                 응답 방향으로 적힙니다.
        conn:    같은 상대, 같은 포트로 맺은 연결이 둘 이상일 때 서로를 가르는 이름
                 (예: 승인된 원격 보기의 연결과, 따로 열려 있던 길로 들어온 연결).
        visible: False 면 Pi 의 연결 기록에 안 남는 통신입니다 (같은 와이파이 안에서 직접 주고받거나,
                 Pi 가 장악되어 기록을 숨기는 경우). 전파로는 여전히 나가므로 판사 칩은 잽니다.
        """
        if device not in self.ips:
            raise KeyError(device)
        with self._lock:
            key = (device, dest_ip, int(dport), conn)
            f = self._flows.get(key)
            if f is None:
                self._next_sport += 1
                f = self._flows[key] = [0.0, 0.0, 0.0, 0.0, self._next_sport, proto, bool(inbound), bool(visible)]
            f[0] = float(tx_bps)
            f[1] = float(rx_bps if rx_bps is not None else tx_bps * 0.05)
            f[6], f[7] = bool(inbound), bool(visible)

    def sent_bytes(self, device: str, dest_ip: str, dport: int = 443, conn: str = "") -> float:
        """이 연결로 지금까지 기기가 보낸 바이트 (실험 기록용)."""
        with self._lock:
            f = self._flows.get((device, dest_ip, int(dport), conn))
            return float(f[2]) if f else 0.0

    def end_flow(self, device: str, dest_ip: str, dport: int = 443, conn: str = "") -> None:
        with self._lock:
            self._flows.pop((device, dest_ip, int(dport), conn), None)

    def end_all(self, device: str) -> None:
        with self._lock:
            for key in [k for k in self._flows if k[0] == device]:
                del self._flows[key]

    def _inside(self, ip: str) -> bool:
        try:
            return ipaddress.ip_address(ip) in self._net
        except ValueError:
            return False

    def set_online(self, device: str, online: bool) -> None:
        """전원이 끊긴 기기는 통신하지 않고 주소 표에서도 빠집니다."""
        with self._lock:
            (self._offline.discard if online else self._offline.add)(device)

    def total_tx_bps(self, device: str) -> float:
        with self._lock:
            if device in self._offline:
                return 0.0
            return sum(f[0] for k, f in self._flows.items() if k[0] == device)

    def advance(self, sec: float) -> None:
        with self._lock:
            for (device, _dest, _port, _conn), f in self._flows.items():
                if device in self._offline:
                    continue
                f[2] += f[0] * sec
                f[3] += f[1] * sec

    def read(self) -> tuple[str, str]:
        with self._lock:
            lines = []
            for (device, dest, dport, _conn), (_t, _r, tx, rx, sport, proto, inbound, visible) in self._flows.items():
                if not visible:
                    continue
                num = {"tcp": 6, "udp": 17}.get(proto, 6)
                state = "ESTABLISHED " if proto == "tcp" else ""
                head = f"ipv4     2 {proto}      {num} 431999 {state}"
                if inbound:
                    # 상대가 건 연결. 기기가 보낸 것은 응답 방향에 적힌다.
                    #   집 안의 상대(Pi 자신의 중계, 같은 망의 기기): 상대 → 기기
                    #   집 밖의 상대(포트 포워딩):                    상대 → Pi 의 바깥 주소 → 기기
                    to = self.ips[device] if self._inside(dest) else self.wan_ip
                    lines.append(
                        f"{head}src={dest} dst={to} sport={sport} dport={dport} "
                        f"packets={int(rx // 1000) + 1} bytes={int(rx)} "
                        f"src={self.ips[device]} dst={dest} sport={dport} dport={sport} "
                        f"packets={int(tx // 1000) + 1} bytes={int(tx)} [ASSURED] mark=0 use=1")
                    continue
                lines.append(
                    f"{head}src={self.ips[device]} dst={dest} "
                    f"sport={sport} dport={dport} packets={int(tx // 1000) + 1} bytes={int(tx)} "
                    f"src={dest} dst={self.wan_ip} sport={dport} dport={sport} "
                    f"packets={int(rx // 1000) + 1} bytes={int(rx)} [ASSURED] mark=0 use=1")
            neigh = [f"{ip} dev {self.interface} lladdr {self.macs[name]} REACHABLE"
                     for name, ip in self.ips.items() if name not in self._offline]
        return "\n".join(lines) + "\n", "\n".join(neigh) + "\n"
