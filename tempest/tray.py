"""The system tray icon: the temperature, with every reading in its menu (and its tooltip, on
desktops that show one). Clicking it shows or hides the window."""

from __future__ import annotations

import sys
import time

from PyQt6.QtCore import QObject, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QAction, QColor, QFont, QFontMetricsF, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from .style import BG_COLOR


def available() -> bool:
    """Whether this desktop has a tray. GNOME has none without an extension."""
    return QSystemTrayIcon.isSystemTrayAvailable()


def temperature_icon(text: str, color: QColor) -> QIcon:
    """``text`` ("49", "-12", "—") as large as fits on a dark tile, readable on any panel."""
    size = 64                                    # the panel scales it down
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(BG_COLOR)
    p.drawRoundedRect(QRectF(0, 0, size, size), 12, 12)
    font = QFont()
    font.setBold(True)
    font.setPixelSize(46)
    width = QFontMetricsF(font).horizontalAdvance(text)
    if width > size - 6:
        font.setPixelSize(int(46 * (size - 6) / width))
    p.setFont(font)
    p.setPen(color)
    p.drawText(QRectF(0, 0, size, size), Qt.AlignmentFlag.AlignCenter, text)
    p.end()
    return QIcon(pm)


class Tray(QObject):
    toggle_window = pyqtSignal()
    quit = pyqtSignal()

    def __init__(self, name: str, parent: QObject | None = None):
        super().__init__(parent)
        self.name = name
        self._clicked_at = float("-inf")
        self._shown: tuple | None = None         # what the icon was last drawn from
        self.menu = QMenu()
        self._toggle = self.menu.addAction("", self.toggle_window)
        self.set_open(False)
        self.menu.addSeparator()
        self._end = self.menu.addSeparator()     # the readings go before this
        self.readings: list[QAction] = []
        self.menu.addAction("&Quit", self.quit)
        self.icon = QSystemTrayIcon(self)
        self.icon.setContextMenu(self.menu)
        self.icon.activated.connect(self._activated)

    def _activated(self, reason) -> None:
        """One click toggles. The second half of a double-click, which some desktops report as
        another click, would undo the first. On macOS a click opens the menu instead."""
        if reason != QSystemTrayIcon.ActivationReason.Trigger or sys.platform == "darwin":
            return
        now = time.monotonic()
        if now - self._clicked_at > QApplication.doubleClickInterval() / 1000:
            self._clicked_at = now
            self.toggle_window.emit()

    def set_open(self, is_open: bool) -> None:
        """Whether the window is on the screen, so what a click would do."""
        self._toggle.setText(f"{'Hide' if is_open else 'Show'} &window")

    def set(self, text: str, color: QColor, readings: list[str]) -> None:
        """The icon's text and colour, and the lines of the menu and tooltip."""
        if (text, color.rgba()) != self._shown:
            self._shown = (text, color.rgba())
            self.icon.setIcon(temperature_icon(text, color))
        while len(self.readings) < len(readings):
            a = QAction(self.menu)
            a.setEnabled(False)
            self.menu.insertAction(self._end, a)
            self.readings.append(a)
        for a, line in zip(self.readings, readings):
            a.setText(line)
        self.icon.setToolTip("\n".join([self.name, *readings]))
