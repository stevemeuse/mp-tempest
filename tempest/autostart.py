"""Start at login, with the desktop's own autostart folder (~/.config/autostart).

The entry there is the only record of the choice, so Setup always agrees with the desktop's
Startup Applications, wherever it was changed. Linux and the BSDs only."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

from PyQt6.QtCore import QStandardPaths

from .settings_base import profile, profile_suffix, with_profile

NAME = "mp-tempest"
ROOT = Path(__file__).resolve().parent.parent


def supported() -> bool:
    return sys.platform not in ("win32", "darwin")


def entry() -> Path:
    """This profile's autostart file."""
    config = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericConfigLocation)
    return Path(config) / "autostart" / f"{NAME}{profile_suffix()}.desktop"


def _quote(arg: str) -> str:
    """An argument for an Exec line: quoted, then escaped again as a desktop-file string."""
    for c in '\\"`$':
        arg = arg.replace(c, "\\" + c)
    return '"' + arg.replace("\\", "\\\\").replace("%", "%%") + '"'


def command() -> str:
    """The Exec line: the launcher in the source tree if running from there, else the installed one."""
    source = ROOT / NAME
    program = str(source) if source.is_file() else shutil.which(NAME) or NAME
    return _quote(program) + (f" --profile {profile()}" if profile() else "")


def enabled() -> bool:
    """Whether the entry is there and hasn't been switched off in Startup Applications."""
    try:
        lines = entry().read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return False
    keys = {k.strip(): v.strip().lower() for k, _, v in (line.partition("=") for line in lines)}
    return keys.get("Hidden") != "true" and keys.get("X-GNOME-Autostart-enabled") != "false"


def set_enabled(on: bool) -> None:
    """Add or remove the entry. Raises OSError if it can't."""
    path = entry()
    if not on:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("[Desktop Entry]\n"
                    "Type=Application\n"
                    f"Name={with_profile('MP Tempest')}\n"
                    "Comment=Live weather from a Tempest station on your network\n"
                    f"Exec={command()}\n"
                    f"Icon={NAME}\n"
                    "Terminal=false\n"
                    "X-GNOME-Autostart-enabled=true\n", encoding="utf-8")
