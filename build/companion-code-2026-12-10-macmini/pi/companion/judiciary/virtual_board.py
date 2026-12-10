"""가짜 시리얼 포트 뒤에 세운 판사 칩: 보드 없이 제품 구성 그대로 돌려 보기 위한 개발 도구.

판사 칩 시뮬레이터(firmware/host/judge_sim, 보드에 올라가는 판정 코드 그대로)를 리눅스와 맥의 가짜 터미널
(pty) 뒤에 세웁니다. 설정의 judge.port 에 이 포트 이름을 적으면 허브는 진짜 USB 시리얼을 쓸 때와 똑같은
코드(SerialJudgeLink)로 붙습니다. 그래서 보드가 오기 전에도 허브, 감사, 행정, 화면을 따로따로 켜는 제품
구성을 노트북에서 끝까지 돌려 볼 수 있습니다.

    python -m companion virtual-judge --config config.yaml
        포트 이름이 나옵니다 (예: /dev/pts/5). 다른 터미널에서 judge.port 를 그 이름으로 바꾸고 허브를 켭니다.
        이 창에서 입력하는 명령으로 사람과 전파를 흉내 냅니다:
            btn            버튼을 짧게 누름 (승인)
            btn long       버튼을 길게 누름 (승인 거두기)
            air living 220000    living 이 초당 220,000 바이트를 보내는 중
            ap 11          핫스팟이 11번 채널로 옮겨 감 (ap off = 핫스팟 꺼짐)
            quit

진짜 보드와 다른 점: 전파는 "기기가 초당 몇 바이트를 보낸다"는 숫자 하나로 단순화한 모형이고, USB 선이
뽑히는 일, 릴레이의 실제 전기 동작, 플래시 잠금은 흉내 내지 않습니다. 윈도우에서는 쓸 수 없습니다 (pty 없음).
"""

from __future__ import annotations

import os
import threading
import time
from typing import Callable, Optional

from .judge_link import SimJudgeLink


class _ForwardingSim(SimJudgeLink):
    """판사가 내보낸 줄을 그대로 다른 곳(가짜 시리얼)에도 흘려 주는 시뮬레이터 연결."""

    def __init__(self, forward: Callable[[str], None], **kw):
        self._forward = forward
        super().__init__(**kw)

    def _handle_line(self, line: str) -> None:
        if not line.startswith("#"):
            self._forward(line)
        super()._handle_line(line)


class VirtualBoard:
    """pty 뒤의 판사 칩. port 에 적힌 이름을 시리얼 포트처럼 열면 됩니다.

    devices, options 는 SimJudgeLink 와 같습니다 (runtime.sim_device_table(cfg) 를 넘기면 설정의 기기 그대로).
    realtime=True 면 스스로 시간을 흘려보내고, False 면 advance() 로 직접 흘립니다 (시험용).
    """

    def __init__(self, devices: Optional[list[tuple]] = None, realtime: bool = True, **options):
        import tty

        self._master, self._slave = os.openpty()
        tty.setraw(self._slave)                      # 받은 글자를 되돌려 보내지(echo) 않게
        self.port = os.ttyname(self._slave)
        self._wlock = threading.Lock()
        self._stop = threading.Event()
        self.sim = _ForwardingSim(self._to_serial, devices=devices, **options)
        self._threads = [threading.Thread(target=self._from_serial, name="vboard-rx", daemon=True)]
        if realtime:
            self._threads.append(threading.Thread(target=self._clock, name="vboard-clock", daemon=True))
        for t in self._threads:
            t.start()

    # ---- 판사 → Pi ----
    def _to_serial(self, line: str) -> None:
        try:
            with self._wlock:
                os.write(self._master, (line + "\r\n").encode("utf-8"))
        except OSError:
            pass                                     # 아무도 포트를 열지 않았을 때는 버린다

    # ---- Pi → 판사 ----
    def _from_serial(self) -> None:
        import select

        buf = b""
        while not self._stop.is_set():
            try:
                # read 에 그대로 매달려 있으면 close() 가 포트를 닫아도 커널이 이 읽기가 끝날 때까지 포트를
                # 살려 둬서, 상대는 선이 뽑힌 줄 모른다. 그래서 0.1초마다 깨어나 멈출 때인지 본다.
                ready, _, _ = select.select([self._master], [], [], 0.1)
                if not ready:
                    continue
                chunk = os.read(self._master, 1024)
            except (OSError, ValueError):
                if self._stop.wait(0.05):            # 상대가 포트를 닫으면 잠깐 오류가 난다: 다시 기다린다
                    return
                continue
            if not chunk:
                continue
            buf += chunk
            if len(buf) > 4096 and b"\n" not in buf:
                buf = b""                            # 줄바꿈 없이 너무 길면 버린다 (보드의 수신 버퍼와 같은 생각)
            while b"\n" in buf:
                raw, buf = buf.split(b"\n", 1)
                line = raw.decode("ascii", "replace").strip()
                if not line or line.startswith("!"):
                    continue                         # "!" 로 시작하는 줄은 시뮬레이터의 시험 손잡이라 시리얼로는 못 보낸다
                try:
                    self.sim.send_raw_line(line)
                except (ValueError, RuntimeError, OSError):
                    pass

    def _clock(self, period: float = 0.1) -> None:
        last = time.monotonic()
        while not self._stop.wait(period):
            now = time.monotonic()
            ms, last = int((now - last) * 1000), now
            try:
                self.sim.advance(ms)
            except (RuntimeError, OSError, ValueError):
                return

    # ---- 손잡이 ----
    def advance(self, ms: int) -> None:
        self.sim.advance(ms)

    def command(self, text: str) -> str:
        """터미널에서 받은 한 줄 명령을 실행하고, 한 일을 한 줄로 돌려줍니다."""
        words = text.split()
        if not words:
            return ""
        try:
            if words[0] == "btn":
                long = len(words) > 1 and words[1] == "long"
                self.sim.press_button(long=long)
                return "Long press on the button" if long else "Button pressed"
            if words[0] == "air" and len(words) == 3:
                self.sim.set_air(words[1], int(words[2]))
                return f"{words[1]} is sending {int(words[2])} bytes per second"
            if words[0] == "ap" and len(words) == 2:
                self.sim.set_ap(None if words[1] == "off" else int(words[1]))
                return "The hotspot is off" if words[1] == "off" else f"The hotspot is on channel {int(words[1])}"
        except (ValueError, RuntimeError) as e:
            return f"Failed: {e}"
        return "Commands: btn | btn long | air <device> <bytes/sec> | ap <channel|off> | quit"

    def close(self) -> None:
        if self._stop.is_set():
            return
        self._stop.set()
        for t in self._threads:                      # 포트를 닫기 전에 읽던 스레드부터 끝낸다
            if t is not threading.current_thread():
                t.join(timeout=2)
        self.sim.close()
        for fd in (self._master, self._slave):
            try:
                os.close(fd)
            except OSError:
                pass
