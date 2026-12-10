"""모의(합성) 통신 데이터 생성기.

실제 수치는 카메라가 도착해 1주일 치 평소 통신을 모으고, 팀이 모의 공격을 돌려
만든 데이터로 학습합니다. 그 전까지, 그리고 실험 실행기가 보드 없이 돌 때를 위해,
"그럴듯한" 숫자를 만들어 주는 생성기입니다.

여기 숫자는 자리 표시용 가정값입니다. 실제 데이터가 생기면 `python -m companion train` 으로
학습을 다시 하세요. 이 파일의 분포가 실제와 똑같을 필요는 없고, 모델 코드와 실험
실행기가 실제 데이터 없이도 끝까지 돈다는 것을 보이는 용도입니다.

정답(정상, 검토, 위험)은 사람이 손으로 붙이지 않고 rule.py 의 기준으로 매깁니다. 그래서 이 데이터로
만든 연습용 모델은 "문서에 적은 기준을 흉내 내는 신경망"입니다. 송신량을 평소의 1배에서 100배까지
고르게 뽑는 것도 그 때문입니다: 특정 크기의 공격만 보여 주면 그 사이 크기를 놓치는 모델이 됩니다.
"""

from __future__ import annotations

import math
from typing import Optional

import numpy as np

from ..model import DeviceKind
from .features import DeviceWindow
from .rule import BULK_BYTES_PER_MIN, NOTABLE_BYTES_PER_MIN, QUIET_KINDS, rule_verdict

# 라벨: 0 정상, 1 검토(미묘한 이상), 2 위험(뚜렷한 공격)
LABEL_NORMAL, LABEL_REVIEW, LABEL_HIGH = 0, 1, 2

CAMERA_USUAL_PER_MIN = 350_000      # 카메라가 평소 1분에 올리는 양 (가정)
QUIET_USUAL_PER_MIN = 2_400         # 플러그, 전구, 센서가 평소 1분에 보내는 양 (가정)
PRACTICE_ROWS_PER_CLASS = 1200      # 연습용 모델의 학습량. 이보다 적으면 기준 근처(평소의 4~6배)의 판정이 흔들린다
SCENARIOS = ("normal", "raised", "newplace", "stream", "beacon", "chatty", "exfil", "burst", "any")


def _log_uniform(rng: np.random.Generator, lo: float, hi: float) -> float:
    return float(math.exp(rng.uniform(math.log(lo), math.log(hi))))


def _usual(kind: DeviceKind, rng: np.random.Generator) -> float:
    """이 기기의 평소 분당 송신량. 집마다, 기기마다 다르다고 보고 넓게 뽑습니다."""
    if kind == DeviceKind.CAMERA:
        return float(np.clip(rng.lognormal(math.log(CAMERA_USUAL_PER_MIN), 0.3), 80_000, 1_500_000))
    return float(np.clip(rng.lognormal(math.log(QUIET_USUAL_PER_MIN), 0.5), 300, 20_000))


def _window(kind: DeviceKind, rng: np.random.Generator, hour: float, *, tx: float, base: float,
            new_dest: int = 0, inside_conns: int = 0, outside: Optional[bool] = None,
            new_conns: Optional[int] = None, approved: bool = False, rx_times: float = 1.0) -> DeviceWindow:
    """숫자 묶음 하나. outside 를 안 주면 기기 종류에 맞는 평소 모양(카메라는 전부 제조사 클라우드)."""
    if kind == DeviceKind.CAMERA:
        ext = int(rng.integers(1, 4))                  # 제조사 클라우드와의 연결
        rx = max(rng.normal(120_000, 40_000), 5_000)
    else:
        ext = int(rng.integers(0, 3))                  # 클라우드 없이 집 안 허브하고만 말하는 기기도 있다
        inside_conns += 1 if ext == 0 else int(rng.integers(0, 2))
        rx = max(rng.normal(1_500, 500), 100)
    if outside is True:
        ext = max(ext, 1 + inside_conns)               # 절반 이상이 밖을 향하게
    elif outside is False:
        ext, inside_conns = 0, max(inside_conns, 1)
    ext += new_dest
    if new_conns is None:
        new_conns = new_dest + int(rng.integers(0, 2))
    return DeviceWindow(
        tx_bytes=float(max(tx, 0.0)), rx_bytes=float(rx * rx_times),
        conn_count=float(ext + inside_conns), new_dest_count=float(new_dest),
        external_dest_count=float(ext), new_conn_count=float(new_conns),
        tx_baseline=float(base), hour_of_day=hour, kind=kind, user_approved=approved,
    )


def sample(kind: DeviceKind, scenario: str, rng: np.random.Generator,
           hour: Optional[float] = None) -> DeviceWindow:
    """한 기기의 1분 통계를 지어냅니다.

    scenario
      normal   평소
      raised   평소의 1.5~4.5배 (카메라가 움직임 감지 클립을 평소 클라우드에 올릴 때 등)
      newplace 양은 평소와 비슷한데(0.7~1.9배) 처음 보는 목적지가 생김 (제조사가 서버 주소를 늘렸을 때 등)
      stream   사람이 승인한 카메라 원격 보기 (아주 많이 보내지만 정상). 카메라가 아니면 normal 과 같음
      beacon   조금 늘면서 처음 보는 목적지가 생김 (검토 감)
      chatty   양은 평소 같은데 새 연결이 갑자기 많아짐 (검토 감)
      exfil    평소의 5.5~100배를 승인 없이 밖으로 (위험). burst 는 같은 뜻의 다른 이름
      any      위의 것들과 그 사이를 고르게 섞어 뽑음 (학습 데이터가 빈 구간 없이 덮이도록)
    """
    if scenario not in SCENARIOS:
        raise ValueError(f"unknown scenario: {kind} / {scenario}")
    if hour is None:
        hour = float(rng.uniform(0, 24))
    base = _usual(kind, rng)
    quiet = kind in QUIET_KINDS
    wobble = float(np.clip(rng.lognormal(0.0, 0.18), 0.5, 1.8))
    if scenario == "stream" and kind != DeviceKind.CAMERA:
        scenario = "normal"
    if scenario == "burst":
        scenario = "exfil"

    if scenario == "normal":
        return _window(kind, rng, hour, tx=base * wobble, base=base)
    if scenario == "raised":
        tx = base * _log_uniform(rng, 1.5, 4.5)
        return _window(kind, rng, hour, tx=tx, base=base)
    if scenario == "newplace":
        tx = base * _log_uniform(rng, 0.7, 1.9)
        return _window(kind, rng, hour, tx=tx, base=base, new_dest=int(rng.integers(1, 3)))
    if scenario == "stream":
        tx = base * _log_uniform(rng, 12, 70)
        return _window(kind, rng, hour, tx=tx, base=base, inside_conns=1, approved=True, new_conns=1)
    if scenario == "beacon":
        tx = max(base * _log_uniform(rng, 2.2, 4.5), NOTABLE_BYTES_PER_MIN * 1.15)
        if quiet:                                      # 조용한 기기는 "많다"의 바닥값 아래에 머문다
            tx = _log_uniform(rng, NOTABLE_BYTES_PER_MIN * 1.15, BULK_BYTES_PER_MIN * 0.85)
        return _window(kind, rng, hour, tx=tx, base=base, new_dest=1, new_conns=int(rng.integers(1, 4)))
    if scenario == "chatty":
        return _window(kind, rng, hour, tx=base * wobble, base=base, new_conns=int(rng.integers(5, 13)))
    if scenario == "exfil":
        tx = max(base * _log_uniform(rng, 5.5, 100), BULK_BYTES_PER_MIN * 1.15)
        return _window(kind, rng, hour, tx=tx, base=base, new_dest=int(rng.integers(0, 3)), outside=True,
                       new_conns=int(rng.integers(0, 4)))

    # any: 송신량, 목적지, 승인 여부를 서로 독립으로 넓게 뽑는다
    times = _log_uniform(rng, 0.5, 150)
    tx = base * times if rng.random() < 0.7 else _log_uniform(rng, 2_000, 20_000_000)
    roll = rng.random()
    new_dest = 0 if roll < 0.6 else (1 if roll < 0.9 else 2)
    outside = None if rng.random() < 0.5 else bool(rng.random() < 0.6)
    new_conns = int(rng.integers(4, 13)) if rng.random() < 0.1 else None
    approved = kind == DeviceKind.CAMERA and rng.random() < 0.2
    rx_times = _log_uniform(rng, 20, 300) if rng.random() < 0.1 else 1.0     # 펌웨어를 내려받는 중
    return _window(kind, rng, hour, tx=tx, base=base, new_dest=new_dest, outside=outside,
                   inside_conns=int(rng.integers(0, 2)), new_conns=new_conns, approved=approved,
                   rx_times=rx_times)


def label_of(vector) -> int:
    """숫자 12개의 정답을 rule.py 의 기준으로 매깁니다 (0 정상, 1 검토, 2 위험)."""
    return rule_verdict(vector).rank


_KINDS = (DeviceKind.CAMERA, DeviceKind.CAMERA, DeviceKind.CAMERA, DeviceKind.PLUG, DeviceKind.LIGHT,
          DeviceKind.SENSOR, DeviceKind.FAKE_PLUG)


def make_dataset(n_per_class: int = 400, seed: int = 0):
    """MLP 학습용 데이터셋 (x, y) 를 만듭니다. 대략 3 × n_per_class 줄입니다.

    반환: x (N,12) 원시 특징, y (N,) 라벨. 라벨은 rule.py 의 기준으로 매긴 것이라, 세 종류의 수가
    정확히 같지는 않습니다 (정상이 조금 더 많습니다).
    """
    rng = np.random.default_rng(seed)
    n = int(n_per_class)
    plan = (("normal", n * 3 // 10), ("raised", n // 5), ("newplace", n // 5), ("stream", n // 5),
            ("beacon", n * 2 // 5), ("chatty", n // 5), ("exfil", n * 3 // 5), ("any", n * 9 // 10))
    rows: list[list[float]] = []
    for scenario, count in plan:
        for _ in range(count):
            kind = _KINDS[int(rng.integers(0, len(_KINDS)))]
            rows.append(sample(kind, scenario, rng).to_vector())
    x = np.array(rows, dtype=np.float64)
    y = np.array([label_of(v) for v in rows], dtype=np.int64)
    return x, y


def make_normal_dataset(n: int = 1200, seed: int = 1) -> np.ndarray:
    """오토인코더 학습용. 정상 통신만 (평소, 평소 클라우드로 올리는 클립, 승인된 원격 보기)."""
    rng = np.random.default_rng(seed)
    rows = []
    while len(rows) < n:
        r = rng.random()
        if r < 0.45:
            w = sample(DeviceKind.CAMERA, "normal", rng)
        elif r < 0.55:
            w = sample(DeviceKind.CAMERA, "raised", rng)
        elif r < 0.7:
            w = sample(DeviceKind.CAMERA, "stream", rng)
        else:
            w = sample(_KINDS[int(rng.integers(3, len(_KINDS)))], "normal", rng)
        v = w.to_vector()
        if label_of(v) == LABEL_NORMAL:
            rows.append(v)
    return np.array(rows, dtype=np.float64)
