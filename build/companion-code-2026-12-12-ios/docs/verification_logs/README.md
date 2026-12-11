# Verification log files (2026-12-09 and 2026-12-10)

These are the raw outputs behind the results in `docs/VERIFICATION.md`. All of them come from inside a container, without boards.
The first table is the round after the program output was switched to English (2026-12-09). Anything that was not rerun has its date in the table.
The second table is the round for the Mac mini edition (2026-12-10). Those files end in `_macmini`, and the 2026-12-09 files were left as they are.

## 2026-12-09

| File | What | Run on |
| --- | --- | --- |
| `pytest_py313.log`, `pytest_py311.log` | All Python automated tests (3.13.18, 3.11.18), after the documentation was translated into English | 2026-12-09 |
| `screen_logic.log` | Screen logic tests (`node --test tests/screen_logic.test.js`) | 2026-12-09 |
| `host_tests.log` | PC unit tests for the judge chip rules and the calculation part of the fake device (`make -C firmware/host all test`) | 2026-12-09 |
| `sync_core.log` | Whether the copies in the Arduino sketch folders match the originals (`firmware/tools/sync_core.py --check`) | 2026-12-09 |
| `arduino_judge_plain.log`, `arduino_judge_sign.log`, `arduino_fake.log` | Arduino sketch syntax checks (Arduino-ESP32 3.3.13 headers, `-fsyntax-only`). The judge chip with signing off and on | 2026-12-08 (the sketches have not changed since) |
| `idf_doc_check.log` | The `idf.py` commands from the docs run word for word (ESP-IDF v5.5.6: unlocked, locked without a key, locked after making a key, bootloader, release, signing) | 2026-12-09 |
| `idf_sizes.txt` | Firmware sizes and lock settings produced by the builds above (taken from the build logs) | 2026-12-09 |
| `container_install.log` | Full output of the install script, the install check and the experiment helper script run in a throwaway container | 2026-12-09 |
| `sim_all.log` | One full simulated run (`experiment all`). The results are in `docs/simulation_out/` and are not experiment numbers | 2026-12-09 |

## 2026-12-10, Mac mini edition

Nothing here ran on a Mac, on macOS or on a real router. The Mac's tools and the router were stand-ins (`docs/VERIFICATION.md` section 14.2).

| File | What |
| --- | --- |
| `pytest_py313_macmini.log`, `pytest_py311_macmini.log` | All Python automated tests (3.13.18, 3.11.18) with the Mac mini edition in: the tests of 2026-12-09, the three `test_macmini_*.py` files and the longer `test_docs.py` |
| `host_tests_macmini.log` | The same PC unit tests as `host_tests.log`, built and run again (the firmware code did not change) |
| `shell_checks_macmini.log` | Syntax checks of the eleven new shell scripts: `bash -n`, `dash -n`, `busybox ash -n` and `shellcheck` |
| `sync_core_macmini.log` | `firmware/tools/sync_core.py --check` again |
| `screen_logic_macmini.log` | `node --test tests/screen_logic.test.js` again (the screen code did not change) |
| `sim_all_macmini.log` | One full simulated run with the changed code, then a file-by-file comparison with the 2026-12-09 results in `docs/simulation_out/`. The result rows are the same byte for byte; the summaries differ only in the run time and the measured milliseconds. `docs/simulation_out/` still holds the 2026-12-09 files |
| `container_install_macmini.log` | The Raspberry Pi edition installed again from this folder in a throwaway container (`docker run --rm --network none`, Debian 13 with Python 3.13.18, not privileged), in the same order as `container_install.log`. At its end, a comparison with that 2026-12-09 log: the install check, the person's commands and the file checks are the same line for line |
| `container_install_macmini_driver/` | What ran inside that container: `run_pi_install.sh` (the steps), `send_as.py` (sends one message as a given user and role), `systemctl` (a stand-in that only writes down what it was asked) |

Not rerun on 2026-12-10, because the files they cover did not change: the Arduino syntax checks and the ESP-IDF builds.

The two pytest logs and the container check were recorded before the last edits of that day: the results in `docs/VERIFICATION.md` section 14.3, this folder's files, and one comment in `pi/requirements.txt`.
No program code changed after them. `test_docs.py` was run once more after those edits.

The container for `container_install_macmini.log` was started like this, from a copy of this folder without caches and built test programs (`/src`), with the Python packages downloaded beforehand (`/wheels`):

```bash
docker run --rm --network none -v "$COPY":/src:ro -v "$WHEELS":/wheels:ro \
  -v "$PWD/docs/verification_logs/container_install_macmini_driver":/harness-ro:ro \
  python:3.13-trixie bash /harness-ro/run_pi_install.sh
```

The image is Docker's official `python:3.13-trixie` (pulled through Google's mirror, `mirror.gcr.io/library/python:3.13-trixie`, because Docker Hub refused the download that day).
It has no systemd, and so no `/etc/modules-load.d`, a folder that systems running systemd have (Raspberry Pi OS is one, and the Ubuntu image used on 2026-12-09 had it).
The driver makes that folder first. Without it `setup_pi.sh` stops at its step 6. `setup_pi.sh` was left as it is.

## Notes on the logs

`ANTHROPIC_API_KEY=placeholder-not-a-key` in `container_install.log` is a fake value put there to check that "rerunning the install does not overwrite the secret files".
No real key or token appears in any log.

In `container_install.log` and `container_install_macmini.log`, lines starting with `##########` and lines starting with `---` are not program output. They are step titles added by the side running the test.
The only Hangul left in those logs is in the comments of the settings file (`config.yaml`).
`ANTHROPIC_API_KEY=placeholder-not-a-key` appears in both for the same reason.
