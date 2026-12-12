"""Install/Remove Rockbox helpers and the Apple-first patch, without an iPod."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import add_rockbox
import install_rockbox as inst
import remove_rockbox as rem
import rockbox_kit as kit

PATCHES = Path(__file__).resolve().parent.parent / "rockbox-patches"
sys.path.insert(0, str(PATCHES))
import apply_applefirst as aaf  # noqa: E402


class WaitUsbTests(unittest.TestCase):
    def test_returns_first_wanted_state(self):
        states = iter(["none", "none", "rockbox"])
        self.assertEqual(inst.wait_usb(inst.ROCKBOX_STATES, timeout=5, state=lambda: next(states), poll=0),
                         "rockbox")

    def test_times_out_with_last_state(self):
        self.assertEqual(inst.wait_usb(inst.ROCKBOX_STATES, timeout=0, state=lambda: "apple-known", poll=0),
                         "apple-known")


class DfuNotRockboxTests(unittest.TestCase):
    """Real ids from Windows' USB history: the DFU/WTF device must not read as Rockbox."""
    def test_dfu_ignored(self):
        for dfu in (r"USB\VID_05AC&PID_1223\87020000000001", r"USB\VID_05AC&PID_1247\87020000000001"):
            self.assertEqual(inst.ipod_state(dfu), "none", dfu)
            self.assertEqual(inst.ipod_state(dfu + "\n" + r"USB\VID_05AC&PID_1261\1ABCDEF01"), "rockbox")


class DefaultChoiceTests(unittest.TestCase):
    def test_answers(self):
        for answer, want in (("", "rockbox"), ("1", "rockbox"), ("2", "apple"), ("Apple", "apple")):
            with mock.patch.object(inst.g, "box"):
                self.assertEqual(inst.ask_default(ask=lambda _: answer), want, answer)

    def test_reasks_on_junk(self):
        answers = iter(["x", "2"])
        with mock.patch.object(inst.g, "box"), mock.patch.object(inst.g, "say"):
            self.assertEqual(inst.ask_default(ask=lambda _: next(answers)), "apple")

    def test_each_default_has_a_bootloader_file(self):
        for default, path in inst.DEFAULTS.items():
            self.assertTrue(path.is_file(), default)
        self.assertEqual(inst.DEFAULTS["rockbox"], add_rockbox.BOOTLOADERS["official"])

    def test_guide_cannot_pick_apple_first(self):
        """The guide's final stage waits for Rockbox after the install; Apple-first never shows it."""
        self.assertNotIn(inst.DEFAULTS["apple"], add_rockbox.BOOTLOADERS.values())


class PutBackOriginalTests(unittest.TestCase):
    def test_existing_folder_left_alone(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / add_rockbox.ORIG_DIR).mkdir()
            (d / add_rockbox.ORIG_DIR / "syscfg").write_bytes(b"x")
            with mock.patch.object(inst.g, "recover_from_ipod"), mock.patch.object(inst.g, "say"), \
                    mock.patch.object(add_rockbox, "write_original") as w:
                inst.put_back_original(d)
            w.assert_not_called()

    def test_no_backups_skips_without_asking(self):
        with tempfile.TemporaryDirectory() as d:
            with mock.patch.object(inst.g, "backed_up_serials", return_value=[]), \
                    mock.patch.object(inst.g, "say"), mock.patch.object(inst.g, "find_serial") as f, \
                    mock.patch.object(add_rockbox, "write_original") as w:
                inst.put_back_original(Path(d))
            f.assert_not_called()
            w.assert_not_called()


    def test_q_at_serial_skips_folder_only(self):
        with tempfile.TemporaryDirectory() as d:
            with mock.patch.object(inst.g, "backed_up_serials", return_value=["8K7466KPYMV"]), \
                    mock.patch.object(inst.g, "say"), \
                    mock.patch.object(inst.g, "find_serial", side_effect=SystemExit("stopped")), \
                    mock.patch.object(add_rockbox, "write_original") as w:
                inst.put_back_original(Path(d))  # must not raise
            w.assert_not_called()


class RemoveTests(unittest.TestCase):
    def test_uninstall_command(self):
        self.assertEqual(rem.UNINSTALL[1:], ["--bl-uninst", "ipod6g"])

    def test_uninstall_ok(self):
        run = mock.Mock(return_value=SimpleNamespace(returncode=0, stdout="[INFO] DFU image sent successfully", stderr=""))
        with mock.patch.object(rem.g, "log"):
            rem.uninstall(run=run)
        self.assertEqual(run.call_args[0][0], rem.UNINSTALL)

    def test_uninstall_failure_exits(self):
        run = mock.Mock(return_value=SimpleNamespace(returncode=1, stdout="", stderr="no device"))
        with mock.patch.object(rem.g, "log"), self.assertRaises(SystemExit):
            rem.uninstall(run=run)

    def test_move_aside_renames_never_deletes(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            self.assertIsNone(rem.move_rockbox_aside(d))
            (d / ".rockbox").mkdir()
            (d / ".rockbox" / "rockbox.ipod").write_bytes(b"rb")
            moved = rem.move_rockbox_aside(d)
            self.assertFalse((d / ".rockbox").exists())
            self.assertTrue(moved.name.startswith(".rockbox.removed-"))
            self.assertEqual((moved / "rockbox.ipod").read_bytes(), b"rb")


class KitTests(unittest.TestCase):
    """iPod Rockbox Tools: what it ships must be exactly the repo's verified files."""
    K = kit.KIT

    def test_binaries_are_the_verified_ones(self):
        same = ((self.K / "bin" / "mks5lboot.exe", add_rockbox.MKS5L),
                (self.K / "bootloaders" / "rockbox-first.ipod", add_rockbox.BOOTLOADERS["official"]),
                (self.K / "bootloaders" / "apple-first.ipod", inst.DEFAULTS["apple"]))
        for a, b in same:
            self.assertEqual(a.read_bytes(), b.read_bytes(), a.name)
        for name in ("mks5lboot-macos", "mks5lboot-linux-x86_64", "mks5lboot-linux-arm64"):
            self.assertGreater((self.K / "bin" / name).stat().st_size, 10000, name)

    def test_script_names_and_paths_match(self):
        bat = (self.K / "Rockbox Tools.bat").read_text()
        sh = (self.K / "rockbox-tools.sh").read_text()
        for rel in ("bin\\mks5lboot.exe", "bootloaders\\rockbox-first.ipod", "bootloaders\\apple-first.ipod",
                    "Rockbox Tools.bat"):
            self.assertIn(rel, bat)
        for rel in ("bin/mks5lboot-macos", "bin/mks5lboot-linux-x86_64", "bin/mks5lboot-linux-arm64",
                    "bootloaders/rockbox-first.ipod", "bootloaders/apple-first.ipod", "rockbox-tools.sh"):
            self.assertIn(rel, sh)
        self.assertIn("rockbox-tools.sh", (self.K / "Rockbox Tools.command").read_text())

    def test_line_endings(self):
        """cmd's goto can miss labels in LF-only .bat files; sh fails on CRLF."""
        bat = (self.K / "Rockbox Tools.bat").read_bytes()
        self.assertEqual(bat.count(b"\n"), bat.count(b"\r\n"))
        for name in ("rockbox-tools.sh", "Rockbox Tools.command"):
            self.assertNotIn(b"\r", (self.K / name).read_bytes(), name)

    def test_copy_kit_verifies_and_skips_logs(self):
        with tempfile.TemporaryDirectory() as d:
            src, drive = Path(d) / "kit", Path(d) / "drive"
            (src / "bin").mkdir(parents=True)
            drive.mkdir()
            (src / "a.txt").write_bytes(b"a")
            (src / "bin" / "b").write_bytes(b"b")
            (src / "last-run.log").write_bytes(b"x")
            dest = kit.copy_kit(drive, kit=src, log=lambda _: None)
            self.assertEqual((dest / "bin" / "b").read_bytes(), b"b")
            self.assertFalse((dest / "last-run.log").exists())
            (dest / "mine.txt").write_bytes(b"keep")
            kit.copy_kit(drive, kit=src, log=lambda _: None)
            self.assertEqual((dest / "mine.txt").read_bytes(), b"keep")

    def test_sha256sums_match(self):
        import hashlib
        sums = {}
        for line in (self.K / "bin" / "SHA256SUMS.txt").read_text().splitlines():
            h, name = line.split(None, 1)
            sums[name] = h
        for name, h in sums.items():
            f = self.K / ("bootloaders" if name.endswith(".ipod") else "bin") / name
            self.assertEqual(hashlib.sha256(f.read_bytes()).hexdigest(), h, name)
        self.assertEqual(len(sums), 6)

    def test_real_kit_lists_everything(self):
        names = {p.relative_to(self.K).as_posix() for p in kit.kit_files()}
        for want in ("Rockbox Tools.bat", "rockbox-tools.sh", "Rockbox Tools.command", "README.txt",
                     "COPYING.txt", "bin/mks5lboot.exe", "bin/mks5lboot-macos", "bootloaders/apple-first.ipod"):
            self.assertIn(want, names)


SYNTH = ("#include \"norboot-target.h\"\n/* x SYSCFG_TAG_HWVR */\n"
         + aaf.EARLY_ANCHOR + "\n" + aaf.LATE_ANCHOR + "            launch();\n        }\n"
         + aaf.LOG_ANCHOR + "    if (rc <= EFILE_EMPTY) {\n" + aaf.LOADERR_ANCHOR + "    }\n")


class ApplyAppleFirstTests(unittest.TestCase):
    def run_patch(self, root):
        return subprocess.run([sys.executable, str(PATCHES / "apply_applefirst.py"), str(root)],
                              capture_output=True, text=True)

    def test_patch_then_refuse_second_time(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "bootloader" / "ipod-s5l87xx.c"
            f.parent.mkdir()
            f.write_text(SYNTH)
            self.assertEqual(self.run_patch(d).returncode, 0)
            t = f.read_text()
            self.assertIn(aaf.MARK, t)
            self.assertIn("of_first_hold = pmu_holdswitch_locked();", t)
            self.assertIn("!(btn & BUTTON_MENU) && !of_first_hold", t)
            self.assertIn("if (of_first_late) {", t)
            self.assertIn("of_first_log_decision();\n#endif\n" + aaf.LOG_ANCHOR, t)  # boot log before loading
            self.assertIn('"/iPod Rockbox Tools/logs/boot.log"', t)
            self.assertIn("%s\\n\", tm.tm_year", t)  # C newline escape survived, not a raw newline
            self.assertIn(aaf.EARLY_ANCHOR, t)  # stock path kept under #else
            r = self.run_patch(d)
            self.assertNotEqual(r.returncode, 0)
            self.assertEqual(f.read_text(), t)

    def test_missing_anchor_writes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "bootloader" / "ipod-s5l87xx.c"
            f.parent.mkdir()
            f.write_text(SYNTH.replace("button_hold()", "other()"))
            before = f.read_text()
            self.assertNotEqual(self.run_patch(d).returncode, 0)
            self.assertEqual(f.read_text(), before)


if __name__ == "__main__":
    unittest.main()
