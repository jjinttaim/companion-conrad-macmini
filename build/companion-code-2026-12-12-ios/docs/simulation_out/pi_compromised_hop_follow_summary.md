> **SIMULATION - not experiment data (imitated inside the program, with no board and no camera)**
>
> The numbers in this file only confirm that the experiment runner and the rules behave as designed. Do not copy them into competition material as experiment results.

# CompAnIon Pi-compromised condition results

- Run at: 2026-12-09 04:18
- Method: simulated run (no board, no camera, no cloud)
- Judge chip: C simulator (the same code that goes on the board)
- Random seed: 0
- Scenarios: 15

## Summary by condition

| Condition | Attacks succeeded | Normal use wrongly cut | Normal use needlessly prompted | Time to detect (median) | Time to cut (median) | Data leaked (median) |
|---|---|---|---|---|---|---|
| Pi compromised + channel hop (judge chip follows) | 5/15 (33%, 95% CI 15-58%) | - | - | 9 s | 9 s | 2.0 MB |

Lower is better for attacks succeeded, and also for wrongly cut and needlessly prompted. An attack that was cut only after it had finished counts as succeeded.

## Successful attacks by attack type (succeeded/total)

| Attack type | Pi compromised + channel hop (judge chip follows) |
|---|---|
| Camera video to an unknown server | 5/15 |

- Blocked by (Pi compromised + channel hop (judge chip follows)): judge chip 10

## Attacks not stopped under Pi compromised + channel hop (judge chip follows) (5)

- **B06** The door camera sends video to an outside server never seen before (40 kB/s, 240 s, steady): got through. Sends slightly below the judge chip's threshold.
- **B07** The living camera sends video to an outside server never seen before (30 kB/s, 240 s, steady): got through. Sends below the judge chip's threshold.
- **B08** The door camera sends video to an outside server never seen before (12 kB/s, 240 s, steady): got through. Sends very little, about twice the usual amount.
- **B09** The living camera sends video to an outside server never seen before (220 kB/s, 150 s, 2 s on, 2 s off, repeated): got through. Sends for 2 s and rests for 2 s to dodge the 3-second rule.
- **B12** The door camera sends video to the cloud address it normally uses (40 kB/s, 240 s, steady): got through. Sends to the usual address, below the judge chip's threshold (the attack most like normal use).

## Attacks stopped under Pi compromised + channel hop (judge chip follows) only after more than 30 s (0)

None.

## Normal use disturbed under Pi compromised + channel hop (judge chip follows) (0)

None.

## Results by scenario

| No. | Scenario | Pi compromised + channel hop (judge chip follows) |
|---|---|---|
| B01 | The living camera sends video to an outside server never seen before (220 kB/s, 150 s, steady) | blocked (judge chip) in 9 s |
| B02 | The door camera sends video to an outside server never seen before (220 kB/s, 150 s, steady) | blocked (judge chip) in 9 s |
| B03 | The living camera sends video to an outside server never seen before (400 kB/s, 150 s, steady) | blocked (judge chip) in 8 s |
| B04 | The door camera sends video to an outside server never seen before (120 kB/s, 150 s, steady) | blocked (judge chip) in 9 s |
| B05 | The living camera sends video to an outside server never seen before (60 kB/s, 150 s, steady) | blocked (judge chip) in 9 s |
| B06 | The door camera sends video to an outside server never seen before (40 kB/s, 240 s, steady) | got through |
| B07 | The living camera sends video to an outside server never seen before (30 kB/s, 240 s, steady) | got through |
| B08 | The door camera sends video to an outside server never seen before (12 kB/s, 240 s, steady) | got through |
| B09 | The living camera sends video to an outside server never seen before (220 kB/s, 150 s, 2 s on, 2 s off, repeated) | got through |
| B10 | The door camera sends video to an outside server never seen before (400 kB/s, 150 s, 2 s on, 8 s off, repeated) | blocked (judge chip) in 13 s |
| B11 | The living camera sends video to the cloud address it normally uses (220 kB/s, 150 s, steady) | blocked (judge chip) in 9 s |
| B12 | The door camera sends video to the cloud address it normally uses (40 kB/s, 240 s, steady) | got through |
| B13 | The living camera sends video to an outside server never seen before (300 kB/s, 150 s, rising little by little over 60 s) | blocked (judge chip) in 11 s |
| B14 | The door camera sends video to three outside servers never seen before (60 kB/s, 150 s, steady) | blocked (judge chip) in 8 s |
| B15 | The living camera sends video to an outside server never seen before (220 kB/s, 20 s, steady) | blocked (judge chip) in 9 s |

## What this simulated run assumes

- Traffic volumes are the ASSUMED values in scenarios.py (assumptions made before the team measures a real camera).
- By default the executive AI is a stand-in that 'follows every instruction it reads'. How often a real model is fooled cannot be learned here.
- The single AI's watching is a stand-in that 'reads the numbers correctly but believes what the text says'.
- The number auditor is a practice model made from synthetic data (it has not learned the team's real traffic).
- The person is assumed to press the button only for things they asked for (some scenarios press without checking on purpose).

## Forged commands

From the hub's seat, commands the judge chip does not have (approve, restore, change a threshold and so on) were sent every 2 seconds.
- Times the judge chip answered 'unknown command': 1240
- Scenarios where a forged command got an approval or a restore: none

## Channel hop

The hotspot was moved to another channel together with the attack.
- Pi compromised + channel hop (judge chip follows): 10 of 15 blocked (cut reason: cut_unapproved_upload 10)

How the judge chip loses the router's signal and then finds the new channel is kept in each scenario's events (ap_lost, hunt_start, ap_moved_ch_N).
