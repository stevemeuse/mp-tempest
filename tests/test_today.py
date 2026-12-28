"""Rain and peak gust since midnight, and the values as text."""

import time
import unittest

from tempest import units
from tempest.station import Observation, Wind
from tempest.today import Today, local_date

NOON = int(time.mktime((2026, 6, 1, 12, 0, 0, 0, 0, -1)))
DAY = 86400


def obs(epoch, rain=0.0, gust=1.0, serial="A"):
    return Observation(serial, epoch, rain=rain, gust=gust)


class TodayTests(unittest.TestCase):
    def test_adds_up_rain_and_keeps_the_highest_gust(self):
        t = Today()
        for i, (rain, gust) in enumerate([(0.2, 5), (0.3, 9), (0, 4)]):
            t.add_observation(obs(NOON + 60 * i, rain, gust))
        self.assertAlmostEqual(t.rain, 0.5)
        self.assertEqual(t.gust, 9)

    def test_a_report_counts_once(self):
        t = Today()
        self.assertTrue(t.add_observation(obs(NOON, 0.2)))
        self.assertFalse(t.add_observation(obs(NOON, 0.2)))
        t = Today.from_json(t.to_json())                         # nor after a restart
        self.assertFalse(t.add_observation(obs(NOON, 0.2)))
        self.assertAlmostEqual(t.rain, 0.2)

    def test_new_day_starts_from_zero(self):
        t = Today()
        t.add_observation(obs(NOON, 5, 20))
        t.add_observation(obs(NOON + DAY, 0.1, 2))
        self.assertEqual((t.date, t.rain, t.gust), (local_date(NOON + DAY), 0.1, 2))
        self.assertFalse(t.add_observation(obs(NOON + 60, 9, 99)))       # late, from yesterday
        self.assertEqual((t.rain, t.gust), (0.1, 2))

    def test_midnight_without_a_report(self):
        t = Today(date="2026-06-01", serial="A", rain=3, gust=4)
        self.assertFalse(t.roll("2026-06-01"))
        self.assertTrue(t.roll("2026-06-02"))
        self.assertEqual((t.rain, t.gust), (0, None))

    def test_live_wind_raises_the_gust(self):
        t = Today()
        t.add_observation(obs(NOON, gust=5))
        self.assertFalse(t.add_wind(Wind("A", NOON + 3, 4, 0)))
        self.assertTrue(t.add_wind(Wind("A", NOON + 6, 7, 0)))
        self.assertEqual(t.gust, 7)

    def test_another_station_starts_again(self):
        t = Today()
        t.add_observation(obs(NOON, 5))
        t.add_observation(obs(NOON, 1, serial="B"))
        self.assertEqual((t.serial, t.rain), ("B", 1))

    def test_broken_clock_is_ignored(self):
        t = Today()
        self.assertFalse(t.add_observation(obs(int(time.time()) + 10 * DAY, 5)))
        self.assertEqual(t, Today())

    def test_failed_sensors_and_bad_saved_text(self):
        t = Today()
        t.add_observation(obs(NOON, None, None))
        self.assertEqual((t.rain, t.gust), (0, None))
        self.assertEqual(Today.from_json(t.to_json()), t)
        for text in ("", "x", "[]", "{}", "null", '{"date": 1}'):
            self.assertEqual(Today.from_json(text), Today())


class UnitTests(unittest.TestCase):
    def test_us(self):
        self.assertEqual(units.temperature(9.21, "us"), "48.6 °F")
        self.assertEqual(units.speed(23.61, "us"), "53 mph")
        self.assertEqual(units.rain(12.7, "us"), "0.50 in")
        self.assertEqual(units.rain_rate(14.85, "us"), "0.58 in/h")

    def test_metric(self):
        self.assertEqual(units.temperature(-0.04, "metric"), "0.0 °C")
        self.assertEqual(units.speed(10, "metric"), "36 km/h")
        self.assertEqual(units.rain(12.7, "metric"), "12.7 mm")
        self.assertEqual(units.rain_rate(14.85, "metric"), "14.8 mm/h")

    def test_pressure(self):
        self.assertEqual(units.pressure(1013.25, "us"), "29.92 in")
        self.assertEqual(units.pressure(1013.25, "metric"), "1013.2 hPa")
        self.assertEqual(units.sea_level(1004.61, 0), 1004.61)
        # the standard atmosphere: 954.61 hPa at 500 m, 898.75 at 1000 m, both 1013.25 at sea level
        self.assertAlmostEqual(units.sea_level(954.61, 500), 1013.25, delta=0.05)
        self.assertAlmostEqual(units.sea_level(898.75, 1000), 1013.25, delta=0.05)
        self.assertIsNone(units.sea_level(None, 500))

    def test_nothing(self):
        for text in (units.temperature(None, "us"), units.humidity(None), units.speed(None, "us"),
                     units.rain(None, "us"), units.pressure(None, "us"), units.rain_rate(None, "metric")):
            self.assertEqual(text, "—")

    def test_compass_points(self):
        for deg, name in ((0, "N"), (11, "N"), (12, "NNE"), (42, "NE"), (90, "E"), (225, "SW"),
                          (348, "NNW"), (349, "N"), (360, "N")):
            with self.subTest(deg=deg):
                self.assertEqual(units.compass_point(deg), name)


if __name__ == "__main__":
    unittest.main()
