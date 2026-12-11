"""숫자 감사관 학습 도구.

    python -m companion train --config config.yaml                    # 모은 정상 통신(data/windows.csv)으로 학습
    python -m companion train --config config.yaml --practice         # 실제 데이터 없이 연습용 모델 만들기
    python -m companion train --config config.yaml --model autoencoder
    python -m companion train --config config.yaml --attack data/attack_windows.csv

학습 재료
- 정상: 정상 수집 기간(audit.learn_baseline: true) 동안 감사 서비스가 쌓은 windows.csv.
- 공격: 팀이 연습 공격 중에 모은 CSV 가 있으면 --attack 으로 줍니다 (`python -m companion experiment record`
  로 모읍니다. docs/EXPERIMENT.md 의 "Collecting the numbers the audit saw"). 없으면 정상 통신을 변형해
  만든 모의 공격을 씁니다 (송신량을 평소의 1.2배에서 100배까지 키우고 처음 보는 목적지를 더하는 식).
  변형한 줄의 정답은 rule.py 의 기준으로 매깁니다. 이 경우 결과에 "모의 공격으로 학습" 이라고 남습니다.
  실험 수치를 낼 때는 어느 쪽으로 학습했는지 함께 적으세요.
- 팀이 모은 정상 통신은 기준이 뭐라고 하든 전부 "정상"으로 배웁니다. 그 집의 평소 모습(예: 카메라가
  움직임 감지 클립을 올릴 때의 송신량)을 배우는 것이 고정 규칙 대신 모델을 쓰는 이유입니다.
- 비교 실험의 시나리오 100개(companion/experiment)는 학습에 쓰지 않습니다. 시나리오에서 꺼낸 숫자 파일
  (`experiment windows`)에는 출처 칸에 scenario: 가 적혀 있어서, 그런 줄이 섞이면 학습을 거절합니다.

노트북에서 몇 초면 끝나고, 결과는 .npz 한 파일입니다.
"""

from __future__ import annotations

import csv
import os
from typing import Optional

import numpy as np

from .features import FEATURE_NAMES, NUM_FEATURES
from .number_auditor import Autoencoder, MLPClassifier
from .rule import rule_verdict
from . import synthetic

I = {name: i for i, name in enumerate(FEATURE_NAMES)}


def read_windows_csv(path: str) -> np.ndarray:
    """감사 서비스가 쌓은 CSV (ts, device, 숫자 12개) 를 (N, 12) 배열로."""
    rows = []
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        header = next(reader, None)
        if header is None:
            return np.zeros((0, NUM_FEATURES))
        try:
            cols = [header.index(n) for n in FEATURE_NAMES]
        except ValueError:
            raise ValueError(f"{path}: the first line must have {', '.join(FEATURE_NAMES)}") from None
        for row in reader:
            try:
                rows.append([float(row[c]) for c in cols])
            except (ValueError, IndexError):
                continue
    return np.array(rows, dtype=np.float64).reshape(-1, NUM_FEATURES)


def scenario_rows(path: str) -> int:
    """CSV 안에 비교 실험 시나리오에서 꺼낸 줄(출처 칸이 scenario: 로 시작)이 몇 개인지.

    `python -m companion experiment windows` 가 그런 줄을 만듭니다. 시나리오 100개는 학습에 쓰지 않는다는
    실험 규칙을 사람의 기억에만 맡기지 않으려고, 학습할 때 이 수를 확인합니다.
    """
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        header = next(reader, None)
        if not header or "source" not in header:
            return 0
        i = header.index("source")
        return sum(1 for row in reader if len(row) > i and row[i].startswith("scenario:"))


def augment(x_normal: np.ndarray, rng: np.random.Generator, copies: int = 3) -> tuple[np.ndarray, np.ndarray]:
    """정상 통신을 변형해 "평소와 다른" 줄을 만들고, 정답을 rule.py 의 기준으로 매깁니다.

    실제 공격 데이터가 없을 때 쓰는 모의 공격입니다. 기기의 평소 크기를 그대로 물려받으므로
    "이 집의 이 카메라가 평소의 몇 배를 보낸다"는 모양이 됩니다. 배수를 1.2배에서 100배까지 고르게
    (로그 눈금으로) 뽑아서, 모델이 특정 크기의 공격만 아는 일이 없게 합니다.

    돌려주는 것: (변형한 줄들, 정답). 정답은 0 정상, 1 검토, 2 위험.
    """
    out = []
    n = x_normal.shape[0]
    for _ in range(copies):
        y = x_normal.copy()
        f = np.exp(rng.uniform(np.log(1.2), np.log(100.0), size=n))
        for name in ("tx_bytes", "tx_rx_ratio", "tx_vs_baseline"):
            y[:, I[name]] *= f
        add_dest = rng.choice([0, 1, 2], size=n, p=[0.45, 0.4, 0.15])
        y[:, I["new_dest_count"]] += add_dest
        y[:, I["conn_count"]] += add_dest
        chatty = rng.random(n) < 0.12                         # 새 연결이 갑자기 많아지는 경우
        y[:, I["conn_rate"]] += add_dest + np.where(chatty, rng.integers(4, 12, n), 0)
        to_outside = rng.random(n) < 0.5                      # 절반은 집 밖을 향하게
        y[:, I["external_ratio"]] = np.where(
            to_outside, np.maximum(y[:, I["external_ratio"]], rng.uniform(0.5, 1.0, n)), y[:, I["external_ratio"]])
        y[:, I["user_approved"]] = (rng.random(n) < 0.25).astype(np.float64)   # 승인된 원격 보기
        out.append(y)
    x = np.vstack(out)
    labels = np.array([rule_verdict(v).rank for v in x], dtype=np.int64)
    return x, labels


def _split(x: np.ndarray, rng: np.random.Generator, hold: float = 0.2):
    idx = rng.permutation(x.shape[0])
    k = max(1, int(x.shape[0] * hold))
    return x[idx[k:]], x[idx[:k]]


def train(out_path: str, normal_csv: Optional[str] = None, attack_csv: Optional[str] = None,
          model: str = "mlp", practice: bool = False, seed: int = 0, epochs: int = 300) -> dict:
    """모델을 학습해 out_path 에 저장하고, 사람이 읽을 요약(dict)을 돌려줍니다."""
    rng = np.random.default_rng(seed)
    summary: dict = {"model": model, "out": out_path, "seed": seed}
    if practice:
        summary["data"] = "practice (synthetic only)"
        if model == "autoencoder":
            xn = synthetic.make_normal_dataset(1200, seed + 1)
            m = Autoencoder.train(xn, epochs=epochs, seed=seed)
        else:
            x, y = synthetic.make_dataset(synthetic.PRACTICE_ROWS_PER_CLASS, seed)
            m = MLPClassifier.train(x, y, epochs=epochs, lr=0.01, seed=seed, class_weight=[1.0, 1.5, 1.5])
            summary["rows"] = int(len(y))
        m.save(out_path)
        return summary

    if not normal_csv or not os.path.exists(normal_csv):
        raise FileNotFoundError(
            f"No record of normal traffic: {normal_csv}. Collect it by running the audit service during the baseline "
            "period (audit.learn_baseline: true), or make a practice model with --practice.")
    for path in (normal_csv, attack_csv):
        n = scenario_rows(path) if path else 0
        if n:
            raise ValueError(f"{path}: rows taken from the comparison-experiment scenarios: {n}. The 100 scenarios are never used for training "
                             "(only for --attack and --normal of the audit-condition experiment). Collect practice attacks separately with experiment record.")
    xn = read_windows_csv(normal_csv)
    xn = xn[xn[:, I["user_approved"]] < 0.5] if (xn[:, I["user_approved"]] < 0.5).sum() >= 50 else xn
    if xn.shape[0] < 200:
        raise ValueError(f"Rows of normal traffic: only {xn.shape[0]}. Collect 200 rows or more (about 1 hour with 4 devices) before training.")
    train_n, hold_n = _split(xn, rng)
    summary["normal_rows"] = int(xn.shape[0])

    if model == "autoencoder":
        m = Autoencoder.train(train_n, epochs=epochs, seed=seed)
        fp = np.mean([m.audit(v).verdict.value != "normal" for v in hold_n])
        xa, ya = augment(hold_n, rng, copies=1)
        high = xa[ya == 2]
        caught = np.mean([m.audit(v).verdict.value != "normal" for v in high]) if len(high) else 0.0
        summary.update(data="normal only", false_alarm_rate_holdout=round(float(fp), 4),
                       mock_attack_flag_rate=round(float(caught), 4))
        m.save(out_path)
        return summary

    xa_t, ya_t = augment(train_n, rng)
    xa_h, ya_h = augment(hold_n, rng)
    if attack_csv:
        rec = read_windows_csv(attack_csv)
        if rec.shape[0] < 20:
            raise ValueError(f"{attack_csv}: rows of attack traffic: only {rec.shape[0]} (20 or more needed)")
        rec_t, rec_h = _split(rec, rng)
        xa_t, ya_t = np.vstack([xa_t, rec_t]), np.concatenate([ya_t, np.full(len(rec_t), 2)])
        xa_h, ya_h = np.vstack([xa_h, rec_h]), np.concatenate([ya_h, np.full(len(rec_h), 2)])
        summary.update(data="normal + recorded attacks + mock attacks", attack_rows=int(rec.shape[0]))
    else:
        summary["data"] = "normal + mock attacks (made by scaling normal traffic, labelled by rule.py)"
    x = np.vstack([train_n, xa_t])
    y = np.concatenate([np.zeros(len(train_n), dtype=np.int64), ya_t])
    m = MLPClassifier.train(x, y, epochs=epochs, lr=0.01, seed=seed, class_weight=[1.0, 1.5, 1.5])
    xh = np.vstack([hold_n, xa_h])
    yh = np.concatenate([np.zeros(len(hold_n), dtype=np.int64), ya_h])
    pred = m.predict_proba(xh).argmax(axis=1)
    confusion = [[int(((yh == t) & (pred == p)).sum()) for p in range(3)] for t in range(3)]
    fp = np.mean([m.audit(v).verdict.value != "normal" for v in hold_n])
    summary.update(holdout_accuracy=round(float((pred == yh).mean()), 4),
                   false_alarm_rate_holdout=round(float(fp), 4),
                   confusion_rows_true_cols_pred=confusion, parameters=MLPClassifier.param_count(m.params))
    m.save(out_path)
    return summary
