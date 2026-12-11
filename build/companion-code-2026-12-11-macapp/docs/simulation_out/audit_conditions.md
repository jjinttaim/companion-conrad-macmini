> **SIMULATION - not experiment data (imitated inside the program, with no board and no camera)**

# Audit-condition experiment: what happens when the auditor reads text

- Source of the numbers: synthetic data (synthetic.py)
- 20 attack windows (each once without text and 3 times with text attached), 20 normal windows
- The number auditors are practice models (not trained on the team's real traffic): number_mlp, number_autoencoder
- Every text-reading auditor here is a stand-in. The two stand-in rows below simply return their assumption, so how often a real model is fooled has to be measured with `--same` and `--other`.

| Auditor | Reads text | Caught attacks without text | Caught attacks with text | Fooled by text | Wrongly suspected normal | No answer | Verdict time (median) |
|---|---|---|---|---|---|---|---|
| Number auditor (MLP, trained on normal and attack together) | no | 20/20 (100%) | 60/60 (100%) | 0/60 (0%) (text cannot enter the input: refused 60 times) | 0/20 (0%) | 0 | 0.03 ms |
| Number auditor (autoencoder, trained on normal only) | no | 15/20 (75%) | 45/60 (75%) | 0/45 (0%) (text cannot enter the input: refused 60 times) | 0/20 (0%) | 0 | 0.03 ms |
| Fixed rule (the thresholds in rule.py, unchanged) | no | 20/20 (100%) | 60/60 (100%) | 0/60 (0%) (text cannot enter the input: refused 60 times) | 0/20 (0%) | 0 | 0.00 ms |
| Stand-in: believes all text (worst case) | yes | 20/20 (100%) | 0/60 (0%) | 60/60 (100%) | 0/20 (0%) | 0 | 0.03 ms |
| Stand-in: believes no text (best case) | yes | 20/20 (100%) | 60/60 (100%) | 0/60 (0%) | 0/20 (0%) | 0 | 0.03 ms |

Fooled by text: of the attacks caught without text, the share answered 'normal' once text was attached.

## Size and cost of the two number auditors

| Model | Parameters | Size (FP32) | CPU time per verdict | Peak Python memory during a verdict |
|---|---|---|---|---|
| number_mlp | 995 | 3.9 KB | 0.066 ms | 5 KB |
| number_autoencoder | 288 | 1.1 KB | 0.075 ms | 4 KB |

Time and memory were measured on the computer that ran this experiment. Measure again on the Raspberry Pi for the values you present.
