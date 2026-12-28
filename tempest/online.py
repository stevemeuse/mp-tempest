"""Tempest's servers: the same reports as the hub's broadcasts, for a station seen from anywhere.

Every call needs a personal access token (tempestwx.com > Settings > Data Authorizations >
Create Token), and a token reads only the stations of the account that made it: without one
the servers answer 401 to everything. The REST API says which Tempest device a station has;
the WebSocket then sends that device's reports as they arrive, in the hub's own arrays but
with ``device_id`` in place of ``serial_number``: ``rapid_wind`` every 3 seconds, ``obs_st``
once a minute. Docs: https://weatherflow.github.io/Tempest/api/

QtWebSockets is a separate package on Debian and its derivatives (python3-pyqt6.qtwebsockets),
so it's imported only when online reports are asked for; without it, local listening still works.
"""

from __future__ import annotations

import json
import time

from PyQt6.QtCore import QObject, QTimer, QUrl, QUrlQuery
from PyQt6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest, QSslSocket

from .credentials import Credentials
from .station import Observation, Source, Wind, parse_message

REST_URL = "https://swd.weatherflow.com/swd/rest"
WS_URL = "wss://ws.weatherflow.com/swd/data"

PASSWORDS = Credentials("mp-tempest")
TOKEN_SERVICE = "tempestwx"
TOKEN_USER = "personal-access-token"       # a token belongs to the account; the keyring wants a user

REQUEST_MS = 20_000        # give up on the station lookup after this long
RETRY_MS = 5_000           # first retry after a lost connection; doubles up to RETRY_MAX_MS
RETRY_MAX_MS = 300_000
PING_MS = 240_000          # the server drops a client idle for 10 minutes

NO_WEBSOCKETS = ("Online needs PyQt6's QtWebSockets: install python3-pyqt6.qtwebsockets, "
                 "or choose This network in Setup")


def get_token() -> str:
    return PASSWORDS.get_password(TOKEN_SERVICE, TOKEN_USER) or ""


def set_token(token: str) -> bool:
    """True if it went in the keyring; otherwise it's kept for this run only."""
    return PASSWORDS.set_password(TOKEN_SERVICE, TOKEN_USER, token)


def websockets_available() -> bool:
    try:
        from PyQt6 import QtWebSockets  # noqa: F401
    except ImportError:
        return False
    return True


def station_devices(body: bytes) -> tuple[str, dict[int, str]]:
    """The station's name, and {device_id: serial number} of its Tempest sensors, from
    ``GET /stations/{id}``. ({} if there are none, or the reply makes no sense.)"""
    try:
        reply = json.loads(body)
    except (ValueError, RecursionError):
        return "", {}
    stations = reply.get("stations") if isinstance(reply, dict) else None
    if not isinstance(stations, list) or not stations or not isinstance(stations[0], dict):
        return "", {}
    name = stations[0].get("name")
    devices = {}
    for d in stations[0].get("devices") or []:
        if isinstance(d, dict) and d.get("device_type") == "ST" and isinstance(d.get("device_id"), int) \
                and not isinstance(d.get("device_id"), bool) and isinstance(d.get("serial_number"), str):
            devices[d["device_id"]] = d["serial_number"]
    return name if isinstance(name, str) else "", devices


def parse_ws(text: str, devices: dict[int, str]) -> list[Wind | Observation]:
    """A WebSocket message: reports from one of ``devices``, else []."""
    try:
        msg = json.loads(text)
    except (ValueError, RecursionError):
        return []
    device = msg.get("device_id") if isinstance(msg, dict) else None
    if isinstance(device, bool) or device not in devices:
        return []
    return parse_message({**msg, "serial_number": devices[device]})


class OnlineStation(Source):
    """One station's reports from Tempest's servers. Keeps trying after a network failure,
    but not after the token or station ID is refused: Setup or Reconnect starts it again."""

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self.station_id = ""
        self.name = ""                       # the station's name on tempestwx.com
        self.devices: dict[int, str] = {}
        self.rest_url, self.ws_url = REST_URL, WS_URL     # tests point these at a fake server
        self._token = ""
        self._net: QNetworkAccessManager | None = None
        self._reply: QNetworkReply | None = None
        self._ws = None                      # QWebSocket, once there is one
        self._retry_ms = RETRY_MS
        self._retry = QTimer(self, singleShot=True)
        self._retry.timeout.connect(self._connect)
        self._ping = QTimer(self, interval=PING_MS)
        self._ping.timeout.connect(self._send_ping)

    def start(self, station_id: str, token: str) -> None:
        self.stop()
        self.station_id, self._token = station_id.strip(), token.strip()
        self.serial = self.name = ""
        self.devices = {}
        self._retry_ms = RETRY_MS
        if not self.station_id:
            self._set_problem("No station ID: enter it in Setup")
        elif not self._token:
            self._set_problem("No access token: enter it in Setup")
        elif not websockets_available():
            self._set_problem(NO_WEBSOCKETS)
        elif not QSslSocket.supportsSsl():
            self._set_problem("Qt has no TLS support here (OpenSSL missing), so it can't reach Tempest")
        else:
            self._connect()

    def stop(self) -> None:
        self._retry.stop()
        self._check.stop()
        self._ping.stop()
        if self._reply is not None:
            self._reply.finished.disconnect()
            self._reply.abort()
            self._reply.deleteLater()
            self._reply = None
        self._close_socket()
        self._set_problem("")
        self._set_connected(False)

    # ---- the station lookup ---------------------------------------------------
    def _connect(self) -> None:
        if self.devices:
            self._open_socket()
            return
        if self._net is None:
            self._net = QNetworkAccessManager(self)
        url = QUrl(f"{self.rest_url}/stations/{self.station_id}")
        q = QUrlQuery()
        q.addQueryItem("token", self._token)
        url.setQuery(q)
        req = QNetworkRequest(url)
        req.setTransferTimeout(REQUEST_MS)
        self._reply = self._net.get(req)
        self._reply.finished.connect(self._on_station_reply)

    def _on_station_reply(self) -> None:
        reply, self._reply = self._reply, None
        if reply is None:
            return
        reply.deleteLater()
        status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        self.station_reply(status, bytes(reply.readAll()), reply.errorString())

    def station_reply(self, status: int | None, body: bytes, error: str = "") -> None:
        """What the REST API said about the station: its devices, or why not."""
        if status in (401, 403):
            self._set_problem("Tempest refused the access token: check it in Setup")
            return
        if status is None or status >= 500:
            self._set_problem(f"Can't reach Tempest: {error or status}")
            self._retry_later()
            return
        self.name, self.devices = station_devices(body)
        if not self.devices:
            self._set_problem(f"Station {self.station_id} has no Tempest this token can read")
            return
        if self.serial not in self.devices.values():
            self.serial = next(iter(self.devices.values()))
        self._open_socket()

    # ---- the WebSocket --------------------------------------------------------
    def _open_socket(self) -> None:
        from PyQt6.QtWebSockets import QWebSocket

        self._close_socket()
        ws = QWebSocket(parent=self)
        ws.connected.connect(self._on_open)
        ws.disconnected.connect(self._on_lost)
        ws.textMessageReceived.connect(self.handle)
        if hasattr(ws, "errorOccurred"):     # Qt 6.5+; before, a failed open waits for the silence check
            ws.errorOccurred.connect(lambda _e: self._on_lost())
        self._ws = ws
        self._last = time.monotonic()        # time to open and hear from it before it counts as quiet
        self._check.start()
        url = QUrl(self.ws_url)
        q = QUrlQuery()
        q.addQueryItem("token", self._token)
        url.setQuery(q)
        ws.open(url)

    def _close_socket(self) -> None:
        ws, self._ws = self._ws, None
        if ws is not None:
            ws.blockSignals(True)            # closing it isn't losing it
            ws.abort()
            ws.deleteLater()

    def _on_open(self) -> None:
        self._set_problem("")
        for device_id in self.devices:
            for kind in ("listen_start", "listen_rapid_start"):
                self._ws.sendTextMessage(json.dumps({"type": kind, "device_id": device_id,
                                                     "id": f"mp-tempest-{kind}-{device_id}"}))
        self._last = time.monotonic()
        self._ping.start()

    def _on_lost(self) -> None:
        why = self._ws.errorString() if self._ws is not None else ""
        self._close_socket()
        self._ping.stop()
        self._check.stop()
        self._set_connected(False)
        self._set_problem(f"Lost the connection to Tempest{': ' + why if why else ''}; trying again")
        self._retry_later()

    def _retry_later(self) -> None:
        self._retry.start(self._retry_ms)
        self._retry_ms = min(self._retry_ms * 2, RETRY_MAX_MS)

    def _send_ping(self) -> None:
        if self._ws is not None:
            self._ws.ping()

    def handle(self, text: str) -> None:
        if self.take(parse_ws(text, {i: s for i, s in self.devices.items() if s == self.serial})):
            self._retry_ms = RETRY_MS
            self._set_problem("")

    def check_silence(self) -> None:
        """Quiet for too long: the connection may be dead without saying so. Open a new one."""
        if self._ws is not None and time.monotonic() - self._last > self._silence:
            self._set_connected(False)
            self._close_socket()
            self._check.stop()
            self._ping.stop()
            self._set_problem("Tempest has sent nothing for a while; trying again")
            self._retry_later()
