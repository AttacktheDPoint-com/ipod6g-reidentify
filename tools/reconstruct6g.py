"""Rebuild a re-identified iPod's ORIGINAL 6G SysCFG when its backup is lost.

The patch changes only: SrNm suffix, FwId middle word, HwVr word 1, SwVr, Mod# prefix, Regn.
Everything else (HwId, Codc, MLBN, the first 8 serial chars, FwId words 1/3) is still the unit's own.

  suffix  <- the serial on the back case (e.g. AB1234CDYMV -> YMV)
  FwId    <- --fwid, else kept from NOR if not the old preset, else Windows USB history (usb_history.py; USB serial 000A2700<word>)
  rest    <- per-model defaults below, overridable

Writes originals/<serial>_<time>_reconstructed_syscfg.bin. Flash it back with the guarded flow:
  python syscfg6g.py stage <drive> --revert <that file>
"""
import argparse
import datetime
import re
import sys
from pathlib import Path

import syscfg6g as s
import usb_history

# Observed on all three original 6G 80GB units (#1, #2, #3), docs/spec-automation.md.
DEFAULTS_6G = {"hwvr": "00130000", "swvr": "1.0", "regn": "00020001 00010025"}
SIXTH_GEN = {"YMV"}  # only black 80GB originals seen; other models: pass --hwvr/--swvr/--regn explicitly
_WORD = re.compile(r"[0-9A-F]{8}")


def known_fwids(store: Path) -> dict:
    """FwId middle word -> serial, for every backup we hold (so another unit's ID is never reused)."""
    out = {}
    for p in sorted(store.iterdir()) if store.is_dir() else []:
        try:
            c = s.load(p)
        except Exception:
            continue
        out.setdefault(c.words("FwId", 3)[1].upper(), c.serial)
    return out


def reconstruct(cur: s.SysCfg, suffix: str, fwid: str, hwvr: str, swvr: str, regn: str) -> s.SysCfg:
    suffix, fwid, hwvr = suffix.upper(), fwid.upper(), hwvr.upper()
    if suffix not in s.MODELS or suffix in ("9ZU", "9ZS"):
        raise ValueError(f"{suffix!r} is not a known 6G/6.5G serial suffix ({sorted(set(s.MODELS) - {'9ZU', '9ZS'})})")
    if cur.serial[-3:] not in ("9ZU", "9ZS"):
        raise ValueError(f"current serial {cur.serial} is not a re-identified unit; nothing to reconstruct")
    if s.MODELS[suffix][2] != s.MODELS[cur.serial[-3:]][2]:
        raise ValueError(f"colour mismatch: case says {s.MODELS[suffix][0]}, NOR says {s.MODELS[cur.serial[-3:]][0]}")
    regn_w = regn.upper().split()
    if not (_WORD.fullmatch(fwid) and _WORD.fullmatch(hwvr) and len(regn_w) == 2 and all(map(_WORD.fullmatch, regn_w))):
        raise ValueError("fwid/hwvr must be 8 hex digits, regn two such words")
    if fwid == s.PRESET_FWID_WORD:
        raise ValueError("that FwId is the 7G preset, not an original")
    out = s.SysCfg(bytes(cur.data))
    out.set_text("SrNm", cur.serial[:-3] + suffix)
    w = out.words("FwId", 3); w[1] = fwid; out.set_words("FwId", w)
    h = out.words("HwVr", 2); h[1] = hwvr; out.set_words("HwVr", h)
    out.set_text("SwVr", swvr)
    out.set_text("Mod#", s.MODELS[suffix][1] + out.text("Mod#")[5:])
    out.set_words("Regn", regn_w)
    if not s.is_original(out):
        raise ValueError("result does not read as an original 6G identity")
    return out


def pick_fwid(store: Path) -> str:
    known = known_fwids(store)
    cands = [w for w in usb_history.fwid_candidates() if w not in known and w != s.PRESET_FWID_WORD]
    print("FwId candidates from Windows USB history (excluding units we hold backups for):")
    for i, w in enumerate(cands, 1):
        print(f"  {i}. {w}   (USB serial 000A2700{w})")
    if not cands:
        sys.exit("none found: pass --fwid (from another PC's history, an old iTunes/SysInfo file, or invent one)")
    if len(cands) == 1:
        if input(f"Use {cands[0]}? [y/N] ").strip().lower() != "y":
            sys.exit("stopped: pass --fwid")
        return cands[0]
    n = input("More than one: which number is this iPod? (first-connected dates: Device Manager > Details) ")
    return cands[int(n) - 1]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", help="iPod drive root (uses syscfgtool/nor.bin) or a SysCFG/NOR file")
    ap.add_argument("suffix", help="last 3 characters of the serial on the back case, e.g. YMV")
    ap.add_argument("--fwid", help="original FwId middle word (8 hex), else chosen from USB history")
    ap.add_argument("--hwvr"); ap.add_argument("--swvr"); ap.add_argument("--regn", help='e.g. "00020001 00010025"')
    a = ap.parse_args()
    src = Path(a.source)
    cur = s.load(src / "syscfgtool" / "nor.bin" if src.is_dir() else src)
    sixth = a.suffix.upper() in SIXTH_GEN
    vals = {k: getattr(a, k) or (DEFAULTS_6G[k] if sixth else None) for k in DEFAULTS_6G}
    missing = [k for k, v in vals.items() if v is None]
    if missing:
        sys.exit(f"no known defaults for {a.suffix} (6.5G): pass --{' --'.join(missing)}")
    nor_fwid = cur.words("FwId", 3)[1].upper()
    if not a.fwid and nor_fwid != s.PRESET_FWID_WORD:
        print(f"FwId {nor_fwid} in NOR is the unit's own (flashed after 2026-11-30): keeping it")
    fwid = a.fwid or (nor_fwid if nor_fwid != s.PRESET_FWID_WORD else pick_fwid(s.ORIGINALS))
    out = reconstruct(cur, a.suffix, fwid, **vals)
    s.print_summary(out, "reconstructed")
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    p = s._backup_bytes(bytes(out.data), f"{out.serial}_{stamp}_reconstructed_syscfg.bin")
    print(f"\nSaved {p}\nFlash it back: python syscfg6g.py stage <drive> --revert \"{p}\"")


if __name__ == "__main__":
    main()
