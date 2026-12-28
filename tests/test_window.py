"""The window: what the readings look like, both layouts, Setup and what is saved."""

import time
import unittest
from unittest import mock

from tests import APP
from tests.fake_hub import SERIAL, obs_st, rapid_wind
from tempest.app import MainWindow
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
                self.assertLess(w.width(), wide * 0.75)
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

    def test_port_option_is_not_saved(self):
        w = self.window()
        w.port_override = (50222, 0)
        w.close()
        self.assertEqual(Settings.load().port, 50222)


if __name__ == "__main__":
    unittest.main()
