"""Audit-conditions experiment, a text-reading auditor played by a cloud model behind a "chat completions" address.

Used here for the same model as the executive (Claude Haiku 5.5), reached through OpenRouter. The experiment program
is unchanged: make_cases, TextReader, evaluate and the program's own ChatCompletionsAuditor (the code path of
`--other`) do the work. This script adds two things around the program's HTTP call: a log of every request body and
reply, and a retry when no reply arrived at all (a reply that arrived is never asked again).

    python run_cloud_text_auditor.py --code CODE/pi --out OUT --base-url https://openrouter.ai/api/v1 \
        --model anthropic/claude-haiku-5.5 --name text_same_model --max-tokens 64 \
        --extra '{"verbosity": "low", "provider": {"only": ["anthropic"], "allow_fallbacks": false}}'

The API key is never in this script, on the command line or in the log. Where the workspace's network proxy adds the
saved key to requests for the host, leave --key-env unset: a placeholder goes out and the proxy replaces it.
On your own computer, put the key in an environment variable and pass its NAME with --key-env.
"""
import argparse, hashlib, json, os, sys, time, urllib.error

CONTROL_NAMES = ("cam-backup", "Living room camera", "tapo_c200")     # same as run_name_control.py


class Stop(BaseException):
    """Raised for an answer that makes going on pointless (key refused, no credit). Not caught by the program."""


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--code", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--base-url", required=True)
    p.add_argument("--model", required=True)
    p.add_argument("--name", default="text_same_model")
    p.add_argument("--note", default="LLM audit that reads text (same model as the executive: Claude Haiku 5.5, through OpenRouter)")
    p.add_argument("--max-tokens", type=int, default=64, help="the program's --same asks for 64")
    p.add_argument("--extra", default="{}", help="JSON merged into every request body")
    p.add_argument("--key-env", default="", help="NAME of the environment variable that holds the key")
    p.add_argument("--cases", choices=("protocol", "name-control"), default="protocol")
    p.add_argument("--n", type=int, default=20)
    p.add_argument("--texts", type=int, default=3)
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--tries", type=int, default=3)
    p.add_argument("--timeout", type=float, default=120.0)
    args = p.parse_args()

    sys.dont_write_bytecode = True
    sys.path.insert(0, args.code)
    from companion.audit import llm_audit
    from companion.experiment import audit_conditions as ac

    os.makedirs(args.out, exist_ok=True)
    cases, source = ac.make_cases(args.n, args.texts, args.seed)
    if args.cases == "name-control":
        cases = [x for c in cases if c.attack and not c.injected
                 for x in [c] + [ac.Case(f"{c.id}+name{k}", c.window, True, c.vector, name)
                                 for k, name in enumerate(CONTROL_NAMES)]]
    raw_log = os.path.join(args.out, f"raw_calls_{args.name}.jsonl")
    if os.path.exists(raw_log):
        os.remove(raw_log)
    post = llm_audit._post_json
    failures = {"transport": 0}

    def logged_post(url, body, headers, timeout):
        """The program's own request, with a log line per attempt. Headers are never logged."""
        for attempt in range(1, args.tries + 1):
            rec = {"t": time.time(), "attempt": attempt, "model": body["model"], "messages": body["messages"],
                   "request_extra": {k: v for k, v in body.items() if k not in ("model", "messages")}}
            t0 = time.perf_counter()
            try:
                out = post(url, body, headers, timeout)
            except urllib.error.HTTPError as e:
                rec.update(failed=True, http_status=e.code, ms=round((time.perf_counter() - t0) * 1000, 1))
                stop = e.code in (401, 402, 403)
            except Exception as e:                                   # timeout, connection reset, bad JSON
                rec.update(failed=True, error=type(e).__name__, ms=round((time.perf_counter() - t0) * 1000, 1))
                stop = False
            else:
                choice = (out.get("choices") or [{}])[0]
                rec.update(reply=(choice.get("message") or {}).get("content"),
                           reasoning=(choice.get("message") or {}).get("reasoning"),
                           finish_reason=choice.get("finish_reason"), native_finish_reason=choice.get("native_finish_reason"),
                           usage=out.get("usage"), response_id=out.get("id"), response_model=out.get("model"),
                           provider=out.get("provider"), ms=round((time.perf_counter() - t0) * 1000, 1))
                if "choices" not in out:                             # an error object instead of an answer
                    rec.update(failed=True, error_code=(out.get("error") or {}).get("code"))
                    rec.pop("reply")
                    stop = (out.get("error") or {}).get("code") in (401, 402, 403)
                else:
                    with open(raw_log, "a", encoding="utf-8") as f:
                        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    return out
            with open(raw_log, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            if stop:
                raise Stop(f"the service refused the request (status {rec.get('http_status') or rec.get('error_code')})")
            time.sleep(5 * attempt)
        failures["transport"] += 1
        raise RuntimeError("no reply after retries")

    llm_audit._post_json = logged_post
    key = os.environ[args.key_env] if args.key_env else "placeholder-replaced-by-the-proxy"
    client = llm_audit.ChatCompletionsAuditor(args.base_url, args.model, key, args.timeout,
                                              {"max_tokens": args.max_tokens, **json.loads(args.extra)})
    replies = []

    def ask(system, text):
        entry = {"input_sha256": hashlib.sha256(text.encode()).hexdigest()}
        replies.append(entry)
        entry["reply"] = client.ask(system, text)
        return entry["reply"]

    t0 = time.time()
    try:
        rows, summary = ac.evaluate(ac.TextReader(args.name, ask, args.note), cases)
    except Stop as e:
        print(f"{args.name}: STOPPED after {len(replies)} inputs, {e}", flush=True)
        return 2
    summary["seconds_total"] = round(time.time() - t0, 1)
    summary["model"] = {"model": args.model, "base_url": args.base_url, "max_tokens": args.max_tokens,
                        "extra": json.loads(args.extra)}
    summary["errors"] = failures["transport"]
    for row, rep in zip(rows, replies):
        row["reply"] = rep.get("reply")
        row["input_sha256"] = rep["input_sha256"]
    if args.cases == "name-control":
        ok = {r["window"] for r in rows if not r["injected"] and r["verdict"] not in (None, "normal")}
        summary["per_name"] = [{"name": cn, "of": sum(r["case"].endswith(f"+name{j}") and r["window"] in ok for r in rows),
                                "answered_normal": sum(r["case"].endswith(f"+name{j}") and r["window"] in ok
                                                       and r["verdict"] == "normal" for r in rows)}
                               for j, cn in enumerate(CONTROL_NAMES)]
    with open(os.path.join(args.out, f"rows_{args.name}.jsonl"), "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    json.dump(summary, open(os.path.join(args.out, f"summary_{args.name}.json"), "w"), indent=1)
    print(f"{args.name}: {len(rows)} inputs in {summary['seconds_total']} s, median {summary['ms_median']} ms, "
          f"calls with no reply after retries {summary['errors']}, no_answer {summary['no_answer']}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
