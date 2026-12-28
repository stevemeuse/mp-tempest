"""The window: what the readings look like, both layouts, Setup and what is saved."""

import time
import unittest
from unittest import mock

from PyQt6.QtWidgets import QSystemTrayIcon

from tests import APP
from tests.fake_hub import SERIAL, obs_st, rapid_wind
from tests.test_online import DEVICE, OBS_ST
from tempest import minimized, online, tray
from tempest.app import MainWindow
from tempest.online import OnlineStation
from tempest.settings import Settings
from tempest.setup_dialog import SetupDialog
from tempest.style import FORWARD_COLOR, OFFLINE
from tempest.today import Today, local_date


def settle():
    for _ in range(5):
        APP.processEvents()


class WindowTests(unittest.TestCase):
    def setUp(self):
        Settings.qsettings().clear()

    def window(self, **kw) -> MainWindow:
        w = MainWindow(Settings(**{"port": 0, **kw}))
        self.addCleanup(w.close)
        w.show()
        w.start()
        settle()
        return w

    @staticmethod
    def temp(w):
        return w.temp.rows[0][3:5]

    def test_before_anything_is_heard(self):
        w = self.window()
        self.assertEqual(self.temp(w)[0], "—")
        for box in (w.humidity, w.rain, w.rate, w.speed, w.gust):
            self.assertEqual(box.value, "—")
        self.assertIn("Not connected", w.conn_label.text())
        self.assertEqual(w.windowTitle(), "MP Tempest")

    def test_shows_the_readings(self):
        w = self.window()
        w.station.handle(rapid_wind(5, 42))
        w.station.handle(obs_st(temp=9.21, humidity=95.57, rain=0.254, gust=10))
        self.assertEqual(self.temp(w), ["48.6 °F", FORWARD_COLOR])
        self.assertEqual([b.value for b in (w.humidity, w.rain, w.rate, w.speed, w.gust)],
                         ["96 %", "0.01 in", "0.60 in/h", "11 mph", "22 mph"])
        self.assertEqual(w.compass.text(), ("NE", "42°"))
        self.assertIn("Connected", w.conn_label.text())
        self.assertEqual(w.windowTitle(), f"MP Tempest — {SERIAL}")

    def test_live_wind_wins_over_the_minute_average(self):
        w = self.window()
        w.station.handle(rapid_wind(5, 42))
        w.station.handle(obs_st(avg=1, direction=200))
        self.assertEqual(w.wind.direction, 42)
        w._live_wind_at -= 60                                # the live wind has stopped
        w.station.handle(obs_st(avg=1, direction=200, epoch=time.time() + 60))
        self.assertEqual((w.wind.speed, w.wind.direction), (1, 200))

    def test_calm_has_no_direction(self):
        w = self.window()
        w.station.handle(rapid_wind(0, 0))
        self.assertEqual(w.compass.text(), ("Calm", ""))
        w.compass.grab()

    def test_quiet_station_greys_the_last_reading(self):
        w = self.window()
        w.station.handle(obs_st(temp=20))
        w.station._last -= 1000
        w.station.check_silence()
        self.assertEqual(self.temp(w), ["68.0 °F", OFFLINE])
        self.assertTrue(w.compass.dim)
        self.assertEqual(w.st_msg.text(), f"Lost {SERIAL}")

    def test_port_problem_is_shown(self):
        w = self.window()
        w.station._set_problem("Can't listen on UDP port 50222: in use")
        self.assertIn("in use", w.st_msg.text())
        self.assertIn("in use", w.temp.toolTip())

    def test_layouts(self):
        w = self.window()
        w.station.handle(obs_st())
        for key in ("compact", "full", "compact"):
            with self.subTest(layout=key):
                w.set_layout(key)
                settle()
                full = key == "full"
                self.assertEqual(w.rate.isVisible(), full)
                self.assertEqual(w.pressure.isVisible(), full)
                self.assertEqual(w.statusBar().isVisible(), full)
                for part in (w.temp, w.humidity, w.rain, w.speed, w.gust, w.compass):
                    self.assertTrue(part.isVisible())
                self.assertGreater(w.height(), w.width())            # upright
                self.assertFalse(w.grab().isNull())
        self.assertEqual(Settings(layout="nonsense").layout, "nonsense")
        self.assertEqual(self.window(layout="nonsense").settings.layout, "full")

    def test_narrow_window_puts_labels_above_values(self):
        for layout in ("full", "compact"):
            with self.subTest(layout=layout):
                w = self.window(layout=layout)
                w.station.handle(obs_st())
                settle()
                wide = w.width()
                self.assertFalse(w.humidity.stacked)
                w.resize(10, w.height())                     # as narrow as it goes
                settle()
                self.assertTrue(all(b.stacked for b in w.boxes))
                self.assertLess(w.width(), wide)
                for part in (w.temp, w.humidity, w.gust, w.compass):
                    self.assertGreaterEqual(part.height(), part.minimumSizeHint().height())
                    self.assertGreaterEqual(part.width(), part.minimumSizeHint().width())
                self.assertFalse(w.grab().isNull())
                narrowest = w.width()
                w.station._last -= 1000                      # losing the station doesn't widen it
                w.station.check_silence()
                settle()
                self.assertEqual((w.width(), w.conn_label.text()), (narrowest, "○"))
                w.resize(wide, w.height())
                settle()
                self.assertFalse(any(b.stacked for b in w.boxes))

    def test_first_window_fits_a_large_font(self):
        """A fixed first size opened with the labels already stacked where fonts are wider."""
        saved = APP.font()
        self.addCleanup(APP.setFont, saved)
        big = APP.font()
        big.setPointSizeF(saved.pointSizeF() * 1.8)
        APP.setFont(big)
        for layout in ("full", "compact"):
            with self.subTest(layout=layout):
                self.assertFalse(self.window(layout=layout).humidity.stacked)

    def test_each_layout_keeps_its_size(self):
        w = self.window()
        w.resize(400, 800)
        w.set_layout("compact")
        settle()
        self.assertLess(w.height(), 800)
        w.set_layout("full")
        settle()
        self.assertEqual((w.width(), w.height()), (400, 800))

    def test_today_survives_a_restart(self):
        w = self.window()
        w.station.handle(obs_st(rain=2.54, gust=10))
        s = Settings.load()                                  # saved at once, not on closing
        self.assertAlmostEqual(Today.from_json(s.today_json).rain, 2.54)
        w2 = MainWindow(s)
        self.addCleanup(w2.close)
        self.assertEqual((w2.rain.value, w2.gust.value), ("0.10 in", "22 mph"))

    def test_yesterdays_totals_are_not_shown(self):
        old = Today(local_date(time.time() - 2 * 86400), SERIAL, 50.0, 30.0, 1)
        w = self.window(today_json=old.to_json())
        self.assertEqual((w.rain.value, w.gust.value), ("0.00 in", "—"))

    def test_midnight(self):
        w = self.window()
        w.station.handle(obs_st(rain=2.54))
        with mock.patch("tempest.today.local_date", return_value="2999-01-01"):
            w._check_midnight()
        self.assertEqual(w.rain.value, "0.00 in")

    def test_setup_round_trip(self):
        d = SetupDialog(Settings(units="metric", station="ST-9"), heard=["ST-1"])
        self.assertEqual([d.station.itemData(i) for i in range(d.station.count())], ["", "ST-1", "ST-9"])
        self.assertEqual((d.station.currentData(), d.units.currentData()), ("ST-9", "metric"))
        d.units.setCurrentIndex(d.units.findData("us"))
        d.station.setCurrentIndex(0)
        s = d.result_settings()
        self.assertEqual((s.units, s.station, s.port), ("us", "", 50222))

    def test_pressure_follows_the_elevation(self):
        w = self.window()
        w.station.handle(obs_st())                           # 1010 hPa
        self.assertEqual(w.pressure.value, "29.83 in")
        w.settings.elevation = 100.0
        w.refresh()
        self.assertEqual(w.pressure.value, "30.18 in")
        self.assertIn("sea level", w.pressure.toolTip())

    def test_elevation_in_feet_or_metres(self):
        d = SetupDialog(Settings(elevation=100.0))
        self.assertEqual((d.elevation.value(), d.elevation.suffix()), (328, " ft"))
        self.assertEqual(d.result_settings().elevation, 100.0)          # untouched: not rounded
        d.units.setCurrentIndex(d.units.findData("metric"))
        self.assertEqual((d.elevation.value(), d.elevation.suffix()), (100, " m"))
        d.elevation.setValue(250)
        d.units.setCurrentIndex(d.units.findData("us"))
        self.assertEqual(d.elevation.value(), 820)
        self.assertEqual(d.result_settings().elevation, 250)

    def test_new_units_apply_without_reconnecting(self):
        w = self.window()
        w.station.handle(obs_st(temp=20, rain=1))
        dlg = SetupDialog(w.settings)
        dlg.port.setMinimum(0)
        dlg.port.setValue(0)
        new = dlg.result_settings()
        new.units = "metric"
        w.station.handle(obs_st(temp=20, rain=1, epoch=time.time() + 60))     # rain while Setup is open
        w.apply_setup(new)
        self.assertEqual(self.temp(w)[0], "20.0 °C")
        self.assertTrue(w.station.is_connected)
        self.assertAlmostEqual(Today.from_json(Settings.load().today_json).rain, 2)

    def test_minimize_to_tray_and_back(self):
        w = self.window()
        w.resize(400, 700)               # with a title bar, still inside the 800 px test screen
        settle()
        size = w.size()
        with mock.patch.object(tray, "available", return_value=True):
            w.minimize_to_tray()
        self.assertFalse(w.isVisible())
        self.assertTrue(w.tray.icon.isVisible())
        w.station.handle(rapid_wind(5, 42))                  # still listening
        w.station.handle(obs_st(temp=9.21, rain=2.54))
        self.assertEqual(w.tray._shown[0], "49")
        lines = [a.text() for a in w.tray.readings]
        self.assertIn("Outside: 48.6 °F", lines)
        self.assertIn("Wind: 11 mph from NE", lines)
        self.assertIn("Rain today: 0.10 in", w.tray.icon.toolTip())
        w.tray.toggle_window.emit()
        settle()
        self.assertTrue(w.isVisible())
        self.assertTrue(w.tray.icon.isVisible())             # it stays
        self.assertEqual(w.size(), size)

    def test_tray_icon_click_shows_and_hides(self):
        w = self.window()
        click = QSystemTrayIcon.ActivationReason.Trigger
        with mock.patch.object(tray, "available", return_value=True), \
                mock.patch.object(tray.sys, "platform", "linux"):
            w.show_tray_icon()
            self.assertTrue(w.tray.icon.isVisible() and w.isVisible())
            for visible, label in ((False, "Show &window"), (True, "Hide &window"), (False, "Show &window")):
                w.tray._clicked_at = float("-inf")
                w.tray.icon.activated.emit(click)
                settle()
                self.assertEqual(w.isVisible(), visible)
                self.assertEqual(w.tray._toggle.text(), label)
                self.assertTrue(w.tray.icon.isVisible())
            w.tray._clicked_at = float("-inf")
            w.tray.icon.activated.emit(click)                # a double-click counts once
            w.tray.icon.activated.emit(click)
            w.tray.icon.activated.emit(QSystemTrayIcon.ActivationReason.DoubleClick)
            self.assertTrue(w.isVisible())

    def test_tray_icon_click_restores_from_the_taskbar_where_it_is_now(self):
        w = self.window(minimize_to_tray=False)
        with mock.patch.object(tray, "available", return_value=True):
            w.minimize_to_tray()
            w.toggle_window()
            w.resize(420, 690)                               # since it was last in the tray
            settle()
            w.showMinimized()
            settle()
            self.assertEqual(w.tray._toggle.text(), "Show &window")
            w.toggle_window()
            settle()
        self.assertTrue(w.isVisible() and not w.isMinimized())
        self.assertEqual((w.width(), w.height()), (420, 690))

    def test_tray_icon_click_with_setup_open(self):
        w = self.window()
        dlg = SetupDialog(w.settings, w)
        self.addCleanup(dlg.close)
        dlg.open()
        with mock.patch.object(tray, "available", return_value=True):
            w.toggle_window()
        self.assertTrue(w.isVisible() and dlg.isVisible())

    def test_minimize_button(self):
        for on, has_tray in ((True, True), (False, True), (True, False)):
            with self.subTest(setting=on, tray=has_tray), \
                    mock.patch.object(tray, "available", return_value=has_tray):
                w = self.window(minimize_to_tray=on)
                size = w.size()
                w.showMinimized()                            # as the title bar's button does
                w._minimized()                               # what the timer does
                settle()
                self.assertEqual(w.in_tray, on and has_tray)
                self.assertEqual(w.isVisible(), not w.in_tray)       # visible: on the taskbar
                w.show_from_tray()
                settle()
                self.assertTrue(w.isVisible() and not w.isMinimized())
                self.assertEqual(w.size(), size)

    def test_switching_workspace_is_not_minimizing(self):
        w = self.window()
        with mock.patch.object(tray, "available", return_value=True), \
                mock.patch.object(minimized, "by_user", return_value=False):
            w.showMinimized()                                # all Qt says on another workspace
            w._minimized()
        self.assertFalse(w.in_tray)
        self.assertTrue(w.isVisible())

    def test_no_tray_keeps_the_window_reachable(self):
        w = self.window()
        with mock.patch.object(tray, "available", return_value=False):
            w.minimize_to_tray()
            self.assertTrue(w.isVisible())                   # only minimized
            w2 = MainWindow(Settings(port=0))
            self.addCleanup(w2.close)
            w2.start_in_tray(wait=5)
            self.assertFalse(w2.isVisible())                 # the panel may still be starting
            w2.start_in_tray(wait=0)
            self.assertTrue(w2.isVisible())

    def test_start_in_tray_then_quit(self):
        w = self.window()
        w.close()
        place = Settings.load().window_geometry
        w = MainWindow(Settings.load())
        w.settings.port = 0
        closed = []
        w.closed.connect(lambda: closed.append(1))
        w.restore_session()
        with mock.patch.object(tray, "available", return_value=True):
            w.start_in_tray()
        w.start()
        settle()
        self.assertFalse(w.isVisible())
        w.station.handle(obs_st())
        w.tray.quit.emit()
        self.assertEqual(closed, [1])
        self.assertFalse(w.tray.icon.isVisible())
        self.assertEqual(Settings.load().window_geometry, place)

    def test_start_in_tray_setting(self):
        self.assertFalse(Settings().start_in_tray)
        d = SetupDialog(Settings())
        d.start_in_tray.setChecked(True)
        self.assertTrue(d.result_settings().start_in_tray)

    def test_tray_icon_text_fits(self):
        for text in ("—", "7", "49", "104", "-40"):
            with self.subTest(text=text):
                self.assertFalse(tray.temperature_icon(text, FORWARD_COLOR).isNull())

    def test_port_option_is_not_saved(self):
        w = self.window()
        w.port_override = (50222, 0)
        w.close()
        self.assertEqual(Settings.load().port, 50222)

    # ---- online ---------------------------------------------------------------
    def online_window(self) -> MainWindow:
        online.set_token("abc")
        self.addCleanup(online.set_token, "")
        with mock.patch.object(OnlineStation, "_connect"):        # no real network in tests
            return self.window(source="online", station_id="1234")

    def test_local_is_the_default(self):
        self.assertEqual(Settings().source, "local")
        w = self.window()
        self.assertIs(w.source, w.station)

    def test_online_without_a_token(self):
        w = self.window(source="online", station_id="1234")
        self.assertIn("No access token", w.st_msg.text())
        self.assertIn("Not connected", w.conn_label.text())
        self.assertEqual(w.station.local_port(), 0)               # not listening on the network too

    def test_online_readings(self):
        w = self.online_window()
        w.online.devices, w.online.serial, w.online.name = {DEVICE: SERIAL}, SERIAL, "Back yard"
        w.online.handle(OBS_ST)
        self.assertEqual(self.temp(w), ["83.8 °F", FORWARD_COLOR])
        self.assertIn("Connected", w.conn_label.text())
        self.assertIn("Tempest's servers: station 1234 (Back yard)", w.conn_label.toolTip())

    def test_setup_shows_the_rows_for_the_source(self):
        d = SetupDialog(Settings())
        self.assertEqual(d.source.currentData(), "local")
        self.assertTrue(d.conn_form.isRowVisible(d.port))
        self.assertFalse(d.conn_form.isRowVisible(d.token))
        d.source.setCurrentIndex(d.source.findData("online"))
        self.assertFalse(d.conn_form.isRowVisible(d.port))
        self.assertTrue(d.conn_form.isRowVisible(d.station_id))
        self.assertTrue(d.conn_form.isRowVisible(d.token))
        self.assertTrue(d.conn_form.isRowVisible(d.elevation))

    def test_setup_notes_are_not_cut_off(self):
        d = SetupDialog(Settings(source="online"))
        self.addCleanup(d.close)
        d.show()
        settle()
        n = d.online_note
        self.assertGreaterEqual(n.height(), n.heightForWidth(n.width()))

    def test_setup_online_round_trip(self):
        self.addCleanup(online.set_token, "")
        d = SetupDialog(Settings())
        d.source.setCurrentIndex(d.source.findData("online"))
        d.station_id.setText("154689")
        d.token.setText(" secret ")
        self.assertTrue(d.token_changed())
        d.apply_token()
        s = d.result_settings()
        self.assertEqual((s.source, s.station_id), ("online", "154689"))
        self.assertEqual(online.get_token(), "secret")
        again = SetupDialog(s)
        self.assertEqual(again.token.text(), "secret")
        self.assertFalse(again.token_changed())

    def test_switching_source_reconnects(self):
        w = self.window()
        self.assertTrue(w.station.local_port())
        new = Settings(**{**vars(w.settings), "source": "online", "station_id": "1234"})
        w.apply_setup(new)
        self.assertEqual(w.station.local_port(), 0)
        self.assertIn("No access token", w.st_msg.text())
        w.apply_setup(Settings(**{**vars(new), "source": "local"}))
        self.assertTrue(w.station.local_port())
        self.assertEqual(w.online.problem, "")

    def test_new_token_reconnects(self):
        w = self.online_window()
        with mock.patch.object(w, "start") as start:
            w.apply_setup(Settings(**vars(w.settings)))
            start.assert_not_called()
            w.apply_setup(Settings(**vars(w.settings)), reconnect=True)
            start.assert_called_once()


if __name__ == "__main__":
    unittest.main()
