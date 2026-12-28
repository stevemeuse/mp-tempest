"""Setup dialog: which station to listen for, the units, the theme and update checks."""

from __future__ import annotations

from dataclasses import replace

from PyQt6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QGroupBox,
                             QLabel, QSpinBox, QVBoxLayout)

from . import autostart
from .settings import Settings
from .theme import THEMES
from .units import FOOT, UNITS


class SetupDialog(QDialog):
    def __init__(self, settings: Settings, parent=None, heard=()):
        """``heard``: serial numbers of the stations heard so far, to choose from."""
        super().__init__(parent)
        self.setWindowTitle("Setup")
        self._s = replace(settings)

        conn = QGroupBox("Connect to a Tempest station")
        self.station = QComboBox()
        self.station.addItem("The first one heard", "")
        for serial in sorted({*heard, self._s.station} - {""}):
            self.station.addItem(serial, serial)
        self.station.setCurrentIndex(max(self.station.findData(self._s.station), 0))
        self.port = QSpinBox()
        self.port.setRange(1, 65535)
        self.port.setValue(self._s.port)
        self.port.setToolTip("Tempest hubs always send to 50222.")
        form = QFormLayout(conn)
        form.addRow("Station:", self.station)
        form.addRow("UDP port:", self.port)
        note = QLabel("The hub must be on the same network as this computer. "
                      "Every station heard since start-up is in the list.")
        note.setWordWrap(True)
        form.addRow(note)
        self.elevation = QSpinBox()
        self.elevation.setToolTip("Adjusts the pressure to sea level, as weather reports give it.\n"
                                  "At 0 it's the pressure at the station itself.")
        form.insertRow(2, "Station elevation:", self.elevation)

        startup = QGroupBox("Tray and start-up")
        self.start_at_login = QCheckBox("Start at login")
        self.start_at_login.setChecked(autostart.enabled())
        self.start_at_login.setVisible(autostart.supported())

        look = QGroupBox("Appearance")
        self.units = QComboBox()
        for key, label in UNITS:
            self.units.addItem(label, key)
        self.units.setCurrentIndex(max(self.units.findData(self._s.units), 0))
        self._show_elevation()
        self.units.currentIndexChanged.connect(self._units_changed)
        self.theme = QComboBox()
        for key, label in THEMES:
            self.theme.addItem(label.replace("&", ""), key)
        self.theme.setCurrentIndex(max(self.theme.findData(self._s.theme), 0))
        self.theme.setToolTip("Menus, dialogs and title bar. System follows the desktop's setting.")
        self.minimize_to_tray = QCheckBox("Minimize button hides to the tray")
        self.minimize_to_tray.setChecked(self._s.minimize_to_tray)
        self.minimize_to_tray.setToolTip("Off: the minimize button leaves the window on the taskbar.")
        self.start_in_tray = QCheckBox("Start minimized to the tray")
        self.start_in_tray.setChecked(self._s.start_in_tray)
        self.start_in_tray.setToolTip("Start as a temperature icon in the tray; click it for the window.")
        self.check_updates = QCheckBox("Check GitHub for a newer version once a day")
        self.check_updates.setChecked(self._s.check_updates)
        look_form = QFormLayout(look)
        look_form.addRow("Units:", self.units)
        look_form.addRow("Theme:", self.theme)
        start_form = QFormLayout(startup)
        start_form.addRow(self.minimize_to_tray)
        start_form.addRow(self.start_at_login)
        start_form.addRow(self.start_in_tray)
        start_form.addRow(self.check_updates)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok |
                                   QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(conn)
        lay.addWidget(look)
        lay.addWidget(startup)
        lay.addWidget(buttons)

    def _show_elevation(self) -> None:
        """The elevation in the units chosen in the dialog: feet or metres."""
        self._foot = self.units.currentData() != "metric"
        scale = FOOT if self._foot else 1.0
        self.elevation.setSuffix(" ft" if self._foot else " m")
        self.elevation.setRange(round(-430 / scale), round(6000 / scale))     # Dead Sea to the high Andes
        self.elevation.setValue(round(self._s.elevation / scale))
        self._elevation_shown = self.elevation.value()

    def _keep_elevation(self) -> None:
        """Take over an edited elevation; an untouched one keeps its exact value."""
        if self.elevation.value() != self._elevation_shown:
            self._s.elevation = self.elevation.value() * (FOOT if self._foot else 1.0)

    def _units_changed(self) -> None:
        self._keep_elevation()
        self._show_elevation()

    def apply_autostart(self) -> None:
        """Not a setting of ours: the desktop's autostart entry. Left alone unless changed,
        so an entry the user has edited stays as it is. Raises OSError if it can't be written."""
        if autostart.supported() and self.start_at_login.isChecked() != autostart.enabled():
            autostart.set_enabled(self.start_at_login.isChecked())

    def result_settings(self) -> Settings:
        s = self._s
        self._keep_elevation()
        s.station = self.station.currentData()
        s.port = self.port.value()
        s.units = self.units.currentData()
        s.theme = self.theme.currentData()
        s.minimize_to_tray = self.minimize_to_tray.isChecked()
        s.start_in_tray = self.start_in_tray.isChecked()
        s.check_updates = self.check_updates.isChecked()
        return s
