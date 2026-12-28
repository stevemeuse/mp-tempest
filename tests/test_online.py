"""Tempest's servers: the station lookup, WebSocket messages, and the connection's ups and downs."""

import json
import time
import unittest
from unittest import mock

from tests.test_station import wait_for
from tempest import online
from tempest.online import OnlineStation, parse_ws, station_devices
from tempest.station import Observation, Wind

DEVICE, SERIAL = 62009, "ST-00062009"

# GET /stations/{id}: a hub and a Tempest, as the API lists them
STATION = json.dumps({
    "stations": [{"station_id": 1234, "name": "Back yard", "devices": [
        {"device_id": 1, "serial_number": "HB-00000001", "device_type": "HB"},
        {"device_id": DEVICE, "serial_number": SERIAL, "device_type": "ST",
         "device_meta": {"name": SERIAL}}]}],
    "status": {"status_code": 0, "status_message": "SUCCESS"}}).encode()

# The WebSocket examples from https://weatherflow.github.io/Tempest/api/ws.html
OBS_ST = json.dumps({"type": "obs_st", "device_id": DEVICE, "obs": [
    [1603481377, 0, 0.09, 0.54, 33, 6, 1014.8, 28.8, 71, 16639, 1.83, 139, 0, 0, 0, 0, 2.42, 1, 0.07615,
     None, None, 0]]})
RAPID = json.dumps({"type": "rapid_wind", "device_id": DEVICE, "ob": [1603481380, 2.3, 128]})


class ParseTests(unittest.TestCase):
    def test_station_lookup(self):
        self.assertEqual(station_devices(STATION), ("Back yard", {DEVICE: SERIAL}))

    def test_station_lookup_junk(self):
        for junk in (b"", b"null", b"[]", b'{"stations": []}', b'{"stations": [7]}',
                     b'{"status": {"status_code": 404}}',
                     b'{"stations": [{"devices": [{"device_id": true, "serial_number": "ST-1", '
                     b'"device_type": "ST"}]}]}'):
            self.assertEqual(station_devices(junk)[1], {}, junk)

    def test_websocket_reports(self):
        devices = {DEVICE: SERIAL}
        self.assertEqual(parse_ws(RAPID, devices), [Wind(SERIAL, 1603481380, 2.3, 128)])
        self.assertEqual(parse_ws(OBS_ST, devices), [Observation(
            SERIAL, 1603481377, wind_avg=0.09, gust=0.54, direction=33, pressure=1014.8,
            temperature=28.8, humidity=71, rain=0, interval=1)])

    def test_websocket_other_messages(self):
        for text in ('{"type": "ack", "id": "x"}', '{"type": "evt_precip", "device_id": 62009}',
                     RAPID.replace(str(DEVICE), "5"), RAPID.replace(str(DEVICE), "true"), "", "[",
                     '{"type": "connection_opened"}'):
            self.assertEqual(parse_ws(text, {DEVICE: SERIAL}), [], text)


class OnlineStationTests(unittest.TestCase):
    def station(self) -> OnlineStation:
        st = OnlineStation()
        self.addCleanup(st.stop)
        return st

    def test_needs_a_station_and_a_token(self):
        st = self.station()
        st.start("", "abc")
        self.assertIn("No station ID", st.problem)
        st.start("1234", " ")
        self.assertIn("No access token", st.problem)

    def test_without_qtwebsockets(self):
        st = self.station()
        with mock.patch.object(online, "websockets_available", return_value=False):
            st.start("1234", "abc")
        self.assertEqual(st.problem, online.NO_WEBSOCKETS)

    def test_refused_token_is_not_retried(self):
        st = self.station()
        st.station_reply(401, b'{"status": {"status_code": 401}}')
        self.assertIn("refused the access token", st.problem)
        self.assertFalse(st._retry.isActive())

    def test_someone_elses_station(self):
        st = self.station()
        st.station_id = "99"
        st.station_reply(404, b'{"status": {"status_code": 404}}')
        self.assertIn("Station 99", st.problem)
        self.assertFalse(st._retry.isActive())

    def test_network_failure_is_retried_less_and_less_often(self):
        st = self.station()
        st.station_reply(None, b"", "Host not found")
        self.assertIn("Host not found", st.problem)
        self.assertEqual(st._retry.interval(), online.RETRY_MS)
        st.station_reply(None, b"", "Host not found")
        self.assertEqual(st._retry.interval(), online.RETRY_MS * 2)

    def test_found_station_opens_the_websocket(self):
        st = self.station()
        with mock.patch.object(st, "_open_socket") as open_socket:
            st.station_reply(200, STATION)
        open_socket.assert_called_once()
        self.assertEqual((st.name, st.serial, st.devices), ("Back yard", SERIAL, {DEVICE: SERIAL}))

    def test_reports_reach_the_window(self):
        st = self.station()
        st.devices, st.serial = {DEVICE: SERIAL}, SERIAL
        got = []
        st.wind.connect(got.append)
        st.observation.connect(got.append)
        st.handle(RAPID)
        st.handle(OBS_ST)
        self.assertEqual([type(r) for r in got], [Wind, Observation])
        self.assertTrue(st.is_connected)


@unittest.skipUnless(online.websockets_available(), "needs QtWebSockets (python3-pyqt6.qtwebsockets)")
class WebSocketTests(unittest.TestCase):
    """Against a local WebSocket server standing in for Tempest's."""

    def setUp(self):
        from PyQt6.QtNetwork import QHostAddress
        from PyQt6.QtWebSockets import QWebSocketServer

        self.server = QWebSocketServer("fake tempest", QWebSocketServer.SslMode.NonSecureMode)
        self.assertTrue(self.server.listen(QHostAddress.SpecialAddress.LocalHost, 0))
        self.addCleanup(self.server.close)
        self.clients, self.received = [], []
        self.server.newConnection.connect(self._accept)
        self.st = OnlineStation()
        self.addCleanup(self.st.stop)
        self.st.ws_url = f"ws://127.0.0.1:{self.server.serverPort()}/swd/data"
        self.st.devices, self.st.serial, self.st._token = {DEVICE: SERIAL}, SERIAL, "abc"

    def _accept(self):
        c = self.server.nextPendingConnection()
        c.textMessageReceived.connect(lambda t: self.received.append((json.loads(t), c.requestUrl())))
        self.clients.append(c)

    def test_listens_and_shows_reports(self):
        self.st._connect()
        self.assertTrue(wait_for(lambda: len(self.received) == 2))
        kinds = [m["type"] for m, _ in self.received]
        self.assertEqual(kinds, ["listen_start", "listen_rapid_start"])
        self.assertEqual({m["device_id"] for m, _ in self.received}, {DEVICE})
        self.assertIn("token=abc", self.received[0][1].query())
        winds = []
        self.st.wind.connect(winds.append)
        self.clients[0].sendTextMessage(RAPID)
        self.assertTrue(wait_for(lambda: winds))
        self.assertTrue(self.st.is_connected)

    def test_lost_connection_is_retried(self):
        self.st._connect()
        self.assertTrue(wait_for(lambda: self.clients))
        self.clients[0].sendTextMessage(RAPID)
        self.assertTrue(wait_for(lambda: self.st.is_connected))
        self.clients[0].close()
        self.assertTrue(wait_for(lambda: not self.st.is_connected))
        self.assertIn("Lost the connection", self.st.problem)
        self.assertTrue(self.st._retry.isActive())
        self.st._retry.setInterval(0)
        self.assertTrue(wait_for(lambda: len(self.clients) == 2))

    def test_silence_opens_a_new_connection(self):
        self.st._connect()
        self.assertTrue(wait_for(lambda: self.clients))
        self.st._last = time.monotonic() - 10_000
        self.st.check_silence()
        self.assertIn("sent nothing", self.st.problem)
        self.st._retry.setInterval(0)
        self.assertTrue(wait_for(lambda: len(self.clients) == 2))


if __name__ == "__main__":
    unittest.main()
