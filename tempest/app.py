"""MP Tempest main window: a narrow, upright weather display in the MP style."""

from __future__ import annotations

import sys
import time
from pathlib import Path

from PyQt6.QtCore import QByteArray, QEvent, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QAction, QActionGroup, QIcon, QKeySequence
from PyQt6.QtWidgets import QApplication, QLabel, QMainWindow, QMenu, QMessageBox, QVBoxLayout, QWidget

from . import __author__, __url__, __version__, minimized, online, tray, units
from .helpmenu import show_about, show_user_guide
from .settings import Settings
from .settings_base import with_profile
from .setup_dialog import SetupDialog
from .online import OnlineStation
from .station import Observation, Source, Station, Wind
from .style import (BAD_COLOR, BG_COLOR, DIM_TEXT, FORWARD_COLOR, GOOD_COLOR, OFFLINE, REFLECTED_COLOR,
                    TEXT_COLOR)
from .theme import THEMES, ThemeManager, window_id
from .today import Today
from .updates import Updates
from .widgets import CompassRose, ElidedLabel, StackingBox, TemperatureHud

APP_NAME = "MP Tempest"
ROOT = Path(__file__).resolve().parent.parent

# Full is everything; Compact has a smaller temperature and compass, and no pressure, rain rate or status bar.
LAYOUTS = (("full", "&Full", "Ctrl+Shift+1"),
           ("compact", "&Compact", "Ctrl+Shift+2"))
# First-time sizes; wider if the font needs it for labels beside their values
DEFAULT_SIZES = {"full": QSize(270, 560), "compact": QSize(190, 376)}

CALM_MS = 0.1              # below this (m/s) the station's direction means nothing
LIVE_WIND_S = 15           # no live wind for this long: use the regular report's average

MINIMIZE_MS = 100          # for the window manager to finish minimizing, before looking at how
TRAY_WAIT_S = 20           # at login the panel can start after us: wait this long for its tray

OK_COLOR = GOOD_COLOR.name()
ERR_COLOR = BAD_COLOR.name()


class MainWindow(QMainWindow):
    closed = pyqtSignal()

    def __init__(self, settings: Settings, theme: ThemeManager | None = None):
        super().__init__()
        self.settings = settings
        self.theme = theme
        self.port_override: tuple[int, int] | None = None      # (saved port, --port)
        self.updates = Updates(self, lambda: self.settings, APP_NAME, __version__, __url__)
        self.station = Station(self)             # the hub on this network
        self.online = OnlineStation(self)        # Tempest's servers
        for src in (self.station, self.online):
            src.wind.connect(self._on_wind)
            src.observation.connect(self._on_observation)
            src.connected_changed.connect(self._on_connected_changed)
            src.problem_changed.connect(self._show_connection)
        self.today = Today.from_json(settings.today_json)
        self.obs: Observation | None = None
        self.wind: Wind | None = None
        self._live_wind_at: float | None = None
        self._layout: str | None = None
        self._narrow = False                   # labels above their values
        self.tray = tray.Tray(APP_NAME, self)
        self.tray.toggle_window.connect(self.toggle_window)
        self.tray.quit.connect(self.close)
        self._closed = False
        self.in_tray = False
        self._tray_geometry = ""               # the window's place while it's hidden, base64
        self._build_ui()
        self._build_menus()
        self.act_top.setChecked(settings.always_on_top)
        self.set_theme(settings.theme)
        self.set_layout(settings.layout)
        self._check_midnight()                 # the saved totals may be yesterday's
        self._show_connection()
        self.refresh()
        self._midnight = QTimer(self, interval=10_000)         # so yesterday's rain doesn't linger
        self._midnight.timeout.connect(self._check_midnight)
        self._midnight.start()

    # ---- building -------------------------------------------------------------
    def _build_ui(self) -> None:
        canvas = QWidget()
        canvas.setObjectName("canvas")
        canvas.setStyleSheet(f"#canvas {{ background: {BG_COLOR.name()}; }}")
        canvas.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        canvas.customContextMenuRequested.connect(self._context_menu)
        self.setCentralWidget(canvas)

        self.temp = TemperatureHud([("temp", "Outside", 2.6)])
        self.temp.sample("temp", "100.8 °F")
        self.temp.set_show_dot(True)
        self.humidity = StackingBox("Humidity", "100 %")
        self.pressure = StackingBox("Pressure", "1088.8 hPa")
        self.rain = StackingBox("Rain today", "88.88 in")
        self.rain.setToolTip("Rain since midnight, while MP Tempest was running")
        self.rate = StackingBox("Rain rate", "88.88 in/h")
        self.rate.setToolTip("Rain per hour, from the last minute's rain")
        self.speed = StackingBox("Wind", "188 km/h")
        self.speed.setToolTip("Wind speed now, updated every 3 seconds")
        self.gust = StackingBox("Peak gust", "188 km/h")
        self.gust.setToolTip("Highest gust since midnight, while MP Tempest was running")
        self.compass = CompassRose()
        self.compass.setToolTip("The arrow is where the wind comes from, pointing the way it blows")
        self.boxes = (self.humidity, self.pressure, self.rain, self.rate, self.speed, self.gust)
        self.outer = QVBoxLayout(canvas)
        for w in (self.temp, *self.boxes):
            self.outer.addWidget(w)
        self.outer.addWidget(self.compass, 1)

        sb = self.statusBar()
        sb.setSizeGripEnabled(False)
        sb.setContentsMargins(8, 0, 8, 0)
        sb.setStyleSheet(f"QStatusBar {{ background: {BG_COLOR.name()}; }} "
                         "QStatusBar::item { border: none; } "
                         f"QLabel {{ color: {DIM_TEXT.name()}; }}")
        self.st_msg = ElidedLabel()
        self.conn_label = QLabel()
        sb.addWidget(self.st_msg, 1)
        sb.addPermanentWidget(self.conn_label)

    def _build_menus(self) -> None:
        mb = self.menuBar()
        m = mb.addMenu("&Main")
        a = m.addAction("&Setup…", self.open_setup)
        a.setShortcut(QKeySequence("Ctrl+,"))
        a = m.addAction("Re&connect", self.start)
        a.setShortcut(QKeySequence("Ctrl+Shift+R"))
        a = m.addAction("&Minimize to tray", self.minimize_to_tray)
        a.setShortcut(QKeySequence("Ctrl+M"))
        m.addSeparator()
        a = m.addAction("&Quit", self.close)
        a.setShortcut(QKeySequence.StandardKey.Quit)

        v = mb.addMenu("&View")
        lg = QActionGroup(self)
        self.layout_actions: dict[str, QAction] = {}
        for key, label, sc in LAYOUTS:
            a = QAction(label, self, checkable=True)
            a.setShortcut(QKeySequence(sc))
            a.triggered.connect(lambda _=False, k=key: self.set_layout(k))
            lg.addAction(a)
            v.addAction(a)
            self.layout_actions[key] = a
        v.addSeparator()
        self.act_top = QAction("Always on &top", self, checkable=True)
        self.act_top.triggered.connect(self.set_on_top)
        v.addAction(self.act_top)
        v.addSeparator()
        t = v.addMenu("T&heme")
        tg = QActionGroup(self)
        self.theme_actions: dict[str, QAction] = {}
        for key, label in THEMES:
            a = QAction(label, self, checkable=True)
            a.triggered.connect(lambda _=False, k=key: self.set_theme(k))
            tg.addAction(a)
            t.addAction(a)
            self.theme_actions[key] = a

        h = mb.addMenu("&Help")
        a = h.addAction("&User guide", self.show_help)
        a.setShortcut(QKeySequence.StandardKey.HelpContents)
        h.addSeparator()
        h.addAction("Check for &updates…", self.updates.check_now)
        h.addAction(f"&About {APP_NAME}", self.about)

    def _context_menu(self, pos) -> None:
        menu = QMenu(self)
        for key, *_ in LAYOUTS:
            menu.addAction(self.layout_actions[key])
        menu.addSeparator()
        menu.addAction(self.act_top)
        menu.addAction("Minimize to tray", self.minimize_to_tray)
        menu.addAction("Setup…", self.open_setup)
        menu.exec(self.centralWidget().mapToGlobal(pos))

    # ---- layouts --------------------------------------------------------------
    def set_layout(self, key: str) -> None:
        if key not in self.layout_actions:
            key = "full"
        if self._layout is not None and self._layout != key:
            self._remember_size(self._layout)
        self._layout = self.settings.layout = key
        full = key == "full"
        self.rate.setVisible(full)
        self.pressure.setVisible(full)
        self.statusBar().setVisible(full)
        self.compass.set_compact(not full)
        self.outer.setSpacing(6 if full else 4)
        m = 8 if full else 5
        self.outer.setContentsMargins(m, m, m, m)
        self._fit_width()
        self.layout_actions[key].setChecked(True)
        # let the layouts settle before sizing the window to them
        QTimer.singleShot(0, lambda: self._size_for_layout(key))

    def _wide_width(self) -> int:
        """The window width that has room for every label beside its value."""
        m = self.outer.contentsMargins()
        return max(b.wide_width() for b in self.boxes if not b.isHidden()) + m.left() + m.right()

    def _fit_width(self) -> None:
        """Too narrow for a label beside its value: put the labels above, and use the small
        temperature. All the boxes change together, so they stay alike."""
        narrow = self.width() < self._wide_width()
        for b in self.boxes:
            b.set_stacked(narrow)
        self.temp.set_horizontal(narrow or self._layout != "full", 1.7)
        if narrow != self._narrow:
            self._narrow = narrow
            self._show_connection()

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        self._fit_width()

    def _size_for_layout(self, key: str) -> None:
        """Only the size changes: the window stays where it is. It never gets smaller than
        its contents, and opens at the size this layout last had."""
        if key != self._layout:
            return
        if self.isMaximized():
            self.showNormal()
        self.centralWidget().layout().activate()
        size = Settings.qsettings().value(f"size/{key}")
        if not isinstance(size, QSize):
            size = DEFAULT_SIZES[key].expandedTo(QSize(self._wide_width(), 0))
        # the width first: it decides whether the labels stack, and so the least height
        self.resize(max(size.width(), self.minimumSizeHint().width()), self.height())
        self.centralWidget().layout().activate()
        self.resize(size.expandedTo(self.minimumSizeHint()))

    def _remember_size(self, key: str) -> None:
        size = self.normalGeometry().size() if self.isMaximized() else self.size()
        Settings.qsettings().setValue(f"size/{key}", size)

    def restore_session(self) -> None:
        if self.settings.window_geometry:
            self.restoreGeometry(QByteArray.fromBase64(self.settings.window_geometry.encode("ascii")))

    # ---- the station ----------------------------------------------------------
    @property
    def source(self) -> Source:
        """Where the readings come from now, as chosen in Setup."""
        return self.online if self.settings.source == "online" else self.station

    def start(self) -> None:
        """Listen (again), forgetting the last readings: they may be another station's."""
        self.obs = self.wind = self._live_wind_at = None
        if self.source is self.online:
            self.station.stop()
            self.online.start(self.settings.station_id, online.get_token())
        else:
            self.online.stop()
            self.station.start(self.settings.port, self.settings.station)
        self._show_connection()
        self.refresh()

    def _on_connected_changed(self, _on: bool) -> None:
        self._show_connection()
        self.refresh()

    def _show_connection(self) -> None:
        st = self.source
        local = st is self.station
        if st.is_connected:
            text, color = "● Connected", OK_COLOR
            message = st.serial
            if local:
                tip = f"Hearing {st.serial}" + (f" through the hub at {st.sender}" if st.sender else "")
            else:
                name = f" ({st.name})" if st.name else ""
                tip = f"Getting {st.serial} from Tempest's servers: station {st.station_id}{name}"
        else:
            text, color = "○ Not connected", ERR_COLOR
            waiting = "Listening …" if local else "Connecting …"
            message = st.problem or (f"Lost {st.serial}" if self.wind or self.obs else waiting)
            wanted = self.settings.station or "a Tempest hub"
            tip = st.problem or (f"Listening for {wanted} on UDP port {st.port}" if local else
                                 f"Connecting to Tempest's servers for station {st.station_id}")
        self.conn_label.setText(text[0] if self._narrow else text)      # just the dot; see the tooltip
        self.conn_label.setStyleSheet(f"color: {color};")
        self.conn_label.setToolTip(tip)
        self.st_msg.setText(message)
        self.temp.set_status(GOOD_COLOR if st.is_connected else BAD_COLOR, tip)
        self.tray.name = with_profile(APP_NAME)
        self.setWindowTitle(with_profile(f"{APP_NAME} — {st.serial}" if st.serial else APP_NAME))

    def _on_wind(self, w: Wind) -> None:
        self._live_wind_at = time.monotonic()
        self.wind = w
        if self.today.add_wind(w):
            self.settings.save_today(self.today.to_json())
        self.refresh()

    def _on_observation(self, o: Observation) -> None:
        if self.today.add_observation(o):
            self.settings.save_today(self.today.to_json())
        if self.obs is None or o.epoch >= self.obs.epoch:      # not a late, older report
            self.obs = o
            quiet = self._live_wind_at is None or time.monotonic() - self._live_wind_at > LIVE_WIND_S
            if quiet and o.wind_avg is not None:               # on a low battery the live wind stops
                self.wind = Wind(o.serial, o.epoch, o.wind_avg, o.direction)
        self.refresh()

    def _check_midnight(self) -> None:
        if self.today.date and self.today.roll():
            self.settings.save_today(self.today.to_json())
            self.refresh()

    def refresh(self) -> None:
        """Show the latest readings, greyed when the station isn't being heard. Today's rain
        and peak gust are kept from the last run, so they show before the first report."""
        u, live, o, w = self.settings.units, self.source.is_connected, self.obs, self.wind

        def color(c, value):
            return c if live and value is not None else OFFLINE

        temp = o.temperature if o else None
        self.temp.set("temp", units.temperature(temp, u), color(FORWARD_COLOR, temp))
        hum = o.humidity if o else None
        self.humidity.set(units.humidity(hum), color(TEXT_COLOR, hum))
        elevation = self.settings.elevation
        pressure = units.sea_level(o.pressure, elevation) if o else None
        self.pressure.set(units.pressure(pressure, u), color(TEXT_COLOR, pressure))
        self.pressure.setToolTip("Barometric pressure, adjusted to sea level" if elevation else
                                 "Pressure at the station. For sea level, set its elevation in Setup.")
        rate = o.rain_rate() if o else None
        self.rate.set(units.rain_rate(rate, u), color(TEXT_COLOR, rate))
        rain = self.today.rain if self.today.date else None
        self.rain.set(units.rain(rain, u), color(TEXT_COLOR, rain))
        self.gust.set(units.speed(self.today.gust, u), color(TEXT_COLOR, self.today.gust))
        speed = w.speed if w else None
        self.speed.set(units.speed(speed, u), color(REFLECTED_COLOR, speed))
        self.compass.set(w.direction if w else None, calm=speed is not None and speed < CALM_MS,
                         dim=not live)
        wind = self.speed.value
        if speed is not None and self.compass.text()[0] != units.NONE:
            wind = "calm" if self.compass.calm else f"{wind} from {self.compass.text()[0]}"
        lines = [f"Outside: {units.temperature(temp, u)}", f"Humidity: {self.humidity.value}",
                 f"Pressure: {self.pressure.value}",
                 f"Rain today: {self.rain.value}", f"Wind: {wind}", f"Peak gust: {self.gust.value}"]
        if not live:
            lines.append("Not connected")
        self.tray.set(units.degrees(temp, u), color(FORWARD_COLOR, temp), lines)

    # ---- the tray -------------------------------------------------------------
    def changeEvent(self, e) -> None:
        """The title bar's minimize button: to the tray, off the taskbar."""
        super().changeEvent(e)
        if e.type() != QEvent.Type.WindowStateChange:
            return
        self.tray.set_open(self._on_screen())
        if self.isMinimized() and not e.oldState() & Qt.WindowState.WindowMinimized:
            QTimer.singleShot(MINIMIZE_MS, self._minimized)

    def showEvent(self, e) -> None:
        super().showEvent(e)
        self.tray.set_open(self._on_screen())

    def _on_screen(self) -> bool:
        """False also on another workspace, where some window managers say it's minimized."""
        return self.isVisible() and not self.isMinimized()

    def toggle_window(self) -> None:
        """A click on the tray icon. An open Setup or message goes to the front instead: hiding
        the window behind it would leave it on its own."""
        dialog = QApplication.activeModalWidget()
        if dialog is not None:
            dialog.raise_()
            dialog.activateWindow()
        elif self._on_screen():
            self.minimize_to_tray()
        else:
            self.show_from_tray()

    def _minimized(self) -> None:
        if self.settings.minimize_to_tray and self.isMinimized() and self.isVisible() and tray.available() \
                and minimized.by_user(window_id(self)):
            self.minimize_to_tray()

    def minimize_to_tray(self) -> None:
        """Hide the window, leaving just the tray icon, which brings it back."""
        if not tray.available():
            self.st_msg.setText("This desktop has no system tray")
            self.showMinimized()
            return
        self._tray_geometry = self._geometry_text()
        self._remember_size(self._layout)
        self.in_tray = True
        self.tray.icon.show()
        self.hide()
        self.tray.set_open(False)

    def show_from_tray(self) -> None:
        if self.in_tray and self._tray_geometry:       # some window managers forget it
            self.restoreGeometry(QByteArray.fromBase64(self._tray_geometry.encode("ascii")))
        self.in_tray = False
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()

    def start_in_tray(self, wait: float = TRAY_WAIT_S) -> None:
        """Start as the icon alone."""
        self.in_tray = True
        self._tray_geometry = self.settings.window_geometry
        self.show_tray_icon(wait)

    def show_tray_icon(self, wait: float = TRAY_WAIT_S) -> None:
        """The icon stays while the program runs. With no tray after ``wait`` seconds, show the
        window: otherwise there would be no way to reach the program."""
        if self._closed:
            return
        if tray.available():
            self.tray.icon.show()
        elif wait > 0:
            QTimer.singleShot(1000, lambda: self.show_tray_icon(wait - 1))
        elif self.in_tray:
            self.show_from_tray()

    def _geometry_text(self) -> str:
        return bytes(self.saveGeometry().toBase64()).decode("ascii")

    # ---- actions --------------------------------------------------------------
    def open_setup(self) -> None:
        dlg = SetupDialog(self.settings, self, self.station.heard)
        if dlg.exec():
            token = dlg.token_changed()
            dlg.apply_token()
            self.apply_setup(dlg.result_settings(), reconnect=token and dlg.source.currentData() == "online")
            try:
                dlg.apply_autostart()
            except OSError as e:
                QMessageBox.warning(self, APP_NAME, f"Start at login couldn't be changed:\n{e}")

    def apply_setup(self, new: Settings, reconnect: bool = False) -> None:
        """``reconnect``: start again even if no setting of the connection changed (a new token)."""
        old, self.settings = self.settings, new
        # the dialog worked on a copy: rain that fell while it was open is in the old one
        new.today_json = self.today.to_json()
        self.set_theme(new.theme)
        self._save_settings()
        if reconnect or (new.source, new.port, new.station, new.station_id) != \
                (old.source, old.port, old.station, old.station_id):
            self.start()
        else:
            self.refresh()

    def _save_settings(self) -> None:
        """Save everything, except a --port that was for this run only."""
        port = self.settings.port
        if self.port_override and port == self.port_override[1]:
            self.settings.port = self.port_override[0]
        self.settings.save()
        self.settings.port = port

    def set_on_top(self, on: bool) -> None:
        self.settings.always_on_top = on
        geo = self.saveGeometry()
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, on)
        self.restoreGeometry(geo)
        self.show()

    def set_theme(self, key: str) -> None:
        """Light, dark or follow the desktop, for the menus, dialogs and title bar."""
        if key not in self.theme_actions:
            key = "system"
        self.settings.theme = key
        self.theme_actions[key].setChecked(True)
        if self.theme is not None and self.theme.mode != key:
            self.theme.set_mode(key)

    def show_help(self) -> None:
        show_user_guide(self, ROOT / "docs" / "USER_GUIDE.md", f"{APP_NAME} — User Guide")

    def about(self) -> None:
        show_about(self, APP_NAME, __version__,
                   "Shows the weather from a Tempest station, heard directly from its hub "
                   "or from Tempest's servers.",
                   __author__, __url__)

    def closeEvent(self, e) -> None:
        self._closed = True
        self._midnight.stop()
        self.station.stop()
        self.online.stop()
        self.tray.icon.hide()
        if self.in_tray:
            self.in_tray = False
            self.settings.window_geometry = self._tray_geometry
        else:
            self._remember_size(self._layout)
            self.settings.window_geometry = self._geometry_text()
        self.settings.today_json = self.today.to_json()
        self._save_settings()
        super().closeEvent(e)
        self.closed.emit()


def set_identity(app: QApplication) -> None:
    """Names for QSettings, the desktop file and the window icon. No display name: Qt
    adds it to the end of every window title that doesn't already end with it, which
    would double "MP Tempest — <station>" (see MP-STYLE, Naming)."""
    app.setOrganizationName("mp-tempest")
    app.setApplicationName("mp-tempest")
    app.setDesktopFileName("mp-tempest")


def main(port: int | None = None) -> int:
    """``port`` (from --port) overrides the saved one for this run only."""
    app = QApplication(sys.argv)
    set_identity(app)
    icon = QIcon.fromTheme("mp-tempest")
    if icon.isNull():                    # running from the source tree, not installed
        icon = QIcon(str(ROOT / "data" / "mp-tempest.svg"))
    app.setWindowIcon(icon)
    settings = Settings.load()
    override = (settings.port, port) if port and port != settings.port else None
    if override:
        settings.port = port
    theme = ThemeManager(app)
    theme.set_mode(settings.theme)
    w = MainWindow(settings, theme)
    w.port_override = override
    w.restore_session()
    if settings.always_on_top:
        w.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
    # Closing Setup or the user guide while the window is in the tray mustn't end the program
    app.setQuitOnLastWindowClosed(False)
    w.closed.connect(app.exit)
    if settings.start_in_tray:
        w.start_in_tray()
    else:
        w.show()
        w.show_tray_icon()
    w.start()
    w.updates.start()
    return app.exec()
