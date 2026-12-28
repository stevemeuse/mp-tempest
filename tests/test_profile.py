"""--profile: a second copy with its own settings, and its name in the window title."""

import os
import subprocess
import sys
import unittest

from tempest import settings_base
from tempest.app import ROOT, MainWindow
from tempest.settings import Settings


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(settings_base.set_profile, "")

    def test_profile_settings_and_title(self):
        Settings(station="ST-MAIN").save()
        settings_base.set_profile("cabin")
        # a .conf file, a registry key or a .plist, by platform
        self.assertIn("mp-tempest-cabin", Settings.qsettings().fileName())
        s = Settings.load()
        self.assertEqual(s.station, "")                  # its own, from the defaults
        w = MainWindow(s)
        self.addCleanup(w.close)
        self.addCleanup(w.station.stop)
        self.assertTrue(w.windowTitle().endswith("[cabin]"), w.windowTitle())
        settings_base.set_profile("")
        self.assertEqual(Settings.load().station, "ST-MAIN")

    def test_bad_name_is_refused(self):
        r = subprocess.run([sys.executable, "-m", "tempest", "--profile", "../x"], cwd=ROOT,
                           capture_output=True, text=True, timeout=30,
                           env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})
        self.assertEqual(r.returncode, 2)
        self.assertIn("--profile", r.stderr)


if __name__ == "__main__":
    unittest.main()
