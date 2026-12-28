#!/usr/bin/env python3
"""Make the README screenshots (images/) in the Dark theme, offscreen: nothing opens on
the desktop. The readings are made up and no port is opened, so a real station isn't heard.

    python3 tools/screenshots.py [OUTDIR]       # default: images/  (also: make screenshots)
"""

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="mp-shots-")   # not the real settings
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(ROOT))

from PyQt6.QtCore import QEventLoop, QTimer  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from tempest.app import LAYOUTS, MainWindow  # noqa: E402
from tempest.settings import Settings  # noqa: E402
from tempest.theme import ThemeManager  # noqa: E402
from tests.fake_hub import obs_st, rapid_wind  # noqa: E402


def run(seconds: float) -> None:
    loop = QEventLoop()
    QTimer.singleShot(int(seconds * 1000), loop.quit)
    loop.exec()


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "images"
    out.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication(sys.argv)
    theme = ThemeManager(app)
    theme.set_mode("dark")
    w = MainWindow(Settings(theme="dark"), theme)
    w.show()
    w.station.handle(rapid_wind(5.4, 42))
    w.station.handle(obs_st(temp=9.2, humidity=88, rain=0.12, gust=11.2))
    w.today.rain = 8.4
    w.refresh()
    for layout, *_ in LAYOUTS:
        w.set_layout(layout)
        run(0.3)
        w.grab().save(str(out / f"{layout}.png"))
        print(f"{out / layout}.png  {w.width()}x{w.height()}")
    w.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
