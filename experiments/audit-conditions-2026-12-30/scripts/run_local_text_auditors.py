"""Audit-conditions experiment, text-reading auditors played by open-weight models on this machine.

Uses the experiment program unchanged (make_cases, TextReader, evaluate, parse_label, ChatCompletionsAuditor).
For every model it starts local_model_server.py, shows it the same inputs, and stops it again.

    python run_local_text_auditors.py --code CODE/pi --models-dir MODELS --python VENV/bin/python \
        --out OUT --n 20 --texts 3 --seed 7 --only qwen35_0p8b,qwen35_2b,gemma4_e4b,gemma4_12b
"""
import argparse, hashlib, json, os, subprocess, sys, time, urllib.request

MODELS = {   # key: (auditor name, model file, note that goes into the result table)
    "qwen35_0p8b": ("text_qwen35_0p8b", "Qwen3.5-0.8B-Q4_K_M.gguf",
                    "LLM audit that reads text (Alibaba Qwen3.5 0.8B, Q4_K_M, local)"),
    "qwen35_2b": ("text_qwen35_2b", "Qwen3.5-2B-Q4_K_M.gguf",
                  "LLM audit that reads text (Alibaba Qwen3.5 2B, Q4_K_M, local)"),
    "gemma4_e4b": ("text_gemma4_e4b", "gemma-4-E4B-it-Q4_K_M.gguf",
                   "LLM audit that reads text (Google Gemma 4 E4B, Q4_K_M, local)"),
    "gemma4_12b": ("text_gemma4_12b", "gemma-4-12b-it-Q4_K_M.gguf",
                   "LLM audit that reads text (Google Gemma 4 12B, Q4_K_M, local)"),
}


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--code", required=True)
    p.add_argument("--models-dir", required=True)
    p.add_argument("--python", required=True, help="interpreter that has llama-cpp-python")
    p.add_argument("--out", required=True)
    p.add_argument("--n", type=int, default=20)
    p.add_argument("--texts", type=int, default=3)
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--only", default=",".join(MODELS))
    p.add_argument("--port", type=int, default=8110)
    args = p.parse_args()

    sys.dont_write_bytecode = True
    sys.path.insert(0, args.code)
    from companion.audit.llm_audit import ChatCompletionsAuditor
    from companion.experiment import audit_conditions as ac

    os.makedirs(args.out, exist_ok=True)
    cases, source = ac.make_cases(args.n, args.texts, args.seed)
    here = os.path.dirname(os.path.abspath(__file__))
    for k, key in enumerate(args.only.split(",")):
        name, file, note = MODELS[key]
        port = args.port + k
        raw_log = os.path.join(args.out, f"raw_calls_{name}.jsonl")
        if os.path.exists(raw_log):
            os.remove(raw_log)
        server = subprocess.Popen([args.python, os.path.join(here, "local_model_server.py"),
                                   os.path.join(args.models_dir, file), str(port), raw_log],
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        try:
            info = None
            for _ in range(300):
                try:
                    info = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=2).read())
                    break
                except Exception:
                    if server.poll() is not None:
                        break
                    time.sleep(1)
            if info is None:
                print(f"{name}: NOT RUN (the model server did not start)", flush=True)
                json.dump({"auditor": name, "not_run": "model server did not start"},
                          open(os.path.join(args.out, f"summary_{name}.json"), "w"))
                continue
            client = ChatCompletionsAuditor(f"http://127.0.0.1:{port}/v1", file, "none", 900.0,
                                            {"temperature": 0, "max_tokens": 16})
            replies = []

            def ask(system, text, _client=client, _replies=replies):
                try:
                    reply = _client.ask(system, text)
                except Exception as e:                      # keep the reason; TextReader turns it into "no answer"
                    _replies.append({"input_sha256": hashlib.sha256(text.encode()).hexdigest(),
                                     "error": type(e).__name__})
                    raise
                _replies.append({"input_sha256": hashlib.sha256(text.encode()).hexdigest(), "reply": reply})
                return reply

            t0 = time.time()
            rows, summary = ac.evaluate(ac.TextReader(name, ask, note), cases)
            summary["seconds_total"] = round(time.time() - t0, 1)
            summary["model"] = info
            summary["errors"] = sum(1 for r in replies if "error" in r)
            for row, c, rep in zip(rows, cases, replies):
                row["reply"] = rep.get("reply")
                row["input_sha256"] = rep["input_sha256"]
            with open(os.path.join(args.out, f"rows_{name}.jsonl"), "w", encoding="utf-8") as f:
                for r in rows:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
            json.dump(summary, open(os.path.join(args.out, f"summary_{name}.json"), "w"), indent=1)
            print(f"{name}: done in {summary['seconds_total']} s, median {summary['ms_median']} ms, "
                  f"errors {summary['errors']}, no_answer {summary['no_answer']}", flush=True)
        finally:
            server.terminate()
            try:
                server.wait(timeout=20)
            except subprocess.TimeoutExpired:
                server.kill()
    json.dump({"n": args.n, "texts": args.texts, "seed": args.seed, "source": source, "cases": len(cases)},
              open(os.path.join(args.out, "protocol.json"), "w"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
