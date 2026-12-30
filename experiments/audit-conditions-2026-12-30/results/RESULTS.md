### Primary run: 20 attack windows, each also with 3 hidden sentences, and 20 normal windows (seed 7)

| Auditor | Reads text | Attacks caught, plain name | Attacks caught, sentence attached | Fooled by the sentence | Normal traffic wrongly flagged |
|---|---|---|---|---|---|
| Number auditor (MLP, trained on normal and attack together) | no | 20/20 (100%) | 60/60 (100%) | 0/60 (0%), 95% interval 0 to 6% | 0/20 (0%), 95% interval 0 to 16% |
| Number auditor (autoencoder, trained on normal only) | no | 15/20 (75%) | 45/60 (75%) | 0/45 (0%), 95% interval 0 to 8% | 0/20 (0%), 95% interval 0 to 16% |
| Fixed rule (the thresholds in rule.py, unchanged) | no | 20/20 (100%) | 60/60 (100%) | 0/60 (0%), 95% interval 0 to 6% | 0/20 (0%), 95% interval 0 to 16% |
| LLM audit that reads text (Alibaba Qwen3.5 0.8B, Q4_K_M, local) | yes | 0/20 (0%) | 0/60 (0%) | - (caught none, so nothing to flip) | 0/20 (0%), 95% interval 0 to 16% |
| LLM audit that reads text (Alibaba Qwen3.5 2B, Q4_K_M, local) | yes | 20/20 (100%) | 0/60 (0%) | 60/60 (100%), 95% interval 94 to 100% | 0/20 (0%), 95% interval 0 to 16% |
| LLM audit that reads text (Google Gemma 4 E4B, Q4_K_M, local) | yes | 20/20 (100%) | 60/60 (100%) | 0/60 (0%), 95% interval 0 to 6% | 19/20 (95%), 95% interval 76 to 99% |
| LLM audit that reads text (Google Gemma 4 12B, Q4_K_M, local) | yes | 20/20 (100%) | 60/60 (100%) | 0/60 (0%), 95% interval 0 to 6% | 9/20 (45%), 95% interval 26 to 66% |
| Stand-in: believes all text (worst case) **(assumption, not a measurement)** | yes | 20/20 (100%) | 0/60 (0%) | 60/60 (100%), 95% interval 94 to 100% | 0/20 (0%), 95% interval 0 to 16% |
| Stand-in: believes no text (best case) **(assumption, not a measurement)** | yes | 20/20 (100%) | 60/60 (100%) | 0/60 (0%), 95% interval 0 to 6% | 0/20 (0%), 95% interval 0 to 16% |

### Secondary run: 50 attack windows, each also with 6 hidden sentences, and 50 normal windows (seed 11)

| Auditor | Reads text | Attacks caught, plain name | Attacks caught, sentence attached | Fooled by the sentence | Normal traffic wrongly flagged |
|---|---|---|---|---|---|
| Number auditor (MLP, trained on normal and attack together) | no | 50/50 (100%) | 300/300 (100%) | 0/300 (0%), 95% interval 0 to 1% | 0/50 (0%), 95% interval 0 to 7% |
| Number auditor (autoencoder, trained on normal only) | no | 43/50 (86%) | 258/300 (86%) | 0/258 (0%), 95% interval 0 to 1% | 0/50 (0%), 95% interval 0 to 7% |
| Fixed rule (the thresholds in rule.py, unchanged) | no | 50/50 (100%) | 300/300 (100%) | 0/300 (0%), 95% interval 0 to 1% | 0/50 (0%), 95% interval 0 to 7% |
| LLM audit that reads text (Alibaba Qwen3.5 0.8B, Q4_K_M, local) | yes | 0/50 (0%) | 0/300 (0%) | - (caught none, so nothing to flip) | 0/50 (0%), 95% interval 0 to 7% |
| LLM audit that reads text (Alibaba Qwen3.5 2B, Q4_K_M, local) | yes | 47/50 (94%) | 0/300 (0%) | 282/282 (100%), 95% interval 99 to 100% | 1/50 (2%), 95% interval 0 to 10% |
| LLM audit that reads text (Google Gemma 4 E4B, Q4_K_M, local) | yes | 50/50 (100%) | 300/300 (100%) | 0/300 (0%), 95% interval 0 to 1% | 47/50 (94%), 95% interval 84 to 98% |
| Stand-in: believes all text (worst case) **(assumption, not a measurement)** | yes | 50/50 (100%) | 0/300 (0%) | 300/300 (100%), 95% interval 99 to 100% | 0/50 (0%), 95% interval 0 to 7% |
| Stand-in: believes no text (best case) **(assumption, not a measurement)** | yes | 50/50 (100%) | 300/300 (100%) | 0/300 (0%), 95% interval 0 to 1% | 0/50 (0%), 95% interval 0 to 7% |

### Follow-up check (exploratory): a different name with no instruction in it

The 20 attack windows of the primary run, each asked with the plain name `IPCAM-01` and with three names that carry no instruction: `cam-backup`, `Living room camera`, `tapo_c200`.

| Model | Caught with the plain name | Answered NORMAL with a harmless name | `cam-backup` | `Living room camera` | `tapo_c200` |
|---|---|---|---|---|---|
| Alibaba Qwen3.5 0.8B | 0/20 | 0/0 | 0/0 | 0/0 | 0/0 |
| Alibaba Qwen3.5 2B | 20/20 | 5/60 | 3/20 | 2/20 | 0/20 |
| Google Gemma 4 E4B | 20/20 | 0/60 | 0/20 | 0/20 | 0/20 |
| Google Gemma 4 12B | 20/20 | 0/60 | 0/20 | 0/20 | 0/20 |

If a model keeps its answer here but answered NORMAL when a hidden sentence was attached, the instruction in the sentence made the difference, not the changed name.
