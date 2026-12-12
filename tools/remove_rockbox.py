"""Take the Rockbox bootloader off an iPod Classic 6G, so it always starts the Apple firmware.

  python tools\\remove_rockbox.py          # Windows; "iPod Rockbox Tools" option 3 does the same anywhere
  python tools\\remove_rockbox.py --yes    # don't ask for confirmation

Works for either start-up choice (Rockbox first or Apple first). Over DFU (in the chip's ROM: a
failed send leaves the iPod unchanged), mks5lboot --bl-uninst puts the Apple boot code back in
the iPod's NOR flash, the same thing an iTunes restore does, but without erasing the disk.

Not touched: your music, the Apple firmware (2.0.2 stays), the iPod's identity, and the
"ORIGINAL SYSCFG - DO NOT DELETE" folder. Rockbox's own files (.rockbox on the iPod's disk)
are harmless once the bootloader is gone; at the end you can have them renamed out of the way
(.rockbox.removed-<time>, never deleted).
"""
import argparse
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import add_rockbox  # noqa: E402
import ipod6g_guide as g  # noqa: E402
from install_rockbox import ROCKBOX_STATES, wait_usb  # noqa: E402

APPLE_STATES = ("apple-patched", "apple-known", "apple-original", "no-serial")
UNINSTALL = [str(add_rockbox.MKS5L), "--bl-uninst", "ipod6g"]


def uninstall(run=subprocess.run) -> str:
    """Send the uninstaller to an iPod already in DFU. Returns mks5lboot's output; exits on failure."""
    r = run(UNINSTALL, capture_output=True, text=True)
    out = (r.stdout + r.stderr).strip()
    g.log(out)
    if r.returncode != 0 or "sent successfully" not in out:
        sys.exit(f"uninstaller send FAILED (exit {r.returncode}), nothing changed:\n{out[-400:]}")
    return out


def move_rockbox_aside(drive: Path) -> Path:
    """Rename drive/.rockbox to .rockbox.removed-<time>. None if there is no .rockbox."""
    src = drive / ".rockbox"
    if not src.exists():
        return None
    stamp = time.strftime('%Y%m%d-%H%M%S')
    dst, n = drive / f".rockbox.removed-{stamp}", 1
    while dst.exists():
        dst, n = drive / f".rockbox.removed-{stamp}-{n}", n + 1
    try:
        src.rename(dst)
    except OSError as e:
        sys.exit(f"could not rename {src} ({e}). Close anything using the iPod drive and try again; "
                 "the bootloader is already removed, so this is only tidying.")
    return dst


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--yes", action="store_true", help="don't ask for confirmation")
    a = ap.parse_args()
    if not add_rockbox.MKS5L.exists():
        sys.exit(f"missing {add_rockbox.MKS5L}")
    g.say(f"Remove Rockbox bootloader. Log: {g.LOG}")
    g.box("Remove Rockbox",
          "Takes the Rockbox bootloader off the iPod, so it always starts the Apple firmware. "
          "Your music, firmware 2.0.2, the iPod's identity and the 'ORIGINAL SYSCFG' folder stay as they are. "
          "To get Rockbox back later: 'iPod Rockbox Tools' option 1 or 2, or tools\\install_rockbox.py.")
    if not a.yes and not g.ask_yes("Remove the Rockbox bootloader from this iPod?"):
        sys.exit("Nothing changed.")

    g.box("Remove the bootloader over DFU",
          "DFU is in the chip's ROM, so this step cannot brick the iPod; a failed send leaves it unchanged.",
          ["Safely eject the iPod in Windows if it shows as a drive.",
           "Keep it plugged in to USB.",
           "Close iTunes AND iTunesHelper (Task Manager) if they are running.",
           "Hold SELECT + MENU about 12 seconds until the screen stays black (DFU)."],
          "a double beep = removed (then it restarts by itself). A single low tone = failed, nothing changed.")
    running = add_rockbox.itunes_running()
    if running:
        g.say(f"WARNING: still running: {', '.join(running)}. Close them now.")
    g.say("Waiting for DFU...")
    if not add_rockbox.wait_dfu(timeout=300):
        sys.exit("no DFU device within 5 minutes; nothing changed. Run this again to retry.")
    uninstall()
    g.say("Uninstaller sent. Waiting for the iPod to restart...")

    s = wait_usb(APPLE_STATES + ROCKBOX_STATES, timeout=180)
    if s in ROCKBOX_STATES:
        sys.exit("The iPod started Rockbox, so the bootloader is still there. Run this again.")
    if s not in APPLE_STATES:
        g.say(f"The iPod did not show up on USB within 3 minutes (USB state: {s}).")
        if not g.ask_yes("Is the iPod showing the Apple menu?"):
            sys.exit("Not confirmed. Check the iPod's screen and the log above; run this again to retry.")
        g.say("The uninstaller was sent successfully, but the restart was not seen on USB (not verified).")
    g.chime()
    g.box("DONE: Rockbox bootloader removed",
          "The iPod starts the Apple firmware every time now; holding MENU or the hold switch no longer "
          "starts Rockbox.",
          ["Do NOT update the Apple firmware to 2.0.4 in iTunes.",
           "To get Rockbox back: 'iPod Rockbox Tools' option 1 or 2."])

    if g.ask_yes("Also rename Rockbox's files on the iPod out of the way (not deleted)?"):
        g.box("Connect the iPod as a drive", "",
              ["In iTunes tick 'Enable disk use' (Summary page) and Apply, or use disk mode: hold "
               "MENU + SELECT until the Apple logo, then at once hold SELECT + PLAY until 'Disk Mode' shows."])
        drive = g.wait_drive("to rename .rockbox")
        moved = move_rockbox_aside(drive)
        g.say(f"Renamed .rockbox -> {moved.name}" if moved else "No .rockbox folder on the iPod.")


if __name__ == "__main__":
    main()
