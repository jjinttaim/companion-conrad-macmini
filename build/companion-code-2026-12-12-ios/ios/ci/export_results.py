"""CI 결과를 사람이 읽을 모양으로 꺼냅니다 (macOS 러너에서 돕니다).

- xcresult 의 화면 사진을 이름 그대로 png 로
- 시험 결과 요약(JSON)과 실패한 시험 목록
- xcodebuild 기록에서 오류 줄만 모아 errors.txt, 그리고 GitHub 주석(::error) 10개까지

사용: python3 export_results.py <xcresult 경로> <xcodebuild 기록> <나갈 폴더>
"""
import json
import os
import re
import shutil
import subprocess
import sys


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def main(result: str, log: str, out: str) -> None:
    os.makedirs(out, exist_ok=True)
    shots = os.path.join(out, "screens")
    raw = os.path.join(out, "_raw")
    os.makedirs(shots, exist_ok=True)
    errors = []
    if os.path.exists(log):
        for line in open(log, errors="replace"):
            if re.search(r"(error:|\*\* (BUILD|TEST) FAILED|Testing failed|failed \(|XCTAssert|fatal error)", line):
                errors.append(line.rstrip()[:600])
    with open(os.path.join(out, "errors.txt"), "w") as f:
        f.write("\n".join(errors) + "\n")
    if os.path.exists(result):
        r = run(["xcrun", "xcresulttool", "get", "test-results", "summary", "--path", result])
        open(os.path.join(out, "summary.json"), "w").write(r.stdout or r.stderr)
        r = run(["xcrun", "xcresulttool", "get", "test-results", "tests", "--path", result])
        open(os.path.join(out, "tests.json"), "w").write(r.stdout or r.stderr)
        r = run(["xcrun", "xcresulttool", "export", "attachments", "--path", result, "--output-path", raw])
        manifest = os.path.join(raw, "manifest.json")
        if os.path.exists(manifest):
            for test in json.load(open(manifest)):
                for a in test.get("attachments", []):
                    name = a.get("suggestedHumanReadableName") or a.get("exportedFileName")
                    src = os.path.join(raw, a.get("exportedFileName", ""))
                    if os.path.exists(src) and name:
                        base = re.sub(r"_\d+_[0-9A-F-]{36}", "", os.path.splitext(name)[0])
                        shutil.copy(src, os.path.join(shots, base + os.path.splitext(src)[1]))
        else:
            open(os.path.join(out, "attachments-error.txt"), "w").write(r.stdout + r.stderr)
        shutil.rmtree(raw, ignore_errors=True)
    for e in errors[:10]:
        print("::error::" + e.replace("%", "%25").replace("\r", "").replace("\n", " "))
    try:
        s = json.load(open(os.path.join(out, "summary.json")))
        print(f"::notice title=tests::result={s.get('result')} passed={s.get('passedTests')} failed={s.get('failedTests')} skipped={s.get('skippedTests')}")
        for f in s.get("testFailures", [])[:10]:
            print("::error title=" + f.get("testName", "test") + "::" + f.get("failureText", "")[:500].replace("\n", " "))
    except Exception as e:  # 요약이 없으면 빌드에서 멈춘 것
        print(f"::warning::no test summary ({e})")


if __name__ == "__main__":
    main(*sys.argv[1:4])
