"""Reconstructing an original from a flashed unit's NOR must reproduce the real backup exactly.

Uses whatever real before/after NOR pairs are in originals/ (never committed in the public repo);
skips when there are none.
"""
import unittest
from pathlib import Path

import reconstruct6g as r
import syscfg6g as s
import usb_history

O = Path(__file__).resolve().parent.parent / "originals"
FAKE_FWID = "1234ABCD"


def pairs():
    """(flashed, original) SysCFGs of the same unit: a *_nor-after.bin with a 7G serial + the unit's *_nor.bin."""
    out = []
    for after in sorted(O.glob("*_nor-after.bin")) if O.is_dir() else []:
        try:
            a = s.load(after)
        except (ValueError, OSError):
            continue
        if a.serial[-3:] not in ("9ZU", "9ZS"):
            continue
        for orig in sorted(O.glob(a.serial[:-3] + "*_nor.bin")):
            o = s.load(orig)
            if s.is_original(o):
                out.append((a, o))
                break
    return out


class Reconstruct(unittest.TestCase):
    def test_roundtrip_real_units(self):
        ps = pairs()
        if not ps:
            self.skipTest("no before/after NOR pairs in originals/")
        for a, o in ps:
            out = r.reconstruct(a, o.serial[-3:], o.words("FwId", 3)[1], o.words("HwVr", 2)[1],
                                o.text("SwVr"), " ".join(o.words("Regn", 2)))
            self.assertEqual(bytes(out.data), bytes(o.data), o.serial)

    def test_refuses(self):
        ps = pairs()
        if not ps:
            self.skipTest("no before/after NOR pairs in originals/")
        a, o = ps[0]
        other = "Y5N" if s.MODELS[a.serial[-3:]][2] == "black" else "YMV"
        with self.assertRaises(ValueError):
            r.reconstruct(a, other, FAKE_FWID, **r.DEFAULTS_6G)      # case colour != NOR colour
        with self.assertRaises(ValueError):
            r.reconstruct(a, o.serial[-3:], s.PRESET_FWID_WORD, **r.DEFAULTS_6G)
        with self.assertRaises(ValueError):
            r.reconstruct(o, o.serial[-3:], FAKE_FWID, **r.DEFAULTS_6G)  # not flashed

    def test_usb_candidates_classic_only(self):
        lines = [r"HKEY\USB\VID_05AC&PID_1261" + chr(92) + "000A2700" + FAKE_FWID,
                 r"HKEY\USB\VID_05AC&PID_1209" + chr(92) + "000A2700ABCDEF01"]
        self.assertEqual(usb_history.fwid_candidates(lines), [FAKE_FWID])


if __name__ == "__main__":
    unittest.main()
