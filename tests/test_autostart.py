"""Start at login: the desktop's autostart entry, and its checkbox in Setup."""

import subprocess
import unittest
from pathlib import Path
from unittest import mock

import tests  # noqa: F401  (throwaway config folder first)
from tempest import autostart, settings_base
from tempest.settings import Settings
from tempest.setup_dialog import SetupDialog


@unittest.skipUnless(autostart.supported(), "Linux and the BSDs only")
class AutostartTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(settings_base.set_profile, "")
        self.addCleanup(autostart.entry().unlink, missing_ok=True)

    def test_on_and_off(self):
        self.assertFalse(autostart.enabled())
        autostart.set_enabled(True)
        self.assertTrue(autostart.enabled())
        self.assertIn(f"Exec={autostart.command()}\n", autostart.entry().read_text(encoding="utf-8"))
        self.assertEqual(autostart.command(), f'"{autostart.ROOT / "mp-tempest"}"')
        autostart.set_enabled(False)
        self.assertFalse(autostart.entry().exists())
        autostart.set_enabled(False)                         # already off: no error

    def test_installed_copy_uses_the_installed_command(self):
        with mock.patch.object(autostart, "ROOT", Path("/nowhere")), \
                mock.patch("shutil.which", return_value="/usr/bin/mp-tempest"):
            self.assertEqual(autostart.command(), '"/usr/bin/mp-tempest"')

    def test_switched_off_in_startup_applications(self):
        autostart.set_enabled(True)
        text = autostart.entry().read_text(encoding="utf-8")
        for off in (text.replace("enabled=true", "enabled=false"), text + "Hidden=true\n"):
            autostart.entry().write_text(off, encoding="utf-8")
            self.assertFalse(autostart.enabled())

    def test_profile_has_its_own_entry(self):
        settings_base.set_profile("cabin")
        self.addCleanup(autostart.entry().unlink, missing_ok=True)
        autostart.set_enabled(True)
        self.assertEqual(autostart.entry().name, "mp-tempest-cabin.desktop")
        self.assertTrue(autostart.command().endswith(" --profile cabin"))
        settings_base.set_profile("")
        self.assertFalse(autostart.enabled())

    def test_setup_checkbox(self):
        d = SetupDialog(Settings())
        self.assertFalse(d.start_at_login.isChecked())
        d.start_at_login.setChecked(True)
        d.apply_autostart()
        d = SetupDialog(Settings())
        self.assertTrue(d.start_at_login.isChecked())
        autostart.entry().write_text("[Desktop Entry]\nExec=my-own-command\n", encoding="utf-8")
        d = SetupDialog(Settings())
        d.apply_autostart()            # unchanged: the user's edit stays
        self.assertIn("my-own-command", autostart.entry().read_text(encoding="utf-8"))

    def test_entry_is_valid_and_runs(self):
        """GLib, which desktops use to read it, launches a program in an awkward folder."""
        try:
            from gi.repository import Gio, GLib
        except ImportError:
            self.skipTest("no python3-gi")
        folder = autostart.entry().parent.parent / 'odd $HOME "quoted" \\dir'
        folder.mkdir(exist_ok=True)
        program = folder / "mp-tempest"
        program.write_text("#!/bin/sh\n", encoding="utf-8")
        program.chmod(0o755)
        with mock.patch.object(autostart, "ROOT", folder):
            autostart.set_enabled(True)
        info = Gio.DesktopAppInfo.new_from_filename(str(autostart.entry()))
        _ok, argv = GLib.shell_parse_argv(info.get_commandline())
        self.assertEqual(argv, [str(program)])
        try:
            r = subprocess.run(["desktop-file-validate", autostart.entry()], capture_output=True, text=True)
        except FileNotFoundError:
            return
        self.assertEqual(r.returncode, 0, r.stdout)


if __name__ == "__main__":
    unittest.main()
