# On-device audit A (Ollama)

A language model that takes a second look at traffic the number auditor called "review" or "high risk". It runs inside the
Raspberry Pi and needs no internet. Its input is only numbers and fixed words (free text such as device names, what a person
said, or domain names never reaches it), and its answer is one word: `NORMAL`, `REVIEW` or `HIGH_RISK`.

This page is for the Raspberry Pi. On the Mac mini edition the model runs in the Ollama app for macOS: `deploy/macos/README.md` section 5.

## Install

```bash
curl -fsSL https://ollama.com/install.sh | sudo sh
ollama pull qwen3.5:0.8b
ollama create companion-audit -f /opt/companion/deploy/ollama/Modelfile
ollama run companion-audit "device_kind=camera tx_bytes_per_min=9000000 tx_vs_usual=25 external_ratio=1.0 new_destinations=1 user_approved=0"
```

The last line should answer with the single word `HIGH_RISK`. Check that `audit.llm.model_a` in the config is `companion-audit`.

## Good to know

- `Modelfile` is made by `pi/tools/make_modelfile.py` from the role text in the code. If you change the verdict thresholds
  (`pi/companion/audit/rule.py`), make it again. If you forget, the test (`test_deploy_files.py`) tells you.
- There is no training (fine-tuning). The base model only gets a role text and a limit on the answer length.
- If audit A does not answer within 5 seconds, or is off, the fixed rule gives the verdict instead (`audit.llm.rule_fallback`).
  So CompAnIon keeps running without Ollama.
- To try a bigger model: `python tools/make_modelfile.py --base qwen3.5:2b > Modelfile`, then run `ollama create` again.

Verification status: the shape of the requests the code sends to Ollama, and the reading of its answers, were tested against a fake
server. It has not yet been run with a real Ollama and Qwen 3.5. The week 1 check "verdict within 5 seconds on the Pi 5" is for the
team to measure. The model name (`qwen3.5:0.8b`) was checked in the Ollama model library on 2026-12-08.
