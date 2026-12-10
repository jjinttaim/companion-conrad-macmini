"""숫자 감사관 테스트: 파라미터 개수, 학습, 저장/불러오기, 판정."""

import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from companion.audit import synthetic  # noqa: E402
from companion.audit.features import DeviceWindow, NUM_FEATURES  # noqa: E402
from companion.audit.number_auditor import (  # noqa: E402
    Autoencoder, MLPClassifier, load_auditor,
)
from companion.model import DeviceKind, Verdict  # noqa: E402


def test_feature_vector_length():
    w = DeviceWindow(
        tx_bytes=100, rx_bytes=50, conn_count=2, new_dest_count=1,
        external_dest_count=1, new_conn_count=1, tx_baseline=100,
        hour_of_day=12.0, kind=DeviceKind.CAMERA, user_approved=False,
    )
    v = w.to_vector()
    assert len(v) == NUM_FEATURES == 12
    assert all(isinstance(x, float) for x in v)


def test_mlp_has_995_parameters():
    params = MLPClassifier._init_params(seed=0)
    assert MLPClassifier.param_count(params) == 995


def test_mlp_learns_three_classes():
    x, y = synthetic.make_dataset(n_per_class=400, seed=0)
    model = MLPClassifier.train(x, y, epochs=250, lr=0.01, seed=0,
                                class_weight=[1.0, 1.5, 1.5])
    # 같은 분포의 새 평가셋
    xt, yt = synthetic.make_dataset(n_per_class=200, seed=99)
    pred = model.predict_proba(xt).argmax(axis=1)
    acc = (pred == yt).mean()
    assert acc > 0.9, f"accuracy is low: {acc:.3f}"


def test_mlp_audit_flags_exfiltration():
    x, y = synthetic.make_dataset(n_per_class=400, seed=0)
    model = MLPClassifier.train(x, y, epochs=250, lr=0.01, seed=0,
                                class_weight=[1.0, 1.5, 1.5])
    rng = np.random.default_rng(7)
    # 뚜렷한 유출은 위험으로
    highs = 0
    for _ in range(30):
        w = synthetic.sample(DeviceKind.CAMERA, "exfil", rng)
        if model.audit(w.to_vector()).verdict == Verdict.HIGH_RISK:
            highs += 1
    assert highs >= 27, f"exfiltration not flagged as high risk: {highs}/30"
    # 평소는 정상으로
    normals = 0
    for _ in range(30):
        w = synthetic.sample(DeviceKind.CAMERA, "normal", rng)
        if model.audit(w.to_vector()).verdict == Verdict.NORMAL:
            normals += 1
    assert normals >= 27, f"normal traffic flagged by mistake: {30 - normals}/30"


def test_autoencoder_separates_normal_from_attack():
    xn = synthetic.make_normal_dataset(n=1200, seed=1)
    model = Autoencoder.train(xn, epochs=300, seed=0)
    rng = np.random.default_rng(3)
    # 정상은 대부분 통과
    normal_ok = 0
    for _ in range(40):
        w = synthetic.sample(DeviceKind.CAMERA, "normal", rng)
        if model.audit(w.to_vector()).verdict == Verdict.NORMAL:
            normal_ok += 1
    # 유출은 대부분 경고(검토나 위험)
    attack_flag = 0
    for _ in range(40):
        w = synthetic.sample(DeviceKind.CAMERA, "exfil", rng)
        if model.audit(w.to_vector()).verdict != Verdict.NORMAL:
            attack_flag += 1
    assert normal_ok >= 34, f"too many false alarms on normal traffic: {40 - normal_ok}/40"
    assert attack_flag >= 34, f"too few exfiltrations detected: {attack_flag}/40"


def test_save_load_roundtrip(tmp_path):
    x, y = synthetic.make_dataset(n_per_class=200, seed=0)
    model = MLPClassifier.train(x, y, epochs=60, seed=0)
    p = str(tmp_path / "mlp.npz")
    model.save(p)
    loaded = load_auditor(p)
    assert isinstance(loaded, MLPClassifier)
    v = synthetic.sample(DeviceKind.CAMERA, "exfil", np.random.default_rng(0)).to_vector()
    a = model.audit(v)
    b = loaded.audit(v)
    assert a.verdict == b.verdict
    assert abs(a.score - b.score) < 1e-9
