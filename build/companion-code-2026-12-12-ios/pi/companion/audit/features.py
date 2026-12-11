"""숫자 감사관이 보는 입력 12개의 정의.

여기서 딱 한 번 입력 순서와 정규화 방법을 정합니다. 수집(collect.py), 학습(train.py),
실행(number_auditor.py)이 모두 이 파일을 공유하므로, 입력을 바꾸려면 여기만 고칩니다.

원칙: 감사관은 글자를 보지 못합니다. 도메인 이름 같은 자유 글자는 넣지 않고,
"처음 보는 목적지 수"처럼 숫자로 바꾼 값만 넣습니다.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Sequence

from ..model import DeviceKind

# 입력 순서 (기술 기준 문서의 "입력 12개" 목록과 같음). 바꾸면 모델을 다시 학습해야 함.
FEATURE_NAMES: tuple[str, ...] = (
    "tx_bytes",            # 1분 동안 이 기기가 보낸 바이트
    "rx_bytes",            # 1분 동안 받은 바이트
    "tx_rx_ratio",         # 송신/수신 비율 (수신 0이면 큰 값)
    "conn_count",          # 지금 열려 있는 연결 수
    "new_dest_count",      # 1분 동안 처음 본 목적지 수
    "external_ratio",      # 외부(집 밖) 목적지로 간 연결 비율 0~1
    "tx_vs_baseline",      # 평소 이 시간대 송신 대비 비율 (1.0이면 평소와 같음)
    "conn_rate",           # 1분당 새로 생긴 연결 수
    "hour_sin",            # 하루 중 시각 sin (주기성)
    "hour_cos",            # 하루 중 시각 cos
    "kind_code",           # 기기 종류 코드 (DeviceKind.code 를 정규화)
    "user_approved",       # 지금 사용자 승인 상태인가 (0 또는 1)
)
NUM_FEATURES = len(FEATURE_NAMES)
assert NUM_FEATURES == 12

# 종류 코드를 0~1로 정규화할 때 나눌 값 (코드 최대치). DeviceKind 가 늘면 같이 늘림.
KIND_CODE_MAX = 6.0


@dataclass
class DeviceWindow:
    """한 기기의 1분짜리 통신 통계. conntrack/nftables 카운터에서 읽어 채웁니다.

    여기 들어오는 값은 전부 숫자입니다. 목적지 IP나 도메인 자체는 저장하지 않고,
    "처음 보는 목적지 수"나 "외부 비율"처럼 숫자로 줄여서만 담습니다.
    """

    tx_bytes: float
    rx_bytes: float
    conn_count: float
    new_dest_count: float
    external_dest_count: float   # 외부 목적지로 간 연결 수 (external_ratio 계산에 씀)
    new_conn_count: float        # 이 1분에 새로 생긴 연결 수
    tx_baseline: float           # 평소 이 시간대 송신 바이트(없으면 tx_bytes 자신)
    hour_of_day: float           # 0.0~23.99
    kind: DeviceKind
    user_approved: bool

    def to_vector(self) -> list[float]:
        """FEATURE_NAMES 순서의 길이-12 벡터로 바꿉니다 (정규화 전 원시 특징)."""
        tx = max(self.tx_bytes, 0.0)
        rx = max(self.rx_bytes, 0.0)
        tx_rx_ratio = tx / (rx + 1.0)
        external_ratio = (
            self.external_dest_count / self.conn_count if self.conn_count > 0 else 0.0
        )
        tx_vs_baseline = tx / (self.tx_baseline + 1.0) if self.tx_baseline >= 0 else 1.0
        angle = 2.0 * math.pi * (self.hour_of_day % 24.0) / 24.0
        return [
            float(tx),
            float(rx),
            float(tx_rx_ratio),
            float(max(self.conn_count, 0.0)),
            float(max(self.new_dest_count, 0.0)),
            float(min(max(external_ratio, 0.0), 1.0)),
            float(tx_vs_baseline),
            float(max(self.new_conn_count, 0.0)),
            float(math.sin(angle)),
            float(math.cos(angle)),
            float(self.kind.code / KIND_CODE_MAX),
            1.0 if self.user_approved else 0.0,
        ]


def to_matrix(windows: Sequence[DeviceWindow]) -> list[list[float]]:
    """DeviceWindow 들을 2차원 리스트(샘플 × 12)로."""
    return [w.to_vector() for w in windows]
