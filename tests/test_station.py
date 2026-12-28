"""The hub's packets: real ones, broken ones, and listening for them over UDP."""

import json
import socket
import time
import unittest
from pathlib import Path

from tests import APP
from tests.fake_hub import SERIAL, obs_st, rapid_wind, send
from tempest.station import Observation, Station, Wind, parse_packet

LIVE = (Path(__file__).parent / "data" / "live.jsonl").read_text(encoding="utf-8").splitlines()


def wait_for(done, seconds=5.0) -> bool:
    end = time.monotonic() + seconds
    while not done() and time.monotonic() < end:
        APP.processEvents()
        time.sleep(0.005)
    return done()


class ParseTests(unittest.TestCase):
    def test_real_packets(self):
        wind, hub, device, obs = (parse_packet(line.encode()) for line in LIVE)
        self.assertEqual(wind, [Wind(SERIAL, 1798480085, 17.67, 42)])
        self.assertEqual((hub, device), ([], []))
        self.assertEqual(obs, [Observation(SERIAL, 1798480101, wind_avg=16.02, gust=23.61, direction=42,
                                           pressure=1004.61, temperature=9.21, humidity=95.57,
                                           rain=0.247559, interval=1)])

    def test_rain_rate_allows_for_the_report_interval(self):
        self.assertAlmostEqual(parse_packet(obs_st(rain=0.5))[0].rain_rate(), 30)
        self.assertAlmostEqual(parse_packet(obs_st(rain=0.5, interval=5))[0].rain_rate(), 6)

    def test_failed_sensor_is_none(self):
        o = parse_packet(obs_st(temp=None, humidity=None, rain=None))[0]
        self.assertEqual((o.temperature, o.humidity, o.rain, o.rain_rate()), (None, None, None, None))

    def test_junk_is_ignored(self):
        for junk in (b"", b"\xff\xfe", b"hello", b"[]", b"null", b"{}", b"[" * 100_000,
                     b'{"serial_number": 5, "type": "rapid_wind", "ob": [1, 2, 3]}',
                     b'{"serial_number": "X", "type": "rapid_wind"}',
                     b'{"serial_number": "X", "type": "rapid_wind", "ob": []}',
                     b'{"serial_number": "X", "type": "rapid_wind", "ob": ["a", "b", "c"]}',
                     b'{"serial_number": "X", "type": "rapid_wind", "ob": [1798480085, NaN, 3]}',
                     b'{"serial_number": "X", "type": "rapid_wind", "ob": [1e300, 2, 3]}',
                     b'{"serial_number": "X", "type": "obs_st", "obs": 7}',
                     b'{"serial_number": "X", "type": "obs_st", "obs": [7, [], [null]]}'):
            with self.subTest(junk=junk[:60]):
                self.assertEqual(parse_packet(junk), [])

    def test_short_or_impossible_values_are_none(self):
        o = parse_packet(json.dumps({"serial_number": "X", "type": "obs_st",
                                     "obs": [[1798480101, 1, 2, 1e9]]}).encode())[0]
        self.assertEqual((o.wind_avg, o.gust, o.temperature, o.interval), (2, None, None, 1))


class ListenTests(unittest.TestCase):
    def setUp(self):
        self.st = Station()
        self.addCleanup(self.st.stop)
        self.winds, self.obs, self.links = [], [], []
        self.st.wind.connect(self.winds.append)
        self.st.observation.connect(self.obs.append)
        self.st.connected_changed.connect(self.links.append)

    def test_hears_udp(self):
        self.st.start(0)
        send(rapid_wind(4, 90), self.st.local_port())
        send(obs_st(temp=11), self.st.local_port())
        self.assertTrue(wait_for(lambda: self.winds and self.obs))
        self.assertEqual((self.winds[0].speed, self.obs[0].temperature), (4, 11))
        self.assertEqual(self.links, [True])
        self.assertEqual((self.st.serial, self.st.sender), (SERIAL, "127.0.0.1"))

    def test_stays_with_the_first_station(self):
        self.st.handle(rapid_wind(1, 0, serial="ST-A"))
        self.st.handle(rapid_wind(2, 0, serial="ST-B"))
        self.assertEqual([w.serial for w in self.winds], ["ST-A"])
        self.assertEqual(self.st.heard, ["ST-A", "ST-B"])

    def test_chosen_station(self):
        self.st.start(0, "ST-B")
        self.st.handle(rapid_wind(1, 0, serial="ST-A"))
        self.assertFalse(self.st.is_connected)
        self.st.handle(rapid_wind(2, 0, serial="ST-B"))
        self.assertEqual([w.serial for w in self.winds], ["ST-B"])

    def test_silence_disconnects(self):
        self.st.handle(rapid_wind(1, 0))
        self.st.check_silence()
        self.assertTrue(self.st.is_connected)
        self.st._last -= 151
        self.st.check_silence()
        self.assertEqual(self.links, [True, False])

    def test_slow_reports_on_a_low_battery_are_not_silence(self):
        self.st.handle(obs_st(interval=5))
        self.st._last -= 400
        self.st.check_silence()
        self.assertTrue(self.st.is_connected)

    def test_port_in_use_is_reported_and_retried(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:       # not shared
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            s.bind(("", 0))
            port = s.getsockname()[1]
            self.st.start(port)
            self.assertIn(str(port), self.st.problem)
            self.assertTrue(self.st._retry.isActive())
        self.st._open()                                                   # what the timer does
        self.assertEqual(self.st.problem, "")
        self.assertEqual(self.st.local_port(), port)

    @unittest.skipUnless(hasattr(socket, "SO_REUSEADDR"), "no SO_REUSEADDR")
    def test_shares_the_port(self):
        """Two copies (or another Tempest program) can listen at once."""
        self.st.start(0)
        other = Station()
        self.addCleanup(other.stop)
        other.start(self.st.local_port())
        self.assertEqual(other.problem, "")


if __name__ == "__main__":
    unittest.main()
