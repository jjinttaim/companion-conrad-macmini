#!/usr/bin/env python3
"""대답 목소리 검사: 받아 둔 Supertonic 3 로 문장을 읽게 하고, 다른 음성 인식(Whisper)이 다시 받아 적게 해
원래 문장과 얼마나 같은지(글자 오류율, CER) 잽니다. 소리가 깨지거나 엉뚱한 말이 나오면 여기서 걸립니다.

    python -m companion voice-model fetch --dir /tmp/voice/supertonic-3
    pip install faster-whisper
    python tools/voice_check.py --dir /tmp/voice/supertonic-3 --out /tmp/speech

결과: --out 폴더에 WAV 파일들, report.json, report.md. 어느 문장이든 CER 이 --max-cer 를 넘으면 1 로 끝납니다.
CI(.github/workflows/ios-app.yml 의 voice 일)가 이것을 돌리고 결과를 ios-ci-output 가지의 speech/ 에 둡니다.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from companion.appgate import speech  # noqa: E402

CASES = [
    ("ko", "F1", speech.SAMPLES["ko"]),
    ("ko", "M1", "거실 불을 켰어요. 지금 집 안의 기기는 모두 정상이에요."),
    ("ko", "F2", "현관 카메라가 평소보다 데이터를 많이 보내서 감사관이 살펴보고 있어요. 판사 칩이 아직 끊지는 않았고, "
                 "계속 많으면 자동으로 끊은 뒤 알려 드릴게요. 끊긴 기기는 판사 상자의 단추로만 다시 켤 수 있어요. "
                 "오늘 밤에도 이상한 일이 생기면 바로 알려 드릴게요."),
    ("en", "F1", speech.SAMPLES["en"]),
    ("en", "M1", "The desk lamp is off. Every device in your home looks normal."),
]


def normalize(text: str) -> str:
    """띄어쓰기와 문장 부호를 빼고 소문자로 (받아 적기마다 다른 부분은 세지 않음)"""
    return re.sub(r"[^0-9a-z가-힣]", "", text.lower())


def distance(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def cer(ref: str, hyp: str) -> float:
    r, h = normalize(ref), normalize(hyp)
    return distance(r, h) / max(1, len(r))


def to_16k(samples, rate: int):
    """Whisper 가 받는 16 kHz 로 (파일을 PyAV 로 읽지 않고 바로 넘김). 낮은 통과 거르개 뒤 선형 보간"""
    import numpy as np

    x = np.asarray(samples, dtype=np.float32).reshape(-1)
    if rate == 16000:
        return x
    cut = 7600 / rate
    n = np.arange(-48, 49)
    taps = (2 * cut * np.sinc(2 * cut * n) * np.hamming(len(n))).astype(np.float32)
    x = np.convolve(x, taps / taps.sum(), mode="same")
    t = np.arange(0, len(x) / rate, 1 / 16000)
    return np.interp(t, np.arange(len(x)) / rate, x).astype(np.float32)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dir", required=True, help="the Supertonic 3 folder (python -m companion voice-model fetch --dir ...)")
    ap.add_argument("--out", required=True, help="folder for the WAV files and the report")
    ap.add_argument("--whisper", default="large-v3-turbo", help="faster-whisper model name (default large-v3-turbo)")
    ap.add_argument("--max-cer", type=float, default=0.25, help="fail when a sentence's CER is above this")
    ap.add_argument("--steps", type=int, default=8)
    ap.add_argument("--no-whisper", action="store_true", help="only read aloud and time it (no hearing back)")
    args = ap.parse_args(argv)

    bad = speech.check_model(args.dir)
    if bad:
        print("The voice model is incomplete: " + ", ".join(bad))
        return 2
    os.makedirs(args.out, exist_ok=True)

    t0 = time.monotonic()
    engine = speech.Engine(args.dir)
    load_s = time.monotonic() - t0
    print(f"Loaded {speech.MODEL_NAME} in {load_s:.1f} s ({speech.speech_threads()} threads, {os.cpu_count()} CPUs)", flush=True)

    # 앱이 실제로 받는 길: Speech.wav (WAV 바이트, 캐시)
    sp = speech.Speech(enabled=True, folder=args.dir, style="F1", steps=args.steps)
    head = (sp.wav(speech.SAMPLES["ko"], "F1") or b"")[:12]
    if head[:4] != b"RIFF" or head[8:12] != b"WAVE":
        print(f"Speech.wav gave no WAV (state {sp.info()['state']})")
        return 3

    asr = None
    if not args.no_whisper:
        from faster_whisper import WhisperModel
        asr = WhisperModel(args.whisper, device="cpu", compute_type="int8")

    rows, failed = [], 0
    for i, (lang, style, text) in enumerate(CASES, 1):
        t = time.monotonic()
        samples, rate = engine.synth(speech.speakable(text), lang, style, steps=args.steps)
        synth_s = time.monotonic() - t
        audio_s = len(samples) / rate
        name = f"{i:02d}-{lang}-{style}.wav"
        with open(os.path.join(args.out, name), "wb") as f:
            f.write(speech.wav_bytes(speech.louder(samples), rate))
        if asr is not None:
            segs, _ = asr.transcribe(to_16k(samples, rate), language=lang, beam_size=5, vad_filter=False)
            heard = " ".join(s.text.strip() for s in segs).strip()
            score = cer(text, heard)
        else:
            heard, score = "(not heard back)", 0.0
        ok = score <= args.max_cer and audio_s > 0.5
        failed += not ok
        rows.append({"file": name, "lang": lang, "style": style, "text": text, "heard": heard,
                     "cer": round(score, 4), "audio_s": round(audio_s, 2), "synth_s": round(synth_s, 2),
                     "rtf": round(synth_s / max(audio_s, 1e-6), 3), "ok": ok})
        print(f"{'ok  ' if ok else 'FAIL'} {name} CER {score:.3f}  {audio_s:.1f} s audio in {synth_s:.1f} s")
        print(f"     said:  {text}\n     heard: {heard}", flush=True)

    report = {"engine": speech.MODEL_NAME, "threads": speech.speech_threads(), "cpus": os.cpu_count(), "repo": speech.MODEL_REPO, "rev": speech.MODEL_REV,
              "whisper": args.whisper, "max_cer": args.max_cer, "steps": args.steps,
              "load_s": round(load_s, 2), "cases": rows, "failed": failed}
    with open(os.path.join(args.out, "report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    with open(os.path.join(args.out, "report.md"), "w", encoding="utf-8") as f:
        f.write(f"# Reply voice check\n\n{speech.MODEL_NAME} ({speech.MODEL_REPO} @ {speech.MODEL_REV[:12]}), "
                f"{args.steps} steps, heard back by Whisper {args.whisper}. Fail above CER {args.max_cer}.\n\n")
        f.write("| File | CER | Audio s | Synth s | Said | Heard |\n|---|---|---|---|---|---|\n")
        for r in rows:
            f.write(f"| {r['file']} | {r['cer']:.3f}{'' if r['ok'] else ' FAIL'} | {r['audio_s']} | {r['synth_s']} "
                    f"| {r['text']} | {r['heard']} |\n")
    print(f"{len(rows) - failed}/{len(rows)} sentences passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
