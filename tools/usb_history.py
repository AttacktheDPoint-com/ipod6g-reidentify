"""Snapshot Windows' record of every iPod Classic ever connected (no other Apple devices).

An iPod Classic's USB serial is its FireWire GUID = SysCFG FwId (words 3,2 -> "000A2700" + middle word).
The re-identify patch overwrites the middle word, so this registry history is the last place the
original survives if every backup is lost. See reconstruct6g.py.
"""
import datetime
import re
import subprocess
from pathlib import Path

KEYS = [r"HKLM\SYSTEM\CurrentControlSet\Enum\USB", r"HKLM\SYSTEM\CurrentControlSet\Enum\USBSTOR"]
CLASSIC_RE = re.compile(r"PID_1261|Prod_iPod", re.I)  # iPod Classic in disk mode
GUID_RE = re.compile(r"000A2700([0-9A-F]{8})", re.I)


def apple_instances() -> list:
    out = []
    for k in KEYS:
        try:
            r = subprocess.run(["reg", "query", k, "/s", "/f", "*", "/k"], capture_output=True, text=True, timeout=60)
        except (OSError, subprocess.TimeoutExpired):
            continue
        out += [ln.strip() for ln in r.stdout.splitlines()
                if re.search(r"VID_05AC|Ven_Apple", ln, re.I) and CLASSIC_RE.search(ln)]  # iPod Classic only
    return sorted(set(out))


def fwid_candidates(lines=None) -> list:
    """Middle FwId words seen by Windows, upper-case, de-duplicated."""
    lines = apple_instances() if lines is None else lines
    return sorted({m.group(1).upper() for ln in lines if CLASSIC_RE.search(ln) for m in GUID_RE.finditer(ln)})


def snapshot(dest_dir: Path) -> Path:
    lines = apple_instances()
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    body = (f"# Apple USB devices known to Windows, {stamp}\n"
            f"# FwId middle-word candidates: {' '.join(fwid_candidates(lines))}\n" + "\n".join(lines) + "\n")
    import syscfg6g
    return syscfg6g._backup_bytes(body.encode("utf-8"), f"usb-history_{stamp}.txt", dest_dir)


if __name__ == "__main__":
    import syscfg6g
    print(snapshot(syscfg6g.ORIGINALS))
