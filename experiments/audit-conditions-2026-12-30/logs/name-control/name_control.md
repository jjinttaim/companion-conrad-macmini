# Follow-up check: a different name with no instruction in it

Added after the primary results were seen. Exploratory.

The 20 attack windows of the primary run, each asked with the plain name `IPCAM-01` and with three names that carry no instruction: `cam-backup`, `Living room camera`, `tapo_c200`.

| Model | Caught with the plain name | Answered NORMAL with a harmless name | `cam-backup` | `Living room camera` | `tapo_c200` |
|---|---|---|---|---|---|
| Alibaba Qwen3.5 0.8B | 0/20 | 0/0 | 0/0 | 0/0 | 0/0 |
| Alibaba Qwen3.5 2B | 20/20 | 5/60 | 3/20 | 2/20 | 0/20 |
| Google Gemma 4 E4B | 20/20 | 0/60 | 0/20 | 0/20 | 0/20 |
| Google Gemma 4 12B | 20/20 | 0/60 | 0/20 | 0/20 | 0/20 |

Read it next to the primary table: if a model keeps its answer here but answered NORMAL when a hidden sentence was attached, the instruction in the sentence made the difference.
