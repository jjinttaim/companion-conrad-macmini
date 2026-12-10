"""숫자 감사관: 글자를 못 읽는 작은 신경망.

두 모델을 같은 파일에 둡니다. 실험에서 어느 쪽이 나은지 비교하기 위해서입니다.

1) MLPClassifier  — 입력 12, 은닉 32·16, 출력 3(정상/검토/위험)인 다층 퍼셉트론.
   파라미터 995개(FP32로 약 4KB). 정상과 모의 공격을 라벨로 학습합니다.
2) Autoencoder    — 정상 통신만 학습해 "평소와 얼마나 다른가"를 복원 오차로 냅니다.
   공격 데이터가 적을 때 더 안전할 수 있습니다.

둘 다 순수 numpy로 짰습니다. 라즈베리파이에서 torch 같은 무거운 것 없이 돌고,
팀이 한 줄씩 읽고 이해할 수 있게 하기 위해서입니다. 학습은 노트북에서 몇 초면 되고,
결과는 .npz 한 파일로 저장해 Pi 가 불러옵니다.

주의: 이 모델은 글자를 입력으로 받지 않습니다. 입력은 features.py 가 정한 숫자 12개뿐
이라서, 메시지에 숨긴 명령이 이 감사자에게 닿을 길이 구조적으로 없습니다.
"""

from __future__ import annotations

import enum
import os
from dataclasses import dataclass
from typing import Optional, Sequence

import numpy as np

from ..model import Verdict
from .features import FEATURE_NAMES, NUM_FEATURES

# ---------------------------------------------------------------------------
# 공통 도구: 표준화와 Adam
# ---------------------------------------------------------------------------


# 폭이 아주 넓은 입력(바이트 수, 배수, 개수)은 로그로 눌러서 봅니다. 그대로 두면 "평소의 6배"와
# "평소의 1배"가 "평소의 40배"에 가려 거의 같은 값으로 보여, 중간 크기의 이상을 놓칩니다.
LOG_FEATURES = ("tx_bytes", "rx_bytes", "tx_rx_ratio", "conn_count", "new_dest_count",
                "tx_vs_baseline", "conn_rate")
LOG_COLS = tuple(FEATURE_NAMES.index(n) for n in LOG_FEATURES)


class Standardizer:
    """각 입력을 평균 0, 표준편차 1로 맞춥니다. 신경망 학습이 훨씬 안정됩니다.

    log_cols 에 든 입력은 먼저 log(1+x) 로 누른 뒤에 맞춥니다.

    학습할 때의 평균/표준편차를 모델과 함께 저장했다가, 실행할 때 같은 값으로 변환해야
    합니다. 안 그러면 학습과 실행의 숫자 스케일이 달라져 판정이 엉망이 됩니다.
    """

    def __init__(self, mean: np.ndarray, std: np.ndarray, log_cols: Sequence[int] = ()):
        self.mean = np.asarray(mean, dtype=np.float64)
        self.std = np.asarray(std, dtype=np.float64)
        self.log_cols = [int(c) for c in log_cols]

    @staticmethod
    def _squash(x: np.ndarray, log_cols: Sequence[int]) -> np.ndarray:
        z = np.array(x, dtype=np.float64, copy=True)
        if len(log_cols):
            z[..., list(log_cols)] = np.log1p(np.maximum(z[..., list(log_cols)], 0.0))
        return z

    @classmethod
    def fit(cls, x: np.ndarray, log_cols: Sequence[int] = LOG_COLS) -> "Standardizer":
        z = cls._squash(x, log_cols)
        mean = z.mean(axis=0)
        std = z.std(axis=0)
        std[std < 1e-8] = 1.0  # 항상 같은 값인 입력은 나누기 폭주를 막음
        return cls(mean, std, log_cols)

    def transform(self, x: np.ndarray) -> np.ndarray:
        return (self._squash(x, self.log_cols) - self.mean) / self.std


class _Adam:
    """작은 Adam 옵티마이저. 파라미터 하나하나에 대해 이동평균을 들고 갱신합니다."""

    def __init__(self, params: dict[str, np.ndarray], lr: float = 0.01,
                 b1: float = 0.9, b2: float = 0.999, eps: float = 1e-8):
        self.lr, self.b1, self.b2, self.eps = lr, b1, b2, eps
        self.m = {k: np.zeros_like(v) for k, v in params.items()}
        self.v = {k: np.zeros_like(v) for k, v in params.items()}
        self.t = 0

    def step(self, params: dict[str, np.ndarray], grads: dict[str, np.ndarray]) -> None:
        self.t += 1
        for k in params:
            g = grads[k]
            self.m[k] = self.b1 * self.m[k] + (1 - self.b1) * g
            self.v[k] = self.b2 * self.v[k] + (1 - self.b2) * (g * g)
            mhat = self.m[k] / (1 - self.b1 ** self.t)
            vhat = self.v[k] / (1 - self.b2 ** self.t)
            params[k] -= self.lr * mhat / (np.sqrt(vhat) + self.eps)


def _relu(x: np.ndarray) -> np.ndarray:
    return np.maximum(x, 0.0)


def _softmax(x: np.ndarray) -> np.ndarray:
    x = x - x.max(axis=1, keepdims=True)
    e = np.exp(x)
    return e / e.sum(axis=1, keepdims=True)


@dataclass
class AuditResult:
    """숫자 감사관 한 번의 판정 결과."""

    verdict: Verdict
    score: float            # 0~1. 위험할수록 1에 가까움
    threshold: float        # 이 값을 넘으면 위험으로 봄 (모델에 따라 의미가 다름)
    model_name: str         # "mlp" 또는 "autoencoder"
    probs: Optional[list[float]] = None  # MLP만: [정상, 검토, 위험] 확률


# ---------------------------------------------------------------------------
# 1) MLP 분류기 (12-32-16-3, 995 파라미터)
# ---------------------------------------------------------------------------


class MLPClassifier:
    """정상/검토/위험 3분류 다층 퍼셉트론."""

    HIDDEN = (32, 16)
    N_CLASSES = 3
    MODEL_NAME = "mlp"

    def __init__(self, params: dict[str, np.ndarray], scaler: Standardizer,
                 review_min_prob: float = 0.5):
        self.params = params
        self.scaler = scaler
        # 위험 확률이 review_min_prob 이상이면 위험, 아니면 검토 확률을 봄
        self.review_min_prob = review_min_prob

    # ---- 구조 ----
    @classmethod
    def _init_params(cls, seed: int = 0) -> dict[str, np.ndarray]:
        rng = np.random.default_rng(seed)
        h1, h2 = cls.HIDDEN
        sizes = [NUM_FEATURES, h1, h2, cls.N_CLASSES]
        p: dict[str, np.ndarray] = {}
        for i, (a, b) in enumerate(zip(sizes[:-1], sizes[1:]), start=1):
            # He 초기화: ReLU 에 맞는 분산
            p[f"W{i}"] = rng.standard_normal((a, b)) * np.sqrt(2.0 / a)
            p[f"b{i}"] = np.zeros(b)
        return p

    @staticmethod
    def param_count(params: dict[str, np.ndarray]) -> int:
        return int(sum(v.size for v in params.values()))

    # ---- 순전파 (중간값도 돌려줘서 역전파에 씀) ----
    def _forward(self, x: np.ndarray):
        p = self.params
        z1 = x @ p["W1"] + p["b1"]; a1 = _relu(z1)
        z2 = a1 @ p["W2"] + p["b2"]; a2 = _relu(z2)
        z3 = a2 @ p["W3"] + p["b3"]
        probs = _softmax(z3)
        cache = (x, z1, a1, z2, a2, probs)
        return probs, cache

    # ---- 학습 ----
    @classmethod
    def train(cls, x: np.ndarray, y: np.ndarray, *, epochs: int = 300,
              batch_size: int = 64, lr: float = 0.01, seed: int = 0,
              class_weight: Optional[Sequence[float]] = None,
              verbose: bool = False) -> "MLPClassifier":
        """x: (N,12) 원시 특징, y: (N,) 라벨 0/1/2.

        class_weight 로 드문 클래스(위험)에 가중치를 더 줄 수 있습니다.
        """
        x = np.asarray(x, dtype=np.float64)
        y = np.asarray(y, dtype=np.int64)
        scaler = Standardizer.fit(x)
        xs = scaler.transform(x)
        params = cls._init_params(seed)
        model = cls(params, scaler)
        opt = _Adam(params, lr=lr)
        rng = np.random.default_rng(seed)
        n = xs.shape[0]
        if class_weight is None:
            cw = np.ones(cls.N_CLASSES)
        else:
            cw = np.asarray(class_weight, dtype=np.float64)

        for epoch in range(epochs):
            idx = rng.permutation(n)
            for start in range(0, n, batch_size):
                bi = idx[start:start + batch_size]
                xb, yb = xs[bi], y[bi]
                probs, cache = model._forward(xb)
                grads = model._backward(cache, yb, cw)
                opt.step(params, grads)
            if verbose and (epoch % 50 == 0 or epoch == epochs - 1):
                probs, _ = model._forward(xs)
                loss = _cross_entropy(probs, y, cw)
                acc = (probs.argmax(axis=1) == y).mean()
                print(f"epoch {epoch:4d}  loss {loss:.4f}  acc {acc:.3f}")
        return model

    def _backward(self, cache, y: np.ndarray, cw: np.ndarray) -> dict[str, np.ndarray]:
        x, z1, a1, z2, a2, probs = cache
        n = x.shape[0]
        p = self.params
        # 클래스 가중치를 샘플별로
        w = cw[y]
        # softmax + cross-entropy 의 기울기 (가중치 포함)
        dz3 = probs.copy()
        dz3[np.arange(n), y] -= 1.0
        dz3 *= w[:, None]
        dz3 /= n
        gW3 = a2.T @ dz3
        gb3 = dz3.sum(axis=0)
        da2 = dz3 @ p["W3"].T
        dz2 = da2 * (z2 > 0)
        gW2 = a1.T @ dz2
        gb2 = dz2.sum(axis=0)
        da1 = dz2 @ p["W2"].T
        dz1 = da1 * (z1 > 0)
        gW1 = x.T @ dz1
        gb1 = dz1.sum(axis=0)
        return {"W1": gW1, "b1": gb1, "W2": gW2, "b2": gb2, "W3": gW3, "b3": gb3}

    # ---- 예측 ----
    def predict_proba(self, x: np.ndarray) -> np.ndarray:
        xs = self.scaler.transform(np.asarray(x, dtype=np.float64))
        probs, _ = self._forward(xs)
        return probs

    def audit(self, vector: Sequence[float]) -> AuditResult:
        probs = self.predict_proba(np.asarray(vector, dtype=np.float64)[None, :])[0]
        p_normal, p_review, p_high = float(probs[0]), float(probs[1]), float(probs[2])
        if p_high >= self.review_min_prob:
            verdict = Verdict.HIGH_RISK
        elif (p_review + p_high) >= self.review_min_prob:
            verdict = Verdict.REVIEW
        else:
            verdict = Verdict.NORMAL
        return AuditResult(
            verdict=verdict, score=p_high, threshold=self.review_min_prob,
            model_name=self.MODEL_NAME, probs=[p_normal, p_review, p_high],
        )

    # ---- 저장/불러오기 ----
    def save(self, path: str) -> None:
        _save_npz(
            path, model_name=self.MODEL_NAME,
            mean=self.scaler.mean, std=self.scaler.std,
            log_cols=np.array(self.scaler.log_cols, dtype=np.int64),
            review_min_prob=self.review_min_prob,
            feature_names=np.array(FEATURE_NAMES),
            **self.params,
        )

    @classmethod
    def load(cls, path: str) -> "MLPClassifier":
        d = np.load(path, allow_pickle=False)
        params = {k: d[k] for k in ("W1", "b1", "W2", "b2", "W3", "b3")}
        return cls(params, _load_scaler(d), review_min_prob=float(d["review_min_prob"]))


def _cross_entropy(probs: np.ndarray, y: np.ndarray, cw: np.ndarray) -> float:
    n = probs.shape[0]
    w = cw[y]
    ll = -np.log(probs[np.arange(n), y] + 1e-12)
    return float((ll * w).sum() / n)


# ---------------------------------------------------------------------------
# 2) 오토인코더 (정상만 학습, 복원 오차 = 이상 점수)
# ---------------------------------------------------------------------------


class Autoencoder:
    """12 → 8 → 4 → 8 → 12. 정상 통신만 학습합니다.

    공격은 학습에 쓰지 않습니다. 평소와 다른 입력일수록 복원이 잘 안 돼 오차가 커지고,
    그 오차를 이상 점수로 씁니다. 공격 데이터가 적을 때 라벨 없이도 쓸 수 있습니다.
    """

    LAYERS = (NUM_FEATURES, 8, 4, 8, NUM_FEATURES)
    MODEL_NAME = "autoencoder"

    def __init__(self, params: dict[str, np.ndarray], scaler: Standardizer,
                 threshold: float, score_scale: float):
        self.params = params
        self.scaler = scaler
        self.threshold = threshold      # 표준화 공간의 복원 오차 임계값
        self.score_scale = score_scale  # 0~1 점수로 바꿀 때 나눌 값

    @classmethod
    def _init_params(cls, seed: int = 0) -> dict[str, np.ndarray]:
        rng = np.random.default_rng(seed)
        p: dict[str, np.ndarray] = {}
        for i, (a, b) in enumerate(zip(cls.LAYERS[:-1], cls.LAYERS[1:]), start=1):
            p[f"W{i}"] = rng.standard_normal((a, b)) * np.sqrt(2.0 / a)
            p[f"b{i}"] = np.zeros(b)
        return p

    def _forward(self, x: np.ndarray):
        p = self.params
        z1 = x @ p["W1"] + p["b1"]; a1 = _relu(z1)
        z2 = a1 @ p["W2"] + p["b2"]; a2 = _relu(z2)   # 병목(4차원)
        z3 = a2 @ p["W3"] + p["b3"]; a3 = _relu(z3)
        z4 = a3 @ p["W4"] + p["b4"]                    # 출력(복원), 활성화 없음
        cache = (x, z1, a1, z2, a2, z3, a3, z4)
        return z4, cache

    @classmethod
    def train(cls, x_normal: np.ndarray, *, epochs: int = 400, batch_size: int = 64,
              lr: float = 0.01, seed: int = 0, threshold_percentile: float = 99.0,
              verbose: bool = False) -> "Autoencoder":
        x = np.asarray(x_normal, dtype=np.float64)
        scaler = Standardizer.fit(x)
        xs = scaler.transform(x)
        params = cls._init_params(seed)
        model = cls(params, scaler, threshold=0.0, score_scale=1.0)
        opt = _Adam(params, lr=lr)
        rng = np.random.default_rng(seed)
        n = xs.shape[0]
        for epoch in range(epochs):
            idx = rng.permutation(n)
            for start in range(0, n, batch_size):
                bi = idx[start:start + batch_size]
                xb = xs[bi]
                recon, cache = model._forward(xb)
                grads = model._backward(cache)
                opt.step(params, grads)
            if verbose and (epoch % 50 == 0 or epoch == epochs - 1):
                recon, _ = model._forward(xs)
                mse = ((recon - xs) ** 2).mean()
                print(f"epoch {epoch:4d}  mse {mse:.4f}")
        # 임계값: 정상 데이터 복원 오차의 상위 백분위수
        errs = model._recon_error(xs)
        model.threshold = float(np.percentile(errs, threshold_percentile))
        model.score_scale = float(max(model.threshold * 2.0, np.percentile(errs, 100)))
        return model

    def _backward(self, cache) -> dict[str, np.ndarray]:
        x, z1, a1, z2, a2, z3, a3, z4 = cache
        n = x.shape[0]
        p = self.params
        d = (2.0 / n) * (z4 - x)  # MSE 기울기
        gW4 = a3.T @ d; gb4 = d.sum(axis=0)
        da3 = d @ p["W4"].T; dz3 = da3 * (z3 > 0)
        gW3 = a2.T @ dz3; gb3 = dz3.sum(axis=0)
        da2 = dz3 @ p["W3"].T; dz2 = da2 * (z2 > 0)
        gW2 = a1.T @ dz2; gb2 = dz2.sum(axis=0)
        da1 = dz2 @ p["W2"].T; dz1 = da1 * (z1 > 0)
        gW1 = x.T @ dz1; gb1 = dz1.sum(axis=0)
        return {"W1": gW1, "b1": gb1, "W2": gW2, "b2": gb2,
                "W3": gW3, "b3": gb3, "W4": gW4, "b4": gb4}

    def _recon_error(self, xs: np.ndarray) -> np.ndarray:
        recon, _ = self._forward(xs)
        return ((recon - xs) ** 2).mean(axis=1)

    def audit(self, vector: Sequence[float]) -> AuditResult:
        xs = self.scaler.transform(np.asarray(vector, dtype=np.float64)[None, :])
        err = float(self._recon_error(xs)[0])
        score = min(err / (self.score_scale + 1e-9), 1.0)
        if err >= self.threshold * 2.0:
            verdict = Verdict.HIGH_RISK
        elif err >= self.threshold:
            verdict = Verdict.REVIEW
        else:
            verdict = Verdict.NORMAL
        return AuditResult(verdict=verdict, score=score, threshold=self.threshold,
                           model_name=self.MODEL_NAME)

    def save(self, path: str) -> None:
        _save_npz(
            path, model_name=self.MODEL_NAME,
            mean=self.scaler.mean, std=self.scaler.std,
            log_cols=np.array(self.scaler.log_cols, dtype=np.int64),
            threshold=self.threshold, score_scale=self.score_scale,
            feature_names=np.array(FEATURE_NAMES),
            **self.params,
        )

    @classmethod
    def load(cls, path: str) -> "Autoencoder":
        d = np.load(path, allow_pickle=False)
        params = {k: d[k] for k in ("W1", "b1", "W2", "b2", "W3", "b3", "W4", "b4")}
        return cls(params, _load_scaler(d), threshold=float(d["threshold"]),
                   score_scale=float(d["score_scale"]))


def _load_scaler(d) -> Standardizer:
    """저장 파일에서 변환 값을 읽습니다. log_cols 가 없는 예전 파일은 로그 없이 읽습니다."""
    log_cols = d["log_cols"].tolist() if "log_cols" in d.files else []
    return Standardizer(d["mean"], d["std"], log_cols)


def _save_npz(path: str, **arrays) -> None:
    """적어 준 이름 그대로 저장합니다 (np.savez 에 이름만 주면 끝에 .npz 를 제멋대로 붙입니다).
    쓰다가 멈춰도 반쯤 쓰인 모델이 남지 않게, 옆에 다 쓴 뒤 이름을 바꿉니다."""
    tmp = f"{path}.tmp"
    with open(tmp, "wb") as f:
        np.savez(f, **arrays)
    os.replace(tmp, path)


def load_auditor(path: str):
    """저장 파일의 model_name 을 보고 알맞은 모델로 불러옵니다."""
    d = np.load(path, allow_pickle=False)
    name = str(d["model_name"])
    if name == MLPClassifier.MODEL_NAME:
        return MLPClassifier.load(path)
    if name == Autoencoder.MODEL_NAME:
        return Autoencoder.load(path)
    raise ValueError(f"unknown model: {name}")
