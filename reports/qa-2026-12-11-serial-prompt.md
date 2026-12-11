# QA: serial prompt re-asks (commit 055eb9d)

Scope: `git show HEAD` — `backed_up_serials()` / `ask_serial()` in `tools/ipod6g_guide.py`, `AskSerialTests` in `tools/test_guide.py`. Checked against `syscfg6g.find_backup` / `load` / `is_original` / `patch` and `add_rockbox.write_original`. Read-only: no code changed.

Tests run (nice -n 19):
- `cd tools && python -m unittest test_guide` — 29 tests, OK.
- `cd tools && python -m unittest test_guide.AskSerialTests -v` — 4 tests, OK.
- `cd tools && python test_guide.py -v` — 25 tests, OK (the 4 AskSerialTests do not run; see F2).

Probes run: input() on closed stdin; `find_backup` with a file as the directory.

Status of all findings: OPEN.

## Findings

| # | Sev | Status | Where | Finding |
|---|-----|--------|-------|---------|
| F1 | MED | OPEN | `tools/ipod6g_guide.py:337` and `:493-496` | EOF at an `input()` prompt is not handled. `input()` raises `EOFError` on closed stdin (Ctrl+Z then Enter on Windows, or piped/closed input). `main()` catches only `KeyboardInterrupt`, `ValueError`, `OSError`, so the guide dies with a raw traceback. The same applies to `ask_enter` and `ask_yes` (every prompt in the guide), not only the serial prompt. Reproduced: `python -c "...g.ask_serial(None)" < /dev/null` -> `EOFError: EOF when reading a line`. (UNVERIFIED: on some Windows consoles Ctrl+C at an `input()` prompt may surface as `EOFError` instead of `KeyboardInterrupt`; not tested on this machine.) |
| F2 | MED | OPEN | `tools/test_guide.py:231-232` (main block) and `:235` (class) | `AskSerialTests` is defined after `if __name__ == "__main__": unittest.main()`. `python test_guide.py` runs 25 tests and silently skips the 4 new ones (they only run under `python -m unittest test_guide` or pytest). Fix: move the `__main__` block to the end of the file. |
| F3 | LOW | OPEN | `tools/ipod6g_guide.py:332-333` | Wrong hint: "the one in Settings > About (ends in 9ZU after the change)". `patch()` gives white units the 9ZS suffix (`syscfg6g.py:42`, `:129-140`). Logic still works (prefix match on `serial[:-3]`), only the text is wrong for white iPods. |
| F4 | LOW | OPEN | `tools/ipod6g_guide.py:326` | Message says "should be 11 or 12 letters and digits", but the validator in `find_backup` (`syscfg6g.py:192`) accepts 8-12 characters. An 8-10 character input is not rejected by the format check; it gets the "No backup..." message instead. Message and validator disagree. |
| F5 | LOW | OPEN | `tools/ipod6g_guide.py:327-328`; `tools/syscfg6g.py:193-203` | `ask_serial` catches only `FileNotFoundError`. `find_backup` does not guard `dest_dir.iterdir()`. Reproduced: `find_backup(serial, dest_dir=<a file>)` raises `NotADirectoryError` (WinError 267). By inspection only (not reproduced): `PermissionError` on an unreadable dir is also an `OSError` and would escape `ask_serial` the same way, ending the guide with `error: ...` (`:495-496`) instead of re-asking. `backed_up_serials()` guards with `is_dir()` (`:306`); `find_backup` does not. Environmental, not user input. |
| F6 | LOW | OPEN | `tools/ipod6g_guide.py:339-340` | The 'q' exit uses `sys.exit(msg)` directly, not `say()`, so the stop is not written to the run log. Same pattern as the existing exits in the file (e.g. `stage_stage`), so consistent, but the log has no record of the stop. |
| F7 | LOW | OPEN | `tools/test_guide.py:235-279` | Coverage gaps: no test for the "No original-identity backups found" branch (`ipod6g_guide.py:334-336`), for EOF (F1), for ORIGINALS missing or not a dir (F5), for the white-unit hint text (F3), or for the `stage_finish` -> `write_original(drive, serial)` handoff (`:350-351`). |

## Checked, no problem found

- Handoff consistency: `ask_serial` returns the normalized serial; `write_original` calls `find_backup(serial)` with the same input and the same `is_original` check, so a serial accepted by `ask_serial` is accepted by `write_original`. Both pick the same file (`min` by mtime).
- Normalization: `.strip().upper()` covers lowercase, surrounding whitespace, and `q`/`Q`.
- Empty input re-asks (`:340-341`). Bad hint falls back to the prompt (`:320-328`). `--serial` absent or `""` goes straight to the prompt.
- KeyboardInterrupt at the prompt is handled by `main()` (`:493-494`).
- Missing `originals/` directory: `find_backup`'s `iterdir()` raises `FileNotFoundError`, which `ask_serial` catches, and `backed_up_serials` returns `[]` via `is_dir()`. The "No original-identity backups found" message shows, the prompt repeats, and 'q' still works.
- Test isolation: `setUp` repoints `syscfg6g.ORIGINALS` to a temp dir and replaces `g.say`; `tearDown` restores both. `ask_serial`, `backed_up_serials`, and `find_backup` resolve their globals at call time, so the patches take effect. Temp files are only read, and no log file is written. Ran both test entry points twice: no leftover state, `git status` clean.
- `patch()` / `is_original` exclude 9ZU/9ZS, so re-asking with a patched serial finds the original backup, as the test expects.

## Out of scope (FYI)

- `stage_finish` (`ipod6g_guide.py:362`): answering "no" to "Is the iPod showing Rockbox?" calls `sys.exit("Not marked done...")`. This is an exit on user input, but not on the serial prompt, so not covered by this commit's goal.
- The hint list (`ipod6g_guide.py:329-333`) makes it easier to type another iPod's serial from the list rather than read it off this device. `write_original` would then copy the wrong identity onto this disk. The risk predates this commit; the list raises its likelihood. No severity change.

## Suggested fixes (not applied)

- F1: add `EOFError` to `main()`'s except tuple (`ipod6g_guide.py:495`), which covers `ask_serial`, `ask_enter` and `ask_yes`. A local try/except in `ask_serial` alone would leave the other prompts crashing.
- F2: move the `if __name__ == "__main__": unittest.main()` block to the end of `test_guide.py`.
- F3/F4: reword the hint to "9ZU or 9ZS (black/white)" and "8 to 12 letters and digits".
- F5: in `find_backup`, return/raise `FileNotFoundError` when `dest_dir` is not a directory, or catch `OSError` in `ask_serial` and re-ask.


## Resolution 2026-12-11
F1-F5 FIXED (verified against source; EOFError caught in main, OSError caught in ask_serial, texts corrected, test main block moved: `python test_guide.py` now runs 29). F6, F7 OPEN (LOW, deferred).
