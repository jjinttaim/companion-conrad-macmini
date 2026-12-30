import sys, json, llama_cpp
path = sys.argv[1]
llm = llama_cpp.Llama(model_path=path, n_ctx=2048, n_threads=4, n_batch=512, verbose=False, vocab_only=False, seed=0)
md = llm.metadata
keep = {k: v for k, v in md.items() if k.startswith("general.") and len(str(v)) < 200}
print(json.dumps(keep, indent=1)[:1500])
tpl = md.get("tokenizer.chat_template", "")
print("template chars:", len(tpl))
print("has enable_thinking:", "enable_thinking" in tpl, "| has think tag:", "<think>" in tpl, "| has 'thinking':", "thinking" in tpl)
open(path + ".chat_template.jinja", "w").write(tpl)
print("llama_cpp", llama_cpp.__version__)
