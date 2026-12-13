# iPod Classic 6G → 2.0.2 re-identify (for large flash mods)

An iPod Classic **6th gen** (2007, 80/160GB) tops out at firmware 1.1.2, which can't address flash mods larger than 128GB. Firmware **2.0.2** can. This project changes the iPod's factory identity (**SysCFG**, stored at offset 0 of its NOR flash) to a 7th-gen identity so iTunes will install 2.0.2. It then installs Rockbox dual-boot.

## TL;DR

- **What it's for:** a 6th-gen iPod Classic with a big flash card (over 128GB). Its own firmware can't use the whole card; firmware 2.0.2 can. iTunes only installs 2.0.2 on a 7th-gen iPod, so this tool makes your iPod say it's a 7th gen.
- **What you do:** install Python and iTunes 12.10.11.2, plug in ONE iPod, double-click `run_guide.bat`, and do what each box says. You only press keys on the iPod (mostly SELECT + MENU for about 12 seconds) and click Restore in iTunes once.
- **What you get:** Apple firmware 2.0.2 that sees the whole card, plus Rockbox 4.0. Rockbox starts by default; hold MENU while it starts for the Apple firmware.
- **Is it safe:** the guide backs up your iPod's original identity before changing anything, to this folder, Documents, Dropbox and OneDrive, and to the iPod itself at the end. A new download of the tool finds those backups by itself. Stopping halfway is fine: run it again and it carries on where it left off.
- **Two rules:** never update the iPod to 2.0.4 or 2.0.5, and never let Windows format the iPod's small 192MB partition.

It automates [Olsro's manual method](https://github.com/Olsro/reddit-ipod-guides/blob/main/guides/ipod6g-flash-more-recent-firmwares.md). The new SysCFG is byte-identical to his SysCFG Editor v1.2 preset. The tool adds:

- **A guided, resumable console tool** (`run_guide.bat`). Plug in one iPod and follow the boxes. You can stop and re-run at any point, because it works out which stage the iPod is at.
- **A guarded NOR writer.** This is a small Rockbox bootloader addition (`syscfgtool`). It refuses to write unless the request's CRC matches what's currently in NOR, it only changes the fields the preset changes, the serial stem/HwId/MLBN are unchanged and the rest of sector 0 is blank. It then writes, verifies, retries, and restores the old sector if verification fails.
- **A rebuilt `mks5lboot.exe` that accepts 2.0.2.** The dual-boot installer shipped with Rockbox and Rockbox Utility predates 2.0.2. On a 2.0.2 iPod it plays one low tone and writes nothing, so the iPod keeps booting Apple's firmware.

> **Risk.** This writes to your iPod's NOR flash. The tool backs up the original SysCFG and the full NOR before writing, and DFU mode is in ROM, so a failed bootloader send can't brick the iPod. Still, you use this at your own risk. **Keep the `originals/` folder the tool creates.** Every backup is also copied automatically to `Documents\ipod6g-backups` and, if you have them, your Dropbox and OneDrive folders (add more folders, one per line, in `mirrors.txt` next to this README). A fresh download of the tool copies those backups back into its `originals/` on start (also from other copies of the tool in the same folder, and from the iPod's own `ORIGINAL SYSCFG` folder), and at the last step it works out the iPod's serial from its Firmware ID, so you don't have to type it. The flash keeps your iPod's own Firmware ID, so even if every backup is lost, `python tools\reconstruct6g.py <iPod drive> <last 3 characters of the serial on the back>` rebuilds the original identity.

Tested end to end on one 6G (80GB board with a 500GB flash mod): re-identified, restored to 2.0.2 by iTunes with the full 500GB visible, and Rockbox dual-boot installed. A second unit was re-identified by hand with Olsro's method. The full guided flow hasn't yet been run start to finish on a fresh unit; reports are welcome.

## You need (Windows)

| What | Where | Put it |
|---|---|---|
| Python 3 | python.org | on PATH |
| iTunes **12.10.11.2** (provides the DFU driver) | [Apple: iTunes64Setup.exe](https://secure-appldnld.apple.com/itunes12/001-80053-20210422-E8A3B28C-A3B2-11EB-BE07-CE1B67FC6302/iTunes64Setup.exe) | install it |
| Firmware `iPod_35.2.0.2.ipsw` | [Apple](https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-6797.20090909.3uTfE/iPod_35.2.0.2.ipsw) | this folder (the guide offers to download it) |
| Official Rockbox 4.0 `rockbox-ipod6g-4.0.zip` | [rockbox.org](https://download.rockbox.org/release/4.0/rockbox-ipod6g-4.0.zip) | this folder (the guide offers to download it) |

The guide checks both against pinned SHA-256 hashes and offers to download whichever is missing (`python tools\assets.py` does just that step).

Everything else is in this repo: `vendor/mks5lboot-202/mks5lboot.exe`, the official Rockbox bootloader, and the `syscfgtool` bootloaders in `build/`.

## Run it

Double-click **`run_guide.bat`** (or `python tools\ipod6g_guide.py`). Each run is logged to `logs/`.

1. **Prepare:** copies official Rockbox 4.0 and a dump request to the iPod, then installs the syscfgtool bootloader over DFU.
2. **Dump:** on reboot, the bootloader reads SysCFG and the full NOR to the iPod's disk.
3. **Back up and stage:** the NOR dump and the original SysCFG (`<serial>_<time>_syscfg.bin`) are copied to `originals/` on the PC. The new identity is staged on the iPod with a CRC request.
4. **Flash:** on reboot, the bootloader runs its checks, writes NOR sector 0, verifies it and beeps.
5. **Verify:** the PC checks the log and the read-back.
6. **iTunes restore to 2.0.2 (manual).** The order matters: DFU → let iTunes download what it wants → wait for the iPod to come back → **Shift+Restore** and pick `iPod_35.2.0.2.ipsw`. Shift+Restore from normal mode says "not compatible".
7. **Final:** installs official Rockbox 4.0 (a `.rockbox` of another version is moved aside to `.rockbox.old-<time>`, not deleted), writes `ORIGINAL SYSCFG - DO NOT DELETE/` to the iPod's disk, and installs the Rockbox dual-boot bootloader. Rockbox 4.0 then starts by default; hold MENU for Apple 2.0.2.

You don't press Enter between stages: the guide waits for each result to appear on the iPod's drive and plays a chime on the PC when a step is done. If Rockbox starts without offering its USB drive, the guide tells you to unplug and replug the cable.

Options: `--bootloader syscfgtool` leaves the syscfgtool bootloader installed (it keeps the dump/revert path; the default is the official Rockbox bootloader). `--serial <serial>` skips the serial prompt.

**DFU mode:** hold SELECT + MENU about 12 seconds until the screen stays black. Close iTunes **and** iTunesHelper (Task Manager) before a bootloader install.

**Beeps after a bootloader install (DFU):** two beeps = installed. **One low tone = refused, nothing written.**

**After each syscfgtool step** (identity read, identity write) the iPod shows the result on screen for 5 seconds, green OK or red PROBLEM with the reason, then starts Rockbox. Tones: **three rising beeps = OK**, one long low tone = refused (nothing written), three long low tones = write failed. The iPod's speaker is quiet, so go by the screen and the PC chime.

## Install, switch or remove Rockbox later: `iPod Rockbox Tools/`

A self-contained folder that works on **Windows, macOS (12+) and Linux (x86-64, ARM64)**, with no Python needed. The guide's final step and `tools\install_rockbox.py` copy it onto the iPod, so it travels with the iPod. Run it from there (`Rockbox Tools.bat`, `Rockbox Tools.command`, or `sh rockbox-tools.sh`). It copies itself to the computer's temp folder first, because the iPod's drive disappears in DFU mode. Choices:

1. **Install, Rockbox first** (official bootloader): hold MENU at power-on, or set hold, for Apple.
2. **Install, Apple first** (Rockbox bootloader built from commit `3f9b8fc`, the same source as the syscfgtool bootloader, with the choice inverted by `rockbox-patches/apply_applefirst.py`): hold MENU at power-on, or set hold, for Rockbox. Apple starts before the disk spins up. On an iPod that is *not* re-identified, with a disk over 128 GiB, a normal power-on stops at "OF does not support LBA48" (BUILDING.md).
3. **Remove** (`mks5lboot --bl-uninst ipod6g`): the iPod always starts Apple 2.0.2. Music, identity and `ORIGINAL SYSCFG` are untouched.

**Hardware-tested (Windows, 2026-12-12/13, a re-identified 6G on 2.0.2, run from the iPod):** install Rockbox-first, remove (`--bl-uninst` on 2.0.2), install Apple-first (no button → Apple, MENU → Rockbox, hold → Rockbox, SELECT+PLAY → disk mode, with `boot.log` lines for both Rockbox starts), and switching back to Rockbox-first by re-running without removing. The macOS and Linux scripts and binaries are built and checked (identical DFU images; Linux script run in WSL up to the DFU wait), but not yet run against an iPod.

Logs: `iPod Rockbox Tools/logs/pc.log` (every run; a run's result is added at the next run from the iPod, because the drive is gone during DFU) and `logs/boot.log` (the Apple-first bootloader, each Rockbox start: time, buttons, hold switch, reason).

An iTunes restore erases the iPod's disk, the kit included. Use the repo's copy after a restore. The mks5lboot builds for macOS and Linux come from CI (`.github/workflows/mks5lboot.yml`), and each one makes DFU images byte-identical to the Windows exe's.

`tools\install_rockbox.py` is the full Windows setup: Rockbox 4.0 files, `ORIGINAL SYSCFG`, the kit, then the bootloader (asks Rockbox or Apple first). `tools\remove_rockbox.py` is the Windows remover with a USB check.

## Must-knows

- **Never update to 2.0.4 or 2.0.5.** Stay on 2.0.2.
- **Don't use Rockbox Utility to install the bootloader on a re-identified iPod.** Its installer doesn't know 2.0.2, so it plays one low tone, writes nothing, and the iPod keeps booting Apple's firmware. Use the guide, or run this from DFU mode:
  ```
  vendor\mks5lboot-202\mks5lboot.exe --bl-inst vendor\ipodpatcher\bootloader-ipod6g.ipod
  ```
- **An iTunes restore removes the Rockbox bootloader** (it rewrites NOR). Reinstall it afterwards.
- **Dual-boot:** hold MENU while it boots to get Apple 2.0.2. Otherwise it boots Rockbox.
- Windows gives the 192MB firmware partition a drive letter and offers to format it. **Never format it.**
- NOR can't be cloned between units. The NOR boot and flsh files are encrypted per device, so the iTunes restore stays in the flow.

## Repo layout

- `tools/syscfg6g.py`: SysCFG parse/patch/backup/revert, plus `stage`/`verify` for the bootloader flow. Run `python tools/syscfg6g.py -h`.
- `tools/ipod6g_guide.py`: the guide. `tools/add_rockbox.py`: copies Rockbox and installs the bootloader.
- `rockbox-patches/`: the `syscfgtool` bootloader addition (`apply_hook.py` installs it into a Rockbox checkout). `syscfgvalid.c` holds the pure validation logic and is host-tested.
- `build/`: prebuilt bootloaders. `-real` has the write path. `-dryrun` and `-dryrun-RAM.dfu` contain no write code (run them with `mks5lboot --dfusend` for a read-only NOR dump with nothing installed).
- `vendor/`: `mks5lboot-202` and the official Rockbox 6G bootloader (see `vendor/README.md`).
- `iPod Rockbox Tools/`: the portable install/switch/remove kit (above). `tools/rockbox_kit.py` copies it to an iPod; `tools/install_rockbox.py` / `tools/remove_rockbox.py` are the Windows Python versions.
- `build/bootloader-ipod6g-applefirst.ipod`: the Apple-first bootloader (`rockbox-patches/apply_applefirst.py`).
- `fixtures/`: synthetic, anonymized SysCFG/NOR images for the tests.
- `docs/spec-automation.md`: design, safety contract and the development lab log. `BUILDING.md`: how to rebuild the binaries.

## Tests

```
cd tools && python -m unittest test_syscfg6g        # 19 tests
python rockbox-patches/test/gen_fixtures.py <newdir> # C validator fixtures; build/run per the header of test_syscfgvalid.c
```

## Credits and license

- **Olsro**: the manual method, the SysCFG Editor and its 7G preset values, and the Rockbox build with flash tools.
- **The Rockbox project**: the bootloader, `mks5lboot` and the dual-boot installer.

GPLv2 (see `LICENSE`), the same as Rockbox, which the bootloader patches and binaries derive from. Not affiliated with Apple.
