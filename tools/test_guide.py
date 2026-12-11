"""Guide logic that needs no iPod: USB identity classes, stage detection, downloads, Rockbox swap."""
import hashlib
import tempfile
import unittest
import zipfile
from pathlib import Path

import add_rockbox
import assets
import ipod6g_guide as g

# Synthetic ids shaped like real ones seen on iPod 6G units (serials/FwIds anonymized).
APPLE_ORIGINAL = r"USB\VID_05AC&PID_1261\000A27001234A613"
APPLE_PATCHED = r"USB\VID_05AC&PID_1261\000A270021414D71"
NO_SERIAL = r"USB\VID_05AC&PID_1261\6&1A2B3C4D&2&4"  # first boot after an iTunes restore
ROCKBOX = r"USB\VID_05AC&PID_1261\1ABCDEF01"         # had a mass-storage interface
ROCKBOX_NODRIVE = r"USB\VID_05AC&PID_1261\3ABCDEF01"  # had none: no drive appeared


class ClassifyUsbTests(unittest.TestCase):
    def test_classes(self):
        for ids, want in ((APPLE_ORIGINAL, "apple-original"), (APPLE_PATCHED, "apple-patched"),
                          (NO_SERIAL, "no-serial"), (ROCKBOX, "rockbox"),
                          (ROCKBOX_NODRIVE, "rockbox-nodrive"), ("", "none"),
                          (r"USB\VID_05AC&PID_1261\100000000ABCDEF01ABCDEF01", "rockbox")):
            self.assertEqual(g.classify_usb(ids), want, ids)

    def test_own_fwid_known_from_patched_backup(self):
        """Patch keeps FwId: a unit is 'patched' when a 9ZU/9ZS backup with that FwId is on record."""
        own = r"USB\VID_05AC&PID_1261\000A27001234A613"
        self.assertEqual(g.classify_usb(own, patched={"21414D71", "1234A613"}), "apple-known")
        self.assertEqual(g.classify_usb(own, patched={"21414D71"}), "apple-original")

    def test_known_fwid_never_finishes(self):
        """Reverted unit (own FwId == its patched backup's): must ask, not write the done marker."""
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(g.detect(Path(d), "apple-known"), "ask_identity")

    def test_patched_fwids_reads_backups(self):
        import syscfg6g, tempfile
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            root = Path(__file__).resolve().parent.parent
            fx = root / "fixtures" if (root / "fixtures").is_dir() else root / "originals"
            o = syscfg6g.load(fx / "syscfg_2original")
            (d / "orig").write_bytes(bytes(o.data))
            (d / "flashed").write_bytes(bytes(syscfg6g.patch(o).data))
            self.assertEqual(syscfg6g.patched_fwids(d), {"21414D71", o.words("FwId", 3)[1].upper()})

    def test_apple_wins_over_other_lines(self):
        self.assertEqual(g.classify_usb(NO_SERIAL + "\n" + APPLE_PATCHED), "apple-patched")


class DetectTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.drive = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_fresh_ipod_prepares(self):
        self.assertEqual(g.detect(self.drive, g.classify_usb(APPLE_ORIGINAL)), "prepare")

    def test_no_serial_after_restore_never_prepares(self):
        """The 2026-11-23 restart: an unreadable identity was treated as a fresh iPod."""
        for usb in ("no-serial", "none", "rockbox", "rockbox-nodrive"):
            self.assertEqual(g.detect(self.drive, usb), "ask_identity", usb)

    def test_patched_with_leftover_dump_request_finishes(self):
        (self.drive / "syscfgtool").mkdir()
        (self.drive / "syscfgtool" / "dump.req").write_bytes(b"")
        self.assertEqual(g.detect(self.drive, "apple-patched"), "finish")

    def test_patched_before_restore_goes_to_itunes_path(self):
        """Flashed but not restored yet (booted the old Apple firmware): don't skip the restore."""
        d = self.drive / "syscfgtool"
        d.mkdir()
        (d / "nor.bin").write_bytes(b"x")
        (d / "flash.done").write_bytes(b"")
        (d / "nor-after.bin").write_bytes(b"y")
        self.assertEqual(g.detect(self.drive, "apple-patched"), "verify")
        self.assertEqual(g.detect(self.drive, "no-serial"), "verify")  # files decide, not USB

    def test_refused_attempt_restages(self):
        d = self.drive / "syscfgtool"
        d.mkdir()
        for name in ("nor.bin", "nor-after.bin"):
            (d / name).write_bytes(b"same")
        (d / "flash.done").write_bytes(b"")
        (d / "flash.log").write_text("flash requested\nREFUSE power: input=0 vbat=3500mV need>=3700mV\n")
        self.assertTrue(g.refused_unchanged(d))
        g.retire_attempt(d)
        self.assertEqual(g.detect(self.drive, "rockbox"), "stage")
        self.assertEqual(len(list(d.glob("*.refused-*"))), 3)

    def test_changed_nor_is_not_a_plain_refusal(self):
        d = self.drive / "syscfgtool"
        d.mkdir()
        (d / "nor.bin").write_bytes(b"before")
        (d / "nor-after.bin").write_bytes(b"after")
        (d / "flash.log").write_text("FAILED write; original sector RESTORED\n")
        self.assertFalse(g.refused_unchanged(d))

    def test_dump_of_already_patched_nor_never_stages(self):
        """iPod #3 2026-11-24: a later dump on a finished unit must not lead to a second patch."""
        root = Path(__file__).resolve().parent.parent
        fx = root / "fixtures" if (root / "fixtures").is_dir() else root / "originals"
        d = self.drive / "syscfgtool"
        d.mkdir()
        (d / "nor.bin").write_bytes((fx / "syscfg_2").read_bytes())  # patched identity
        self.assertEqual(g.detect(self.drive, "apple-patched"), "finish")
        self.assertEqual(g.detect(self.drive, "rockbox"), "ask_identity")
        (d / "nor.bin").write_bytes((fx / "syscfg_2original").read_bytes())
        self.assertEqual(g.detect(self.drive, "rockbox"), "stage")

    def test_dump_requested_not_run(self):
        (self.drive / "syscfgtool").mkdir()
        self.assertEqual(g.detect(self.drive, "apple-original"), "await_dump")


class AssetsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj, self.saved = assets.PROJ, dict(assets.ASSETS)
        assets.PROJ = Path(self.tmp.name)
        self.body = b"firmware bytes"
        assets.ASSETS = {"x": ("x.bin", "https://example.invalid/x.bin",
                               hashlib.sha256(self.body).hexdigest(), len(self.body), "test file")}

    def tearDown(self):
        assets.PROJ, assets.ASSETS = self.proj, self.saved
        self.tmp.cleanup()

    def _fetch(self, body):
        def fetch(url, dest, size):
            part = dest.with_name(dest.name + ".part")
            part.write_bytes(body)
            return part
        return fetch

    def test_downloads_and_verifies(self):
        p = assets.ensure("x", ask=lambda q: True, fetch=self._fetch(self.body))
        self.assertEqual(p.read_bytes(), self.body)

    def test_bad_download_not_used(self):
        with self.assertRaises(SystemExit):
            assets.ensure("x", ask=lambda q: True, fetch=self._fetch(b"tampered"))
        self.assertFalse((assets.PROJ / "x.bin").exists())
        self.assertTrue((assets.PROJ / "x.bin.part").exists())

    def test_declined(self):
        with self.assertRaises(SystemExit):
            assets.ensure("x", ask=lambda q: False, fetch=self._fetch(self.body))

    def test_declined_optional(self):
        self.assertIsNone(assets.ensure("x", ask=lambda q: False, fetch=None, required=False))

    def test_present_and_good_no_download(self):
        (assets.PROJ / "x.bin").write_bytes(self.body)
        self.assertEqual(assets.ensure("x", ask=lambda q: 1 / 0, fetch=None), assets.PROJ / "x.bin")

    def test_wrong_existing_file_moved_aside(self):
        (assets.PROJ / "x.bin").write_bytes(b"old")
        assets.ensure("x", ask=lambda q: True, fetch=self._fetch(self.body))
        self.assertEqual((assets.PROJ / "x.bin.bad").read_bytes(), b"old")

    def test_pinned_hashes_look_right(self):
        for name, (fname, url, sha, size, _) in self.saved.items():
            self.assertRegex(sha, r"^[0-9a-f]{64}$", name)
            self.assertTrue(url.startswith("https://") and url.endswith(fname), name)


class RockboxSwapTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.drive = root / "ipod"
        self.drive.mkdir()
        self.zip = root / "rb.zip"
        with zipfile.ZipFile(self.zip, "w") as z:
            z.writestr(".rockbox/", "")
            z.writestr(".rockbox/rockbox-info.txt", "Target: ipod6g\nVersion: 4.0\n")
            z.writestr(".rockbox/rockbox.ipod", b"RB40")
        self.saved, add_rockbox.ZIP = add_rockbox.ZIP, self.zip

    def tearDown(self):
        add_rockbox.ZIP = self.saved
        self.tmp.cleanup()

    def test_other_version_moved_aside(self):
        old = self.drive / ".rockbox"
        old.mkdir()
        (old / "rockbox-info.txt").write_text("Version: 3cbafa07a2M-250628\n")
        add_rockbox.ensure_rockbox(self.drive)
        self.assertEqual(add_rockbox.rockbox_version(self.drive / ".rockbox"), "4.0")
        moved = list(self.drive.glob(".rockbox.old-*"))
        self.assertEqual(len(moved), 1)
        self.assertEqual(add_rockbox.rockbox_version(moved[0]), "3cbafa07a2M-250628")

    def test_fresh_copy_turns_usb_hid_off(self):
        add_rockbox.ensure_rockbox(self.drive)
        self.assertEqual((self.drive / ".rockbox" / "config.cfg").read_text(), "usb hid: off\n")

    def test_existing_config_only_hid_line_changed(self):
        add_rockbox.ensure_rockbox(self.drive)
        cfg = self.drive / ".rockbox" / "config.cfg"
        cfg.write_text("volume: -20\nusb hid: on\ntheme: x\n")
        add_rockbox.ensure_usb_storage(self.drive)
        self.assertEqual(cfg.read_text(), "volume: -20\nusb hid: off\ntheme: x\n")
        baks = list(cfg.parent.glob("config.cfg.bak-*"))
        self.assertEqual(len(baks), 1)
        self.assertEqual(baks[0].read_text(), "volume: -20\nusb hid: on\ntheme: x\n")
        add_rockbox.ensure_usb_storage(self.drive)  # already off: no second backup
        self.assertEqual(len(list(cfg.parent.glob("config.cfg.bak-*"))), 1)

    def test_config_without_hid_line_gets_one(self):
        add_rockbox.ensure_rockbox(self.drive)
        cfg = self.drive / ".rockbox" / "config.cfg"
        cfg.write_text("volume: -20\n")
        add_rockbox.ensure_usb_storage(self.drive)
        self.assertEqual(cfg.read_text(), "volume: -20\nusb hid: off\n")

    def test_same_version_kept(self):
        add_rockbox.ensure_rockbox(self.drive)
        add_rockbox.ensure_rockbox(self.drive)
        self.assertFalse(list(self.drive.glob(".rockbox.old-*")))




class AskSerialTests(unittest.TestCase):
    """Bad or empty serial input re-asks with an explanation; it never ends the guide."""
    def setUp(self):
        import syscfg6g
        self.syscfg6g = syscfg6g
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        root = Path(__file__).resolve().parent.parent
        o = syscfg6g.load(root / "fixtures" / "syscfg_2original")
        (d / "orig.bin").write_bytes(bytes(o.data))
        (d / "flashed.bin").write_bytes(bytes(syscfg6g.patch(o).data))
        self.serial = o.serial
        self.saved, syscfg6g.ORIGINALS = syscfg6g.ORIGINALS, d
        self.said = []
        self.saved_say, g.say = g.say, self.said.append

    def tearDown(self):
        self.syscfg6g.ORIGINALS = self.saved
        g.say = self.saved_say
        self.tmp.cleanup()

    def feed(self, *answers):
        it = iter(answers)
        return lambda prompt: next(it)

    def test_reasks_until_valid(self):
        patched = self.serial[:-3] + "9ZU"
        got = g.ask_serial(None, ask=self.feed("", "x!", "ZZ9999ZZYMV", patched.lower()))
        self.assertEqual(got, patched)
        text = "\n".join(self.said)
        self.assertIn("No serial entered", text)
        self.assertIn("doesn't look like an iPod serial", text)
        self.assertIn("No backup of the original identity", text)
        self.assertIn(self.serial, text)  # the backed-up serial is offered as a hint

    def test_good_hint_needs_no_prompt(self):
        self.assertEqual(g.ask_serial(self.serial, ask=self.feed()), self.serial)

    def test_bad_hint_falls_back_to_prompt(self):
        self.assertEqual(g.ask_serial("bogus", ask=self.feed(self.serial)), self.serial)

    def test_q_stops_with_message(self):
        with self.assertRaises(SystemExit) as cm:
            g.ask_serial(None, ask=self.feed("q"))
        self.assertIn("Re-run", str(cm.exception))


class SerialFromUsbTests(AskSerialTests):
    """The final step finds the serial from the iPod's own FwId; no typing when one backup matches."""
    def test_usb_fwid(self):
        self.assertEqual(g.usb_fwid(APPLE_ORIGINAL), "1234A613")
        self.assertEqual(g.usb_fwid(NO_SERIAL + "\n" + ROCKBOX), "")
        self.assertEqual(g.usb_fwid(APPLE_ORIGINAL + "\n" + APPLE_PATCHED), "")  # two iPods: never guess
        self.assertEqual(g.usb_fwid(APPLE_ORIGINAL + "\n" + APPLE_ORIGINAL), "1234A613")  # same unit twice

    def test_match_by_own_fwid(self):
        o = self.syscfg6g.load(self.syscfg6g.ORIGINALS / "orig.bin")
        self.assertEqual(g.serial_from_backups(o.words("FwId", 3)[1].upper()), self.serial)

    def test_no_match_unknown_or_preset(self):
        self.assertEqual(g.serial_from_backups("DEADBEEF"), "")
        self.assertEqual(g.serial_from_backups(self.syscfg6g.PRESET_FWID_WORD), "")
        self.assertEqual(g.serial_from_backups(""), "")

    def test_two_units_same_fwid_is_ambiguous(self):
        o = self.syscfg6g.load(self.syscfg6g.ORIGINALS / "orig.bin")
        other = self.syscfg6g.SysCfg(bytes(o.data))
        other.set_text("SrNm", "ZZ9999ZZ" + o.serial[-3:])
        (self.syscfg6g.ORIGINALS / "other.bin").write_bytes(bytes(other.data))
        self.assertEqual(g.serial_from_backups(o.words("FwId", 3)[1].upper()), "")

    def test_find_serial_uses_usb_without_asking(self):
        o = self.syscfg6g.load(self.syscfg6g.ORIGINALS / "orig.bin")
        saved = g.usb_identity
        g.usb_identity = lambda: "USB\\VID_05AC&PID_1261\\000A2700" + o.words("FwId", 3)[1].upper()
        try:
            self.assertEqual(g.find_serial(None), self.serial)
        finally:
            g.usb_identity = saved


class RecoverBackupsTests(unittest.TestCase):
    """A fresh copy of the tool refills originals/ from mirrors, sibling copies and the iPod's disk."""
    def setUp(self):
        import syscfg6g
        self.syscfg6g = syscfg6g
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        root = Path(__file__).resolve().parent.parent
        self.o = syscfg6g.load(root / "fixtures" / "syscfg_2original")
        self.saved, syscfg6g.ORIGINALS = syscfg6g.ORIGINALS, self.root / "tool" / "originals"
        (self.root / "tool").mkdir()
        self.saved_say, g.say = g.say, lambda *_: None

    def tearDown(self):
        self.syscfg6g.ORIGINALS = self.saved
        g.say = self.saved_say
        self.tmp.cleanup()

    def test_recover_copies_missing_never_overwrites(self):
        import backup_mirror
        mirror = self.root / "mirror"; mirror.mkdir()
        name = f"{self.o.serial}_20261211-184504_syscfg.bin"
        (mirror / name).write_bytes(bytes(self.o.data))
        (mirror / "notes.txt").write_text("not a backup")
        (mirror / "usb-history_20261211-155525.txt").write_text("history")
        dest = self.syscfg6g.ORIGINALS
        self.assertEqual(backup_mirror.recover(dest, [mirror], log=lambda *_: None), 2)
        self.assertEqual((dest / name).read_bytes(), bytes(self.o.data))
        self.assertFalse((dest / "notes.txt").exists())
        (dest / name).write_bytes(b"different")  # never overwritten
        self.assertEqual(backup_mirror.recover(dest, [mirror], log=lambda *_: None), 0)
        self.assertEqual((dest / name).read_bytes(), b"different")

    def test_sibling_tool_copies_are_sources(self):
        import backup_mirror
        sib = self.root / "older-download"
        (sib / "tools").mkdir(parents=True); (sib / "tools" / "ipod6g_guide.py").write_text("")
        (sib / "originals").mkdir()
        (self.root / "unrelated" / "originals").mkdir(parents=True)
        srcs = backup_mirror.recovery_sources(self.syscfg6g.ORIGINALS)
        self.assertIn(sib / "originals", srcs)
        self.assertNotIn(self.root / "unrelated" / "originals", srcs)

    def test_ipod_disk_copy_recovered_then_serial_found(self):
        drive = self.root / "drive"
        (drive / add_rockbox.ORIG_DIR).mkdir(parents=True)
        (drive / add_rockbox.ORIG_DIR / "syscfg").write_bytes(bytes(self.o.data))
        g.recover_from_ipod(drive)
        g.recover_from_ipod(drive)  # second run: already there, no duplicate
        files = list(self.syscfg6g.ORIGINALS.iterdir())
        self.assertEqual(len(files), 1)
        self.assertEqual(g.serial_from_backups(self.o.words("FwId", 3)[1].upper()), self.o.serial)


class RecoverIfUnknownTests(unittest.TestCase):
    setUp = RecoverBackupsTests.setUp
    tearDown = RecoverBackupsTests.tearDown

    """A changed iPod whose backups live only in the mirrors is recognised, not treated as fresh."""
    def test_unknown_fwid_triggers_recovery_then_known(self):
        import backup_mirror
        fw = self.o.words("FwId", 3)[1].upper()
        mirror = self.root / "mirror"; mirror.mkdir()
        flashed = self.syscfg6g.patch(self.o)
        (mirror / f"{flashed.serial}_20261211-194241_nor-after.bin").write_bytes(bytes(flashed.data))
        saved = backup_mirror.recovery_sources
        backup_mirror.recovery_sources = lambda dest: [mirror]
        try:
            ids = "USB\\VID_05AC&PID_1261\\000A2700" + fw
            self.assertEqual(g.classify_usb(ids), "apple-original")  # before: looks fresh
            g.recover_if_unknown(ids)
            self.assertEqual(g.classify_usb(ids), "apple-known")  # after: recognised, guide asks
        finally:
            backup_mirror.recovery_sources = saved

    def test_original_only_backup_still_recovers(self):
        """A copy holding only the unit's pre-change backup must still fetch its 9ZU one (QA F2)."""
        import backup_mirror
        fw = self.o.words("FwId", 3)[1].upper()
        self.syscfg6g.ORIGINALS.mkdir()
        (self.syscfg6g.ORIGINALS / f"{self.o.serial}_20261211-184504_syscfg.bin").write_bytes(bytes(self.o.data))
        mirror = self.root / "mirror"; mirror.mkdir()
        flashed = self.syscfg6g.patch(self.o)
        (mirror / f"{flashed.serial}_20261211-194241_nor-after.bin").write_bytes(bytes(flashed.data))
        saved = backup_mirror.recovery_sources
        backup_mirror.recovery_sources = lambda dest: [mirror]
        try:
            self.assertTrue(g.recover_if_unknown("USB\\VID_05AC&PID_1261\\000A2700" + fw))
        finally:
            backup_mirror.recovery_sources = saved

    def test_fresh_ipod_still_prepares(self):
        """Nothing to recover for a genuinely fresh unit: detect() still returns prepare (QA F3)."""
        import backup_mirror
        saved = backup_mirror.recovery_sources
        saved_ids = g.usb_identity
        backup_mirror.recovery_sources = lambda dest: []
        g.usb_identity = lambda: APPLE_ORIGINAL
        try:
            self.assertEqual(g.detect(self.root / "tool", "apple-original"), "prepare")
        finally:
            backup_mirror.recovery_sources = saved
            g.usb_identity = saved_ids


if __name__ == "__main__":
    unittest.main()
