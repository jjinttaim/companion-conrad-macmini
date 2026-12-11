"""통신 통계를 IoT 공유기에서 읽기 (맥미니판).

라즈베리파이판에서는 Pi 가 IoT 핫스팟이라 자기 연결 기록(conntrack)을 읽었습니다. 맥미니에는
conntrack 이 없고 IoT 와이파이는 작은 OpenWrt 공유기가 맡으므로, 같은 글자를 공유기에서 가져옵니다.

    맥미니 (감사 프로세스)  --ssh, 읽기 전용 열쇠-->  공유기의 companion-stats
                                                      ### companion-stats 1
                                                      ### neigh        (ip neigh show)
                                                      ### conntrack    (/proc/net/nf_conntrack)
                                                      ### end

가져온 글자는 Pi 판과 같은 모양이라 collect.parse_conntrack, parse_ip_neigh, Collector 를 그대로 씁니다.

열쇠를 나눈 이유
- 감사의 열쇠는 공유기의 authorized_keys 에서 companion-stats 한 명령으로 묶여 있습니다 (forced command).
  이 열쇠로는 공유기 설정을 바꾸거나 다른 명령을 돌릴 수 없습니다. 설정은 deploy/router/setup_router.sh.
- 행정의 열쇠는 companion-neigh (주소와 MAC 표만) 로 묶여 있습니다. 설치 점검에서 우리 기기의 포트를
  볼 때만 씁니다. 행정은 연결 기록을 받지 않습니다.

끝 표시(### end)가 없으면 빈 글을 돌려주지 않고 CollectError 를 냅니다. 중간에 끊긴 답을 "통신이 없다"로
읽으면, 아무것도 못 본 감사가 "이상 없음"이라고 말하게 되기 때문입니다 (collect.SystemSource 와 같은 원칙).

알아 둘 한계
- 공유기의 연결 기록에는 공유기를 "거쳐 가는"(다른 주소 범위로 가는) 통신만 남습니다. 그래서 IoT 기기는
  게스트 와이파이(192.168.50.0/24)에, 맥미니는 유선 LAN(192.168.8.0/24)에 둡니다. 둘 사이의 통신도
  공유기를 거치므로 Pi 판과 똑같이 보입니다.
- 맥미니가 장악되면 이 숫자를 읽는 쪽이 믿을 수 없게 됩니다. 판사 칩은 이 숫자를 쓰지 않고 전파를 직접 잽니다.
"""

from __future__ import annotations

import subprocess
from typing import Callable, Optional

from .collect import CollectError, parse_ip_neigh

MARK = "### "
HEADER = "companion-stats"
NEIGH_HEADER = "companion-neigh"
VERSION = "1"
STATS_COMMAND = "companion-stats"     # 공유기의 /usr/bin/companion-stats (열쇠에 묶인 명령)
NEIGH_COMMAND = "companion-neigh"     # 공유기의 /usr/bin/companion-neigh


def split_router_output(text: str, header: str = HEADER) -> dict[str, str]:
    """공유기가 보낸 글을 {칸 이름: 글} 로 나눕니다. 머리 줄과 끝 표시가 없으면 CollectError.

    공유기 쪽 스크립트가 문제를 알릴 때는 `### error 이유` 한 줄을 보냅니다. 그것도 CollectError 로 올립니다.
    """
    lines = text.splitlines()
    first = next((ln.strip() for ln in lines if ln.strip()), "")
    if first != f"{MARK}{header} {VERSION}":
        shown = first[:80] if first else "nothing"
        raise CollectError(f"the router did not answer with '{MARK}{header} {VERSION}' (got: {shown}). "
                           "Run deploy/router/setup_router.sh again")
    sections: dict[str, list[str]] = {}
    current: Optional[str] = None
    ended = False
    started = False
    for raw in lines:
        line = raw.rstrip("\r")
        if line.startswith(MARK):
            word, _, rest = line[len(MARK):].strip().partition(" ")
            if not started:
                started = True                      # 머리 줄
                continue
            if word == "error":
                raise CollectError(f"the router reported a problem: {rest.strip()[:160] or 'unknown'}")
            if word == "end":
                ended = True
                current = None
                continue
            current = word
            sections.setdefault(current, [])
            continue
        if current is not None and not ended:
            sections[current].append(line)
    if not ended:
        raise CollectError("the router's answer was cut off (no '### end' line), so it is not used")
    return {name: "\n".join(body) + ("\n" if body else "") for name, body in sections.items()}


def ssh_command(host: str, user: str, key: str, known_hosts: str, port: int = 22,
                remote: str = STATS_COMMAND, connect_timeout: int = 5) -> list[str]:
    """공유기에 붙는 ssh 명령. 암호를 묻지 않고(BatchMode), 설치 때 적어 둔 공유기 열쇠와 다르면 붙지 않습니다."""
    if not host or host.startswith("-") or not user or user.startswith("-"):
        raise CollectError(f"network.router_host or router_user in the config is not usable: {user!r}@{host!r}")
    return [
        "ssh", "-T", "-F", "/dev/null",
        "-o", "BatchMode=yes",
        "-o", "IdentitiesOnly=yes",
        "-o", "PasswordAuthentication=no",
        "-o", "StrictHostKeyChecking=yes",
        "-o", f"UserKnownHostsFile={known_hosts}",
        "-o", "GlobalKnownHostsFile=/dev/null",
        "-o", f"ConnectTimeout={int(connect_timeout)}",
        "-o", "LogLevel=ERROR",
        "-i", key, "-p", str(int(port)),
        f"{user}@{host}", remote,
    ]


class RouterSource:
    """공유기에서 연결 기록과 이웃 표를 가져옵니다. collect.SystemSource 와 같은 자리에 씁니다 (read()).

    runner 는 시험에서 ssh 를 흉내 내려고 바꿔 끼우는 자리입니다 (subprocess.run 과 같은 모양).
    """

    def __init__(self, host: str, user: str = "root", key: str = "", known_hosts: str = "",
                 port: int = 22, timeout: float = 15.0, remote: str = STATS_COMMAND,
                 header: str = HEADER, runner: Callable = subprocess.run):
        self.host, self.user, self.key, self.known_hosts, self.port = host, user, key, known_hosts, port
        self.timeout, self.remote, self.header = timeout, remote, header
        self._runner = runner

    @classmethod
    def from_config(cls, cfg, runner: Callable = subprocess.run) -> "RouterSource":
        n = cfg.network
        return cls(n.router_host, n.router_user, cfg.resolve(n.router_key), cfg.resolve(n.router_known_hosts),
                   n.router_port, runner=runner)

    @classmethod
    def neigh_from_config(cls, cfg, runner: Callable = subprocess.run) -> "RouterSource":
        """행정이 쓰는 것: 주소와 MAC 표만 주는 열쇠(router_exec_key)로 붙습니다."""
        n = cfg.network
        return cls(n.router_host, n.router_user, cfg.resolve(n.router_exec_key), cfg.resolve(n.router_known_hosts),
                   n.router_port, remote=NEIGH_COMMAND, header=NEIGH_HEADER, runner=runner)

    def _fetch(self) -> dict[str, str]:
        cmd = ssh_command(self.host, self.user, self.key, self.known_hosts, self.port, self.remote)
        try:
            done = self._runner(cmd, capture_output=True, text=True, timeout=self.timeout, check=False)
        except FileNotFoundError:
            raise CollectError("the ssh command is missing (macOS and Linux both ship it as /usr/bin/ssh)") from None
        except subprocess.TimeoutExpired:
            raise CollectError(f"the router ({self.host}) did not answer within {self.timeout:.0f} seconds") from None
        except OSError as e:
            raise CollectError(f"could not run ssh ({e})") from None
        if done.returncode != 0:
            said = (done.stderr or "").strip().splitlines()
            why = f": {said[-1][:160]}" if said else ""
            raise CollectError(f"ssh to the router ({self.user}@{self.host}) failed (exit status {done.returncode}{why}). "
                               "Check the cable, and run deploy/router/setup_router.sh again if the router was reset")
        return split_router_output(done.stdout or "", self.header)

    def sections(self) -> dict[str, str]:
        """공유기의 답을 {칸 이름: 글} 로 (state, neigh, conntrack). 설치 확인 도구(tools/router_probe.py)가 씁니다."""
        return self._fetch()

    def read(self) -> tuple[str, str]:
        """(연결 기록 글, 이웃 표 글). collect.Collector.poll 이 받는 모양 그대로."""
        parts = self._fetch()
        missing = [name for name in ("conntrack", "neigh") if name not in parts]
        if missing:
            raise CollectError(f"the router's answer has no {' and no '.join(missing)} part")
        return parts["conntrack"], parts["neigh"]

    def read_neigh(self) -> dict[str, str]:
        """{IP: MAC}. 행정의 설치 점검용."""
        parts = self._fetch()
        if "neigh" not in parts:
            raise CollectError("the router's answer has no neigh part")
        return parse_ip_neigh(parts["neigh"])
