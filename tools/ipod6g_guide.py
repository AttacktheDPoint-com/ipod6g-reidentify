"""Guided iPod Classic 6G re-identify: original -> 2.0.2-compatible, with Rockbox re-added.

  python tools\\ipod6g_guide.py                 # detect where this iPod is and continue
  python tools\\ipod6g_guide.py --bootloader syscfgtool   # final Rockbox bootloader choice

Run it, follow the boxes. It can be stopped and re-run at any point: it works out
the current stage from the files on the iPod and from its USB identity.
Every NOR write is done by the syscfgtool bootloader, which re-checks everything
itself (docs/spec-automation.md). A log of each run goes to logs/.
"""
import argparse
import datetime
import subprocess
import sys
import textwrap
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import syscfg6g  # noqa: E402
import add_rockbox  # noqa: E402
import assets  # noqa: E402
import usb_history  # noqa: E402
import backup_mirror  # noqa: E402
import rockbox_kit  # noqa: E402

PROJ = HERE.parent
TOOL_BL = add_rockbox.BOOTLOADERS["syscfgtool"]
IPSW = assets.path("ipsw")
LOG = PROJ / "logs" / f"guide-{datetime.datetime.now():%Y%m%d-%H%M%S}.log"
WIDTH = 72
DONE_MARK = "INSTALL-COMPLETE.txt"  # written only after a confirmed final bootloader install


# ---------------------------------------------------------------- output

def log(msg: str):
    LOG.parent.mkdir(exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"{datetime.datetime.now():%H:%M:%S} {msg}\n")


def say(msg: str):
    print(msg)
    log(msg)


def box(title: str, what: str = "", you_do=(), listen: str = ""):
    inner = WIDTH - 4
    lines = []
    for para in what.split("\n") if what else []:
        lines += textwrap.wrap(para, inner) or [""]
    if you_do:
        lines += ["", "YOU DO:"]
        for i, step in enumerate(you_do, 1):
            wrapped = textwrap.wrap(step, inner - 4)
            lines += [f" {i}. {wrapped[0]}"] + [f"    {w}" for w in wrapped[1:]]
    if listen:
        lines += [""] + textwrap.wrap(f"LISTEN FOR: {listen}", inner)
    bar = "+" + "-" * (WIDTH - 2) + "+"
    out = ["", bar, f"| {title[:inner]:<{inner}} |", bar] + [f"| {l:<{inner}} |" for l in lines] + [bar]
    print("\n".join(out))
    log(f"BOX {title}")


def ask_enter(prompt="Press Enter when done (Ctrl+C to stop)... "):
    input(prompt)


def ask_yes(prompt: str) -> bool:
    return input(f"{prompt} [y/N] ").strip().lower() in ("y", "yes")


# ---------------------------------------------------------------- device state

def usb_identity() -> str:
    """Apple iPod USB instance ids (normal mode). The serial part contains the FwId."""
    # PID_120x-126x = iPods (not iPhone / iPod touch, 129x)
    return add_rockbox.ps("Get-PnpDevice -PresentOnly | ? InstanceId -match 'VID_05AC&PID_12[0-6][0-9A-F]\\\\' "
                          "| % { $_.InstanceId }")


def classify_usb(ids: str, patched=None) -> str:
    """What the iPod's USB identity says about it.

    apple-patched  : Apple firmware, serial 000A2700 + the old preset FwId word (flashed before 2026-11-30)
    apple-known    : Apple firmware, FwId of a unit we hold a 9ZU/9ZS backup for. The patch keeps FwId, so
                     this is patched OR reverted: detect() asks, never assumes "finish".
    apple-original : Apple firmware, any other FwId. May be a patched unit flashed elsewhere: harmless,
                     "prepare" dumps NOR and detect() then sees the 7G serial (never re-patches).
    rockbox        : Rockbox running with its USB drive offered (serial like 1ABCDEF01)
    rockbox-nodrive: Rockbox running without the drive (serial starts with 3; seen with no storage interface)
    no-serial      : the device sent no serial; Windows made one up (contains '&'). Seen on the first boot
                     after an iTunes restore, so it says nothing about the identity.
    none           : no iPod on USB
    """
    serials = [i.rsplit("\\", 1)[-1].upper() for i in ids.split() if i.strip()]
    if not serials:
        return "none"
    for s in serials:
        if s.startswith("000A2700") and len(s) == 16:
            if s[8:] == syscfg6g.PRESET_FWID_WORD:
                return "apple-patched"
            patched = syscfg6g.patched_fwids() if patched is None else patched
            # Own FwId is kept by the patch, so a known FwId may be the unit AFTER a revert: ambiguous.
            return "apple-known" if s[8:] in patched else "apple-original"
    if any("&" in s for s in serials):
        return "no-serial"
    return "rockbox-nodrive" if all(s.startswith("3") for s in serials) else "rockbox"


def usb_state() -> str:
    return classify_usb(usb_identity())


def chime():
    """PC sound for 'this step finished', so the user hears it even if the iPod's own beeps are quiet."""
    try:
        import winsound
        for f, ms in ((660, 150), (880, 150), (1320, 300)):
            winsound.Beep(f, ms)
    except Exception:  # no sound device: the DONE box is still printed
        print("\a", end="")


NODRIVE_HINT = ("Rockbox is running but connected as a USB keypad (HID), not as a drive. On the iPod: "
                "Settings > General Settings > System > USB HID > No, then unplug the USB cable and plug it "
                "back in. (The tool turns HID off in Rockbox's config.cfg, so this should only happen on a "
                "Rockbox it didn't install.)")


def wait_drive(what: str, timeout=600, ready=None) -> Path:
    """Wait for exactly one iPod drive; with ready(drive), also wait until that returns True."""
    say(f"Waiting for the iPod drive to appear ({what})...")
    t0 = time.time()
    nodrive_since, hinted = None, False
    while time.time() - t0 < timeout:
        drive, letters = add_rockbox.find_ipod_volume()
        if drive:
            time.sleep(2)  # let Windows finish mounting
            if ready is None or ready(drive):
                say(f"iPod drive: {drive}")
                return drive
        elif len(letters) > 1:
            sys.exit(f"more than one iPod volume mounted ({letters}); connect only one iPod")
        else:
            if usb_state() == "rockbox-nodrive":
                nodrive_since = nodrive_since or time.time()
                if not hinted and time.time() - nodrive_since > 20:
                    say(NODRIVE_HINT)
                    chime()
                    hinted = True
            else:
                nodrive_since = None
        time.sleep(2)
    sys.exit(f"timed out after {timeout // 60} min waiting for the iPod drive ({what}). "
             "Re-run the tool; it picks up where it stopped.")


def install_bootloader(path: Path, why: str):
    box(f"Install bootloader over DFU ({why})",
        "The bootloader goes into the iPod's NOR flash over DFU. DFU is in the chip's ROM, "
        "so this step cannot brick the iPod; a failed send leaves it unchanged.",
        ["Safely eject the iPod in Windows (wait for 'safe to remove').",
         "Keep it plugged in to USB.",
         "Close iTunes AND iTunesHelper (Task Manager) if they are running.",
         "Hold SELECT + MENU about 12 seconds until the screen stays black (DFU)."],
        "a double beep = installed (then it reboots by itself). A single low tone = failed, nothing changed. "
        "The beeps are short and quiet; the tool also checks the result itself.")
    running = add_rockbox.itunes_running()
    if running:
        say(f"WARNING: still running: {', '.join(running)}. Close them now.")
    say("Waiting for DFU...")
    if not add_rockbox.wait_dfu(timeout=300):
        sys.exit("no DFU device within 5 minutes; re-run this tool to try again")
    r = subprocess.run([str(add_rockbox.MKS5L), "--bl-inst", str(path)], capture_output=True, text=True)
    out = (r.stdout + r.stderr).strip()
    log(out)
    if r.returncode != 0 or "sent successfully" not in out:
        sys.exit(f"bootloader send FAILED (exit {r.returncode}):\n{out[-400:]}")
    say(f"Bootloader sent ({path.name}).")


USB_NOTE = ("The iPod shows the result on its screen for a few seconds (with beeps), then boots Rockbox, "
            "which shows up as a drive on the PC by itself. This window waits for that and chimes when "
            "the step is done; you don't need to press anything.")

TOOL_OK, TOOL_REFUSED, TOOL_FAILED = ("three rising beeps + 'OK' on screen = done",
                                      "one long low tone = refused, nothing written",
                                      "three long low tones = write failed (read the screen)")


def done_box(title: str, what: str):
    chime()
    box(f"DONE: {title}", what)


# ---------------------------------------------------------------- stages

def stage_prepare(drive: Path):
    """Fresh iPod (original identity): put Rockbox + dump trigger on the disk, install syscfgtool."""
    box("STAGE 1 of 6: Prepare the iPod",
        "This iPod still has its original identity. The tool copies Rockbox onto the disk (needed "
        "so it can boot after each step) and asks the bootloader to read the iPod's identity (SysCFG) "
        "from NOR on the next boot. Nothing is written to NOR in this stage.")
    add_rockbox.ensure_rockbox(drive)
    d = drive / "syscfgtool"
    d.mkdir(exist_ok=True)
    if not (d / "dump.req").exists():
        syscfg6g.write_new(d / "dump.req", b"")
    say("Dump requested.")
    install_bootloader(TOOL_BL, "syscfgtool")
    box("STAGE 2 of 6: iPod reads its identity",
        "After the install the iPod reboots, reads NOR and saves it to the disk.\n" + USB_NOTE,
        ["Nothing: just wait (about a minute)."],
        f"{TOOL_OK}.")
    wait_drive("identity read", ready=lambda dr: (dr / "syscfgtool" / "nor.bin").exists())
    done_box("identity read", "The iPod's NOR (with its SysCFG) is on its disk. Continuing.")


def stage_stage(drive: Path):
    d = drive / "syscfgtool"
    cur = syscfg6g.load(d / "nor.bin")
    box("STAGE 3 of 6: Back up and prepare the new identity",
        f"NOR was read. Current identity: {cur.serial} ({(cur.model() or ('unknown',))[0]}). "
        "The tool backs up the full NOR dump to originals/ on this PC, then writes the new identity "
        "and a checksummed request to the iPod. The bootloader will refuse it if anything doesn't match.")
    if not ask_yes("Back up and stage the 2.0.2-compatible identity now?"):
        sys.exit("stopped by you; nothing written")
    syscfg6g.stage(drive)
    box("STAGE 4 of 6: Flash the new identity",
        "On the next boot the bootloader checks power, checks the request against NOR, writes the "
        "identity, reads it back to verify, and saves the result.\n" + USB_NOTE,
        ["Safely eject the iPod in Windows.",
         "Keep it on USB power (it refuses to flash without external power).",
         "Reboot it: hold SELECT + MENU until the Apple logo / screen goes off, then let go.",
         "Then just wait: this window chimes when the result is back on the PC."],
        f"{TOOL_OK} (written and verified). {TOOL_REFUSED} (flash.log says why). {TOOL_FAILED}.")
    wait_flash_result()


def wait_flash_result():
    wait_drive("flash result", timeout=1200,
               ready=lambda dr: (dr / "syscfgtool" / "flash.done").exists()
               and (dr / "syscfgtool" / "nor-after.bin").exists())
    done_box("flash finished", "The bootloader's result is back on the PC. Checking it now.")


def stage_verify(drive: Path) -> bool:
    box("STAGE 5 of 6: Check the result",
        "Reading the bootloader's log and its fresh NOR read-back.")
    ok = syscfg6g.verify(drive)
    if ok:
        return True
    if refused_unchanged(drive / "syscfgtool"):
        box("REFUSED: nothing was written",
            "The bootloader refused the flash and NOR is unchanged (flash.log above says why; 'REFUSE power' "
            "means: plug into USB/charger and let the battery charge a while). Your NOR backup is in originals/.")
        if ask_yes("Fix the cause, then move this attempt's files aside and stage the flash again?"):
            retire_attempt(drive / "syscfgtool")
            return True  # main loop re-detects: stage
        return False
    box("NOT VERIFIED", "The flash did not complete normally. NOR backups are in originals/. "
        "Read the flash.log lines above and keep this window's log. Do not continue to the iTunes restore.")
    return False


def refused_unchanged(d: Path) -> bool:
    """Last flash attempt was a REFUSE and the NOR read-back equals the pre-flash dump."""
    log_p, nor, after = d / "flash.log", d / "nor.bin", d / "nor-after.bin"
    if not (log_p.exists() and nor.exists() and after.exists()):
        return False
    results = [l.split(" ", 1)[0] for l in log_p.read_text(errors="replace").splitlines()
               if l.split(" ", 1)[0] in ("WRITTEN", "NOOP", "REFUSE", "FAILED", "DRYRUN")]
    return bool(results) and results[-1] == "REFUSE" and nor.read_bytes() == after.read_bytes()


def retire_attempt(d: Path):
    """Rename a refused attempt's result files (never delete), so detect() goes back to 'stage'."""
    stamp = f"{datetime.datetime.now():%Y%m%d-%H%M%S}"
    for name in ("flash.done", "nor-after.bin", "flash.log"):
        p = d / name
        if p.exists():
            p.rename(d / f"{name}.refused-{stamp}")
    say(f"Previous attempt's files renamed *.refused-{stamp}")


def stage_itunes():
    assets.ensure("ipsw")
    box("STAGE 6 of 6: iTunes restore to 2.0.2",
        "The iPod now has its new identity, but still runs its old firmware. iTunes installs 2.0.2. "
        "Do it in exactly this order, or iTunes says 'firmware file not compatible'.\n"
        "The restore wipes the iPod's disk, including the tool's working files in syscfgtool/. That is "
        "expected: your original identity is already backed up on this PC (originals/, plus "
        "Documents\\ipod6g-backups and your Dropbox/OneDrive if you have them), and the last step puts a "
        "copy back on the iPod.",
        ["Open iTunes (12.10.11.2). Eject the iPod in iTunes, keep it plugged in.",
         "Put it in DFU: hold SELECT + MENU about 12 seconds, through the reboot, until the screen stays black.",
         "iTunes offers to download a restore image: ACCEPT. Do not Shift+Restore yet.",
         "Wait until the iPod disappears and comes back in iTunes.",
         f"NOW hold Shift and click Restore, pick {IPSW.name}.",
         "Wait for the restore to finish and the iPod to reboot to the Apple menu.",
         "In iTunes, tick 'Enable disk use' (Summary page) and Apply, so Windows sees the drive."],
        "nothing special; iTunes shows progress. The Rockbox bootloader is removed by this restore.")
    ask_enter("Press Enter when the restore has finished and the iPod shows as a drive... ")


def backed_up_serials(dest_dir: Path = None) -> list:
    """Serials of the original-identity backups in originals/ (hints for the serial prompt)."""
    dest_dir = dest_dir or syscfg6g.ORIGINALS
    out = set()
    for p in sorted(dest_dir.iterdir()) if dest_dir.is_dir() else ():
        try:
            c = syscfg6g.load(p)
        except (ValueError, OSError):
            continue
        if syscfg6g.is_original(c):
            out.add(c.serial)
    return sorted(out)


def usb_fwid(ids: str) -> str:
    """FwId middle word from the iPod's USB serial (000A2700 + word, Apple firmware), or '' when
    there is none or more than one iPod reports one (never guess which unit is which)."""
    words = {sn[8:] for sn in (i.rsplit("\\", 1)[-1].upper() for i in ids.split())
             if sn.startswith("000A2700") and len(sn) == 16}
    return words.pop() if len(words) == 1 else ""


def serial_from_backups(fwid: str, dest_dir: Path = None) -> str:
    """Original serial of the one backup whose FwId matches the connected iPod; '' if none or ambiguous.
    The patch keeps each unit's own FwId, so this identifies the unit without typing. Units flashed
    before 2026-11-30 share the preset FwId: never matched here, they get the question."""
    if not fwid or fwid == syscfg6g.PRESET_FWID_WORD:
        return ""
    dest_dir = dest_dir or syscfg6g.ORIGINALS
    found = set()
    for p in sorted(dest_dir.iterdir()) if dest_dir.is_dir() else ():
        try:
            c = syscfg6g.load(p)
        except (ValueError, OSError):
            continue
        if syscfg6g.is_original(c) and c.words("FwId", 3)[1].upper() == fwid:
            found.add(c.serial)
    return found.pop() if len(found) == 1 else ""


def recover_from_ipod(drive: Path):
    """The iPod's own 'ORIGINAL SYSCFG' copy (from an earlier run) back into originals/ if it isn't there."""
    p = drive / add_rockbox.ORIG_DIR / "syscfg"
    try:
        if not p.is_file():
            return
        c = syscfg6g.load(p)
        if not syscfg6g.is_original(c):
            return
        data = bytes(c.data)
        dest = syscfg6g.ORIGINALS
        dest.mkdir(exist_ok=True)
        for f in dest.iterdir():
            if f.is_file() and f.name.startswith(c.serial[:-3]) and f.read_bytes()[:len(data)] == data:
                return  # already have it (as syscfg.bin or the start of a NOR dump)
        out = syscfg6g._backup_bytes(data, f"{c.serial}_{datetime.datetime.now():%Y%m%d-%H%M%S}_ipod-disk_syscfg.bin")
        say(f"Copied the iPod's own original-identity file into originals/ ({out.name}).")
    except (ValueError, OSError) as e:
        say(f"WARNING: couldn't read {p}: {e}")


def backed_up_fwids(dest_dir: Path = None) -> set:
    """FwId middle words of every backup in originals/ (original or re-identified)."""
    dest_dir = dest_dir or syscfg6g.ORIGINALS
    out = set()
    for p in sorted(dest_dir.iterdir()) if dest_dir.is_dir() else ():
        try:
            out.add(syscfg6g.load(p).words("FwId", 3)[1].upper())
        except (ValueError, OSError):
            continue
    return out


def recover_if_unknown(ids: str = None) -> bool:
    """Called when the iPod looks fresh: if no re-identified (9ZU/9ZS) backup here has its FwId, fetch the
    copies kept elsewhere on this PC. Without that backup a changed iPod (own FwId kept) looks fresh and
    the guide would start over at stage 1. True if anything was recovered."""
    try:
        fw = usb_fwid(usb_identity() if ids is None else ids)
        if fw and fw not in syscfg6g.patched_fwids():
            return backup_mirror.recover(syscfg6g.ORIGINALS, log=say) > 0
    except Exception as e:
        say(f"WARNING: backup check failed ({e})")
    return False


def find_serial(hint: str = None) -> str:
    """--serial, else the serial worked out from the iPod's USB FwId and the backups, else ask."""
    if not hint:
        auto = ""
        try:
            ids = usb_identity()
            if not usb_fwid(ids) and len({i for i in ids.split() if "\\000A2700" in i.upper()}) > 1:
                say("More than one iPod is connected, so the tool can't tell which one this is.")
            else:
                auto = serial_from_backups(usb_fwid(ids))
                if not auto and backup_mirror.recover(syscfg6g.ORIGINALS, log=say):
                    auto = serial_from_backups(usb_fwid(ids))  # its backup was elsewhere on this PC
        except Exception as e:
            say(f"Couldn't work out the serial automatically ({e}).")
        if auto:
            say(f"This iPod is {auto}: its Firmware ID matches the backup of that serial on this PC. "
                f"(Settings > About now shows {auto[:-3]} followed by 9ZU or 9ZS.)")
            return auto
    return ask_serial(hint)


def ask_serial(hint: str = None, ask=input) -> str:
    """Ask until the serial matches an original backup on this PC. Never exits on bad input; 'q' stops."""
    serial = (hint or "").strip().upper()
    while True:
        if serial:
            try:
                syscfg6g.find_backup(serial)
                return serial
            except ValueError:
                say(f"'{serial}' doesn't look like an iPod serial: it should be 8 to 12 letters and digits (11 or 12 on the back case).")
            except FileNotFoundError:
                say(f"No backup of the original identity for '{serial}' is in {syscfg6g.ORIGINALS}.")
            except OSError as e:
                say(f"Couldn't read the backups in {syscfg6g.ORIGINALS}: {e}")
        known = backed_up_serials()
        if known:
            say("Backups on this PC are for: " + ", ".join(known) +
                ". The serial on the back case and the one in Settings > About (ends in 9ZU, or 9ZS on a "
                "white iPod, after the change) both work.")
        else:
            say(f"No original-identity backups found in {syscfg6g.ORIGINALS}. If they are in "
                "Documents\\ipod6g-backups or Dropbox/OneDrive, copy them into originals/ and try again.")
        answer = ask("This iPod's serial (Settings > About, or the back case; q to stop): ").strip().upper()
        if answer == "Q":
            sys.exit("Stopped at the serial question. Re-run any time; it picks up where you left off.")
        if not answer:
            say("No serial entered. It's needed to copy this iPod's original identity onto its disk.")
        serial = answer


def stage_finish(drive: Path, serial_hint: str, bootloader: str):
    box("FINAL: Install official Rockbox 4.0 and the original identity file",
        "Copies official Rockbox 4.0 and a folder 'ORIGINAL SYSCFG - DO NOT DELETE' (this iPod's original "
        "identity plus a README: do not update to 2.0.4, do not lose this file). Then installs the "
        f"{bootloader} Rockbox bootloader over DFU, so Rockbox 4.0 starts by default.")
    recover_from_ipod(drive)
    serial = find_serial(serial_hint)
    add_rockbox.write_original(drive, serial)
    leftover = drive / "syscfgtool"
    if leftover.exists():  # from an earlier run; the restore normally wipes it
        old = drive / f"syscfgtool.old-{datetime.datetime.now():%Y%m%d-%H%M%S}"
        leftover.rename(old)
        say(f"Moved a leftover {leftover.name} folder aside -> {old.name}")
    add_rockbox.ensure_rockbox(drive)
    try:  # install/switch/remove tools that travel with the iPod (Windows, Mac, Linux)
        rockbox_kit.copy_kit(drive, log=say)
    except OSError as e:
        say(f"WARNING: couldn't copy 'iPod Rockbox Tools' to the iPod ({e}); not needed for this step.")
    install_bootloader(add_rockbox.BOOTLOADERS[bootloader], f"{bootloader}, final")
    box("Check it booted",
        "After the beeps the iPod reboots by itself into Rockbox 4.0 (the Rockbox logo, then its main menu).")
    if not ask_yes("Is the iPod showing Rockbox?"):
        sys.exit("Not marked done. Re-run this tool to retry the bootloader install.")
    box("Mark complete", "", ["Plug the iPod back in so its drive appears (Rockbox USB)."])
    drive = wait_drive("to record completion")
    syscfg6g.write_new(drive / add_rockbox.ORIG_DIR / DONE_MARK,
                       f"bootloader {bootloader} installed {datetime.datetime.now():%Y-%m-%d %H:%M}\n".encode())
    chime()
    box("DONE",
        "This iPod now has a 7th-gen identity, Apple firmware 2.0.2, official Rockbox 4.0 (starts by "
        "default) and its original SysCFG on the disk.\nHold MENU at power-on for the Apple firmware.",
        ["Do NOT update it to 2.0.4 in iTunes.",
         "Keep originals/ on this PC; it is the only off-device copy of the original identity."])


# ---------------------------------------------------------------- driver

def detect(drive: Path, usb=None):
    """usb: a classify_usb() result; read from the device (re-polled briefly if unclear) when None."""
    d = drive / "syscfgtool"
    if (drive / add_rockbox.ORIG_DIR / DONE_MARK).exists():
        return "done"
    progress = d.exists() and any((d / f).exists() for f in ("nor.bin", "flash.req", "flash.done"))
    if not progress:
        if usb is None:
            usb = usb_state()
            for _ in range(10):  # the first boot after a restore can enumerate without a serial for a while
                if usb not in ("no-serial", "none"):
                    break
                time.sleep(2)
                usb = usb_state()
        if usb == "apple-patched":
            return "finish"  # identity changed and Apple firmware running: restored (any syscfgtool/ is a leftover)
        if usb == "apple-original" and not d.exists() and recover_if_unknown():
            usb = usb_state()  # its backups were elsewhere on this PC: look again before preparing
        if usb == "apple-original" and not d.exists():
            return "prepare"
        if not d.exists():
            return "ask_identity"  # never guess "fresh iPod" from an unreadable identity
    if (d / "flash.req").exists():
        return "await_flash"
    if (d / "flash.done").exists() and (d / "nor-after.bin").exists():
        nor, after = d / "nor.bin", d / "nor-after.bin"
        if nor.exists() and nor.read_bytes() == after.read_bytes() and not syscfg6g.is_original(syscfg6g.load(nor)):
            return "itunes"
        return "verify"
    if (d / "nor.bin").exists():
        try:
            original = syscfg6g.is_original(syscfg6g.load(d / "nor.bin"))
        except (ValueError, OSError):
            original = True  # let stage_stage report the problem
        if not original:  # NOR already holds the new identity (e.g. a later dump): don't re-patch
            usb = usb or usb_state()
            return "finish" if usb == "apple-patched" else "ask_identity"
        return "stage"
    return "await_dump"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bootloader", choices=sorted(add_rockbox.BOOTLOADERS), default="official",
                    help="Rockbox bootloader to leave installed at the end (default: official)")
    ap.add_argument("--serial", help="this iPod's serial, used at the final step (asked if omitted)")
    a = ap.parse_args()
    for f in (add_rockbox.MKS5L, TOOL_BL, add_rockbox.BOOTLOADERS[a.bootloader]):
        if not f.exists():
            sys.exit(f"missing {f}")
    say(f"iPod 6G guide. Log: {LOG}")
    if not backed_up_serials():  # fresh copy of the tool: refill originals/ from the copies on this PC
        backup_mirror.recover(syscfg6g.ORIGINALS, log=say)
    assets.ensure("rockbox")                 # official Rockbox 4.0: needed from stage 1
    assets.ensure("ipsw", required=False)    # firmware 2.0.2: offered now, asked again at stage 6
    box("START",
        "Connect ONE iPod by USB. It should show up as a drive (Rockbox running, or iTunes disk mode).",
        ["Plug the iPod in and wait for its drive to appear."])

    while True:
        drive = wait_drive("connect the iPod")
        try:  # Windows' USB history holds each iPod's original FwId: keep a copy (reconstruct6g.py)
            say(f"USB history saved: {usb_history.snapshot(syscfg6g.ORIGINALS).name}")
        except Exception as e:
            say(f"WARNING: USB history snapshot failed: {e}")
        state = detect(drive)
        say(f"Detected stage: {state}")
        if state == "prepare":
            stage_prepare(drive)
        elif state == "await_dump":
            box("Waiting for the dump",
                "A dump was requested but no nor.bin yet: the syscfgtool bootloader has not run.",
                ["If you just installed it: let it reboot and wait for Rockbox.",
                 "Otherwise the bootloader may be missing; the tool will reinstall it now."])
            req = drive / "syscfgtool" / "dump.req"
            if not req.exists():  # interrupted prepare: dir exists but the request was never written
                syscfg6g.write_new(req, b"")
                say("dump.req was missing; recreated.")
            if ask_yes("Reinstall the syscfgtool bootloader now?"):
                install_bootloader(TOOL_BL, "syscfgtool")
            wait_drive("identity read", ready=lambda dr: (dr / "syscfgtool" / "nor.bin").exists())
            done_box("identity read", "The iPod's NOR (with its SysCFG) is on its disk. Continuing.")
        elif state == "stage":
            stage_stage(drive)
        elif state == "await_flash":
            box("Waiting for the flash",
                "A flash request is staged but has not run yet.",
                ["Safely eject, keep on USB power, reboot (hold SELECT+MENU until the screen goes off).",
                 "Then just wait: this window chimes when the result is back on the PC."],
                f"{TOOL_OK}. {TOOL_REFUSED}. {TOOL_FAILED}.")
            wait_flash_result()
        elif state == "verify":
            if not stage_verify(drive):
                return
            continue
        elif state == "itunes":
            stage_itunes()
        elif state == "finish":
            stage_finish(drive, a.serial, a.bootloader)
            return
        elif state == "ask_identity":
            box("Which state is this iPod in?",
                "The iPod's USB identity doesn't say whether it has been changed (normal for its first "
                "start after an iTunes restore, or while Rockbox is running), so the tool asks instead "
                "of guessing.")
            if ask_yes("Has this iPod ALREADY been changed and restored to 2.0.2?"):
                stage_finish(drive, a.serial, a.bootloader)
                return
            if ask_yes("Is it a fresh iPod with its ORIGINAL identity, to start from the beginning?"):
                stage_prepare(drive)
            else:
                return
        elif state == "done":
            box("Already done", "This iPod already has Rockbox and its original SysCFG folder.")
            return


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nStopped. Re-run any time; it picks up where you left off.")
    except (ValueError, OSError) as e:
        log(f"ERROR {e}")
        sys.exit(f"error: {e}")
