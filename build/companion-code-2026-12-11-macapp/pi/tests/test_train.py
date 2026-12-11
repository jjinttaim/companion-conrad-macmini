"""숫자 감사관 학습 도구."""

from __future__ import annotations

import csv

import numpy as np
import pytest

from companion.audit import synthetic
from companion.audit.features import FEATURE_NAMES
from companion.audit.number_auditor import Autoencoder, MLPClassifier, load_auditor
from companion.audit.rule import rule_verdict
from companion.audit.train import augment, read_windows_csv, train
from companion.model import DeviceKind, Verdict


def write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["ts", "device", *FEATURE_NAMES])
        for i, r in enumerate(rows):
            w.writerow([1_765_000_000 + 60 * i, "living", *[f"{x:.6g}" for x in r]])


@pytest.fixture
def normal_csv(tmp_path):
    """집에서 1주일 모았다고 치는 정상 통신 (실제로는 모의 생성기에서 나온 것)."""
    rng = np.random.default_rng(5)
    rows = [synthetic.sample(DeviceKind.CAMERA, "normal", rng).to_vector() for _ in range(500)]
    rows += [synthetic.sample(DeviceKind.FAKE_PLUG, "normal", rng).to_vector() for _ in range(300)]
    p = tmp_path / "windows.csv"
    write_csv(p, rows)
    return str(p)


def test_read_windows_csv_skips_bad_rows(tmp_path, normal_csv):
    x = read_windows_csv(normal_csv)
    assert x.shape == (800, 12)
    with open(normal_csv, "a", encoding="utf-8") as f:
        f.write("oops,living,not,numbers\n")
    assert read_windows_csv(normal_csv).shape == (800, 12)
    bad = tmp_path / "bad.csv"
    bad.write_text("a,b,c\n1,2,3\n")
    with pytest.raises(ValueError):
        read_windows_csv(str(bad))


def test_augment_keeps_the_devices_own_scale_and_labels_by_the_rule():
    rng = np.random.default_rng(0)
    xn = np.array([synthetic.sample(DeviceKind.FAKE_PLUG, "normal", rng).to_vector() for _ in range(200)])
    x, y = augment(xn, rng)
    i = {n: k for k, n in enumerate(FEATURE_NAMES)}
    assert x.shape == (600, 12) and set(np.unique(y)) == {0, 1, 2}
    assert all(label == rule_verdict(v).rank for v, label in zip(x, y))
    high = x[y == 2]
    assert (high[:, i["tx_vs_baseline"]] >= 5).all() and (high[:, i["tx_bytes"]] >= 120_000).all()
    assert (high[:, i["user_approved"]] == 0).all()
    assert (y == 2).mean() < 0.3           # 플러그의 "평소의 몇십 배"는 대부분 바닥값에 못 미쳐 위험이 아니다

    cams = np.array([synthetic.sample(DeviceKind.CAMERA, "normal", rng).to_vector() for _ in range(200)])
    xc, yc = augment(cams, rng)
    assert 0.3 < (yc == 2).mean() < 0.7    # 카메라는 평소의 5배만 넘어도 큰 양이라 위험이 훨씬 많다
    # 배수가 한 곳에 몰리지 않고 1.2배에서 100배까지 고르게 퍼져 있다
    ratio = xc[:, i["tx_vs_baseline"]]
    for lo, hi in ((1.2, 3), (3, 8), (8, 20), (20, 50), (50, 120)):
        assert ((ratio >= lo) & (ratio < hi)).mean() > 0.08


def test_train_mlp_from_collected_normal_data(tmp_path, normal_csv):
    out = str(tmp_path / "number_auditor.npz")
    s = train(out, normal_csv=normal_csv, model="mlp", seed=1, epochs=200)
    assert s["normal_rows"] == 800 and s["parameters"] == 995
    assert "mock attacks" in s["data"]
    assert s["holdout_accuracy"] > 0.9 and s["false_alarm_rate_holdout"] < 0.05
    m = load_auditor(out)
    assert isinstance(m, MLPClassifier)
    rng = np.random.default_rng(9)
    flagged = sum(m.audit(synthetic.sample(DeviceKind.CAMERA, "exfil", rng).to_vector()).verdict == Verdict.HIGH_RISK
                  for _ in range(30))
    assert flagged >= 27
    streaming = sum(m.audit(synthetic.sample(DeviceKind.CAMERA, "stream", rng).to_vector()).verdict == Verdict.NORMAL
                    for _ in range(30))
    assert streaming >= 27                                       # 승인된 영상 보기는 정상


def test_train_with_recorded_attacks(tmp_path, normal_csv):
    rng = np.random.default_rng(2)
    attack = tmp_path / "attack.csv"
    write_csv(attack, [synthetic.sample(DeviceKind.CAMERA, "exfil", rng).to_vector() for _ in range(60)])
    s = train(str(tmp_path / "m.npz"), normal_csv=normal_csv, attack_csv=str(attack), seed=1, epochs=150)
    assert s["attack_rows"] == 60 and "recorded attacks" in s["data"]


def test_train_autoencoder_needs_only_normal_data(tmp_path, normal_csv):
    out = str(tmp_path / "ae.npz")
    s = train(out, normal_csv=normal_csv, model="autoencoder", seed=1, epochs=200)
    assert isinstance(load_auditor(out), Autoencoder)
    assert s["false_alarm_rate_holdout"] < 0.1 and s["mock_attack_flag_rate"] > 0.9


def test_practice_model(tmp_path):
    out = str(tmp_path / "practice.npz")
    s = train(out, practice=True, epochs=120)
    assert "practice" in s["data"] and isinstance(load_auditor(out), MLPClassifier)


def test_refuses_to_train_on_too_little(tmp_path):
    with pytest.raises(FileNotFoundError):
        train(str(tmp_path / "m.npz"), normal_csv=str(tmp_path / "missing.csv"))
    small = tmp_path / "small.csv"
    rng = np.random.default_rng(0)
    write_csv(small, [synthetic.sample(DeviceKind.CAMERA, "normal", rng).to_vector() for _ in range(30)])
    with pytest.raises(ValueError):
        train(str(tmp_path / "m.npz"), normal_csv=str(small))
