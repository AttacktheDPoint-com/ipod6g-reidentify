"""Put the Rockbox bootloader (back) on an iPod Classic 6G running Apple firmware 2.0.2.

  python tools\\install_rockbox.py                      # full Windows setup (also copies "iPod Rockbox Tools" to the iPod)
  python tools\\install_rockbox.py --serial AB1234CD9ZU  # skip the serial question
  python tools\\install_rockbox.py --skip-copy           # bootloader only, leave the iPod's disk alone
  python tools\\install_rockbox.py --default apple       # don't ask which firmware starts by default

Which firmware starts when the iPod is switched on (asked if --default is not given):
  rockbox : Rockbox starts; hold MENU at power-on, or set the hold switch, for the Apple firmware.
            (the official Rockbox bootloader)
  apple   : the Apple firmware starts; hold MENU at power-on, or set the hold switch, for Rockbox.
            (Rockbox 3f9b8fc bootloader with that choice inverted: rockbox-patches/apply_applefirst.py)

Use it when the iPod boots straight into the Apple firmware, e.g. after an iTunes restore (a restore
always removes the Rockbox bootloader). The stock Rockbox installer refuses firmware 2.0.2; this uses
the rebuilt mks5lboot in vendor/ that knows it.

1. Copies (or checks) official Rockbox 4.0 in .rockbox/ on the iPod's disk, and puts the iPod's
   original identity file back in "ORIGINAL SYSCFG - DO NOT DELETE" if a backup of it is on this PC.
2. Installs the bootloader over DFU (in the chip's ROM: a failed send leaves the iPod unchanged).
3. Watches USB until Rockbox starts.
"""
import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import add_rockbox  # noqa: E402
import assets  # noqa: E402
import backup_mirror  # noqa: E402
import syscfg6g  # noqa: E402
import ipod6g_guide as g  # noqa: E402
import rockbox_kit  # noqa: E402

ROCKBOX_STATES = ("rockbox", "rockbox-nodrive")


# The iPod in DFU / WTF mode (seen in Windows' USB history as PID_1223 / PID_1247, serial 87020000000001).
# classify_usb() would call that serial "rockbox", so a poll right after a DFU send could pass falsely.
DFU_PIDS = ("&PID_1223", "&PID_1247")


def ipod_state(ids: str = None) -> str:
    """classify_usb() of the iPod's USB ids, ignoring the DFU/WTF device."""
    ids = g.usb_identity() if ids is None else ids
    return g.classify_usb("\n".join(i for i in ids.split() if not any(p in i.upper() for p in DFU_PIDS)))


def wait_usb(want, timeout=120, state=None, poll=2.0) -> str:
    """Poll the iPod's USB identity until it is one of `want`; returns the last state seen."""
    state = state or ipod_state
    t0, s = time.time(), ""
    while True:
        s = state()
        if s in want or time.time() - t0 >= timeout:
            return s
        time.sleep(poll)


def put_back_original(drive: Path, serial_hint: str = None):
    """Original-identity folder on the iPod: keep it if present, else write it from this PC's backup."""
    existing = drive / add_rockbox.ORIG_DIR / "syscfg"
    if existing.is_file():
        try:
            ok = syscfg6g.is_original(syscfg6g.load(existing))
        except (ValueError, OSError):
            ok = False
        if ok:
            g.recover_from_ipod(drive)  # the iPod's own copy into originals/ if this PC lacks it
            g.say(f"'{add_rockbox.ORIG_DIR}' is already on the iPod; left as it is.")
        else:
            g.say(f"WARNING: {existing} is not a readable original identity. It is left as it is (not "
                  "overwritten); keep your PC backups (originals/). Rockbox still installs.")
        return
    if not serial_hint and not g.backed_up_serials():
        g.say(f"No original-identity backup on this PC, so '{add_rockbox.ORIG_DIR}' is not written. "
              "Rockbox still installs.")
        return
    g.say("If you don't know this iPod's serial, type q at the question: only this folder is skipped, "
          "Rockbox still installs.")
    try:
        serial = g.find_serial(serial_hint)
    except SystemExit:  # 'q' at the serial question
        g.say(f"Skipped '{add_rockbox.ORIG_DIR}'. Rockbox still installs.")
        return
    try:
        add_rockbox.write_original(drive, serial)
    except SystemExit as e:  # e.g. a differing file already there: never overwritten
        g.say(f"WARNING: '{add_rockbox.ORIG_DIR}' not written ({e}). Rockbox still installs.")


# --default -> bootloader image. Apple-first is kept out of add_rockbox.BOOTLOADERS on purpose: the guide's
# final stage expects Rockbox to start after the install, which an Apple-first bootloader never does.
DEFAULTS = {"rockbox": add_rockbox.BOOTLOADERS["official"],
            "apple": add_rockbox.PROJ / "build" / "bootloader-ipod6g-applefirst.ipod"}


def ask_default(ask=input) -> str:
    """Which firmware starts at power-on: 'rockbox' or 'apple'."""
    g.box("Which firmware should start when you switch the iPod on?",
          "1 = Rockbox. Hold MENU while switching on (or set the hold switch) for the Apple firmware.\n"
          "2 = Apple firmware. Hold MENU while switching on (or set the hold switch) for Rockbox.\n"
          "You can change this later by running this installer again.")
    while True:
        answer = ask("Start which by default? 1 = Rockbox, 2 = Apple [1]: ").strip().lower()
        if answer in ("", "1", "r", "rockbox"):
            return "rockbox"
        if answer in ("2", "a", "apple"):
            return "apple"
        g.say("Type 1 or 2.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--default", choices=sorted(DEFAULTS),
                    help="firmware that starts at power-on (asked if omitted)")
    ap.add_argument("--serial", help="this iPod's serial (back case or Settings > About); asked if needed")
    ap.add_argument("--skip-copy", action="store_true",
                    help="only install the bootloader; don't touch the iPod's disk")
    a = ap.parse_args()
    g.say(f"Install Rockbox bootloader. Log: {g.LOG}")
    default = a.default or ask_default()
    bl = DEFAULTS[default]
    for f in (add_rockbox.MKS5L, bl):
        if not f.exists():
            sys.exit(f"missing {f}")

    if not a.skip_copy:
        if not g.backed_up_serials():  # fresh copy of the tool: refill originals/ from this PC's copies
            backup_mirror.recover(syscfg6g.ORIGINALS, log=g.say)
        assets.ensure("rockbox")
        g.box("Connect the iPod as a drive",
              "Rockbox's files go on the iPod's disk first.",
              ["Plug the iPod in by USB.",
               "If no iPod drive appears in Windows: in iTunes tick 'Enable disk use' (Summary page) and "
               "Apply. Or use disk mode: hold MENU + SELECT until the Apple logo, then at once hold "
               "SELECT + PLAY until 'Disk Mode' shows."])
        drive = g.wait_drive("for Rockbox's files")
        put_back_original(drive, a.serial)
        add_rockbox.ensure_rockbox(drive)
        try:
            rockbox_kit.copy_kit(drive, log=g.say)
        except OSError as e:
            g.say(f"WARNING: couldn't copy 'iPod Rockbox Tools' to the iPod ({e}). Rockbox still installs.")

    g.install_bootloader(bl, f"{default} starts by default")
    if default == "apple":
        # It reboots into the Apple firmware either way, so prove the bootloader by asking for Rockbox.
        g.box("Check Rockbox starts when asked",
              "The iPod now restarts into the Apple firmware. Start Rockbox once to prove it is installed.",
              ["Wait for the Apple menu.",
               "Hold MENU + SELECT until the screen goes off (about 6 seconds).",
               "Let go, then at once hold MENU alone until the Rockbox logo shows."])
    g.say("Waiting for Rockbox to start...")
    s = wait_usb(ROCKBOX_STATES, timeout=180 if default == "apple" else 120)
    if s in ROCKBOX_STATES:
        g.chime()
        steps = (["The Apple firmware starts by default from now on.",
                  "Hold MENU while switching on, or set the hold switch, to start Rockbox."]
                 if default == "apple" else
                 ["Rockbox starts by default from now on.",
                  "Hold MENU while switching on, or set the hold switch, to start the Apple firmware."])
        g.box("DONE: Rockbox installed", "", steps +
              ["Do NOT update the Apple firmware to 2.0.4 in iTunes.",
               "To change the default or take Rockbox off: run 'iPod Rockbox Tools' on the iPod (Windows, Mac, Linux)."])
        if s == "rockbox-nodrive":
            g.say(g.NODRIVE_HINT)
        return
    g.say(f"Rockbox not seen on USB within 2 minutes (USB state: {s}).")
    if g.ask_yes("Is the iPod showing Rockbox (the Rockbox logo or its main menu)?"):
        g.say("Rockbox installed.")
    else:
        sys.exit("Rockbox did not start. Run this again; if it keeps failing, check the log above.")


if __name__ == "__main__":
    main()
