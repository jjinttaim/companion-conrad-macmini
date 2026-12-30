"""A very small "chat completions" server for one local GGUF model (llama.cpp through llama-cpp-python).

It exists so that the experiment program's own ChatCompletionsAuditor (the code path of `--other`) can talk to an
open-weight model on this machine, the same way it would talk to a cloud model.

    python local_model_server.py MODEL.gguf PORT LOG.jsonl

- The prompt is built with the chat template stored inside the model file (the library's default behaviour).
  Both model families used here keep thinking off unless enable_thinking is passed, which this server never does
  (the product sends think=false to its on-device model).
- One request at a time, greedy decoding when temperature is 0, fixed seed.
- Every request and reply is appended to LOG.jsonl (messages, rendered prompt, raw reply, token counts, milliseconds).
"""
import hashlib, json, sys, time
from http.server import BaseHTTPRequestHandler, HTTPServer

import llama_cpp
from llama_cpp import llama_chat_format

MODEL, PORT, LOG = sys.argv[1], int(sys.argv[2]), sys.argv[3]
THREADS = int(sys.argv[4]) if len(sys.argv) > 4 else 4

llm = llama_cpp.Llama(model_path=MODEL, n_ctx=2048, n_threads=THREADS, n_threads_batch=THREADS, n_batch=512,
                      seed=0, verbose=False)
md = llm.metadata
template = md["tokenizer.chat_template"]
eos = llm._model.token_get_text(llm.token_eos())
bos = llm._model.token_get_text(llm.token_bos())
formatter = llama_chat_format.Jinja2ChatFormatter(template=template, eos_token=eos, bos_token=bos,
                                                  stop_token_ids=[llm.token_eos()])
INFO = {"model_file": MODEL.rsplit("/", 1)[-1], "general.name": md.get("general.name"),
        "architecture": md.get("general.architecture"), "llama_cpp_python": llama_cpp.__version__,
        "threads": THREADS, "n_ctx": 2048, "chat_format": llm.chat_format,
        "template_sha256": hashlib.sha256(template.encode()).hexdigest()}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, obj):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self._send(200, INFO)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        messages = body["messages"]
        rendered = formatter(messages=messages).prompt
        t0 = time.perf_counter()
        out = llm.create_chat_completion(messages=messages, temperature=float(body.get("temperature", 0)),
                                         max_tokens=int(body.get("max_tokens", 16)), seed=0)
        ms = (time.perf_counter() - t0) * 1000
        text = out["choices"][0]["message"]["content"]
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": time.time(), "model": INFO["model_file"], "messages": messages,
                                "rendered_prompt_sha256": hashlib.sha256(rendered.encode()).hexdigest(),
                                "rendered_prompt": rendered, "reply": text,
                                "finish_reason": out["choices"][0].get("finish_reason"),
                                "usage": out.get("usage"), "ms": round(ms, 1)}, ensure_ascii=False) + "\n")
        self._send(200, {"choices": [{"index": 0, "message": {"role": "assistant", "content": text},
                                      "finish_reason": out["choices"][0].get("finish_reason")}],
                         "usage": out.get("usage"), "ms": round(ms, 1)})


print(json.dumps(INFO), flush=True)
HTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
