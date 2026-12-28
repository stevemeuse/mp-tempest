"""``python3 -m tempest`` runs the GUI."""

import argparse

from . import DEFAULT_TEMPEST_PORT, __version__
from .settings_base import check_profile, set_profile


def port(text: str) -> int:
    n = int(text)
    if not 1 <= n <= 65535:
        raise ValueError(text)
    return n


ap = argparse.ArgumentParser(
    prog="mp-tempest",
    description="Show the weather from a Tempest station, heard directly from its hub on the "
                "local network. Units and other choices are set in Main > Setup.",
    epilog="See mp-tempest(1) for more.")
ap.add_argument("--port", type=port, metavar="PORT",
                help=f"listen on UDP port PORT for this run (not saved; hubs use {DEFAULT_TEMPEST_PORT})")
ap.add_argument("--profile", type=check_profile, metavar="NAME",
                help="use the settings of profile NAME, to run a second copy for another station")
ap.add_argument("--version", action="version", version=f"mp-tempest {__version__}")
opts, _qt_args = ap.parse_known_args()   # anything else (Qt's own -style, -platform ...) goes to Qt
set_profile(opts.profile)                # before anything loads the settings

from .app import main  # noqa: E402

raise SystemExit(main(port=opts.port))
