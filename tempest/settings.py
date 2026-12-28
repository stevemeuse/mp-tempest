"""Persistent GUI settings (QSettings, in ~/.config/mp-tempest/)."""

from __future__ import annotations

from dataclasses import dataclass

from . import DEFAULT_TEMPEST_PORT
from .settings_base import SettingsBase


@dataclass
class Settings(SettingsBase):
    APP = "mp-tempest"

    source: str = "local"                # "local" (the hub's broadcasts) | "online" (Tempest's servers)
    port: int = DEFAULT_TEMPEST_PORT     # local: UDP port to listen on
    station: str = ""                    # local: serial number (ST-...) to show; "" = the first one heard
    station_id: str = ""                 # online: the station's number on tempestwx.com (token: keyring)
    units: str = "us"                    # "us" (°F, mph, in) | "metric" (°C, km/h, mm)
    elevation: float = 0.0               # the station's, in metres, for sea-level pressure; 0 = unadjusted
    layout: str = "full"                 # window layout: "full" | "compact"
    always_on_top: bool = False
    minimize_to_tray: bool = True        # the title bar's minimize button hides to the tray too
    start_in_tray: bool = False          # start as a tray icon, without the window
    theme: str = "system"                # menus, dialogs, title bar: "system" | "light" | "dark"
    check_updates: bool = True           # look for a newer release on GitHub once a day
    # --- session state
    window_geometry: str = ""            # base64 QMainWindow.saveGeometry()
    today_json: str = ""                 # JSON today.Today: rain and peak gust since midnight
    skipped_version: str = ""            # a release the user chose to skip ("" = none)
    last_update_check: int = 0           # when the last automatic update check ran (Unix time)

    def save_today(self, text: str) -> None:
        """Write today's totals alone, at once: a crash or power cut then loses no rain, and
        a --port given for this run isn't saved with them."""
        self.today_json = text
        q = self.qsettings()
        q.setValue("today_json", text)
        q.sync()
