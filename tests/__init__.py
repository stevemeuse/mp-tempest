"""One QApplication for every test module (window tests need a full one)."""

import os
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# keep tests away from the real ~/.config/mp-tempest
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="mp-tempest-test-")

from PyQt6.QtWidgets import QApplication  # noqa: E402

APP = QApplication.instance() or QApplication([])

from tempest import credentials  # noqa: E402

credentials.keyring = None       # never the real keyring: tokens are kept in memory only
