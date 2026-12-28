"""The Tempest hub's UDP broadcasts: parsing them, and listening for them.

The hub sends JSON datagrams to port 50222 on the local network, without being asked:
``rapid_wind`` every 3 seconds and ``obs_st`` (everything else) once a minute. Values are
always metric: m/s, °C, mm. Format: https://weatherflow.github.io/Tempest/api/udp/v171/
"""

from __future__ import annotations

import json
import math
import time
from dataclasses import dataclass

from PyQt6.QtCore import QObject, QTimer, pyqtSignal
from PyQt6.QtNetwork import QAbstractSocket, QHostAddress, QUdpSocket

RETRY_MS = 5000            # try the port again this long after it couldn't be opened
CHECK_MS = 5000            # how often to look whether the station has gone quiet
MIN_SILENCE_S = 150        # quiet for this long = lost (two missed one-minute reports)


@dataclass(frozen=True)
class Wind:
    """``rapid_wind``: the wind right now."""
    serial: str
    epoch: int
    speed: float                     # m/s
    direction: float | None          # degrees the wind blows from


@dataclass(frozen=True)
class Observation:
    """``obs_st``: the station's regular report. A sensor that has failed sends null: None."""
    serial: str
    epoch: int
    wind_avg: float | None = None    # m/s, over the report interval
    gust: float | None = None        # m/s, highest in the report interval
    direction: float | None = None   # degrees the wind blows from
    pressure: float | None = None    # hPa at the station, not adjusted to sea level
    temperature: float | None = None     # °C
    humidity: float | None = None        # %
    rain: float | None = None        # mm since the previous report
    interval: float = 1.0            # minutes between reports; longer on a low battery

    def rain_rate(self) -> float | None:
        """mm per hour, from the rain since the previous report."""
        return None if self.rain is None else self.rain * 60 / self.interval


def _num(values: list, i: int, low: float, high: float) -> float | None:
    """values[i] if it's a number a weather station could mean, else None. Anything on the
    network can send to the port, so nothing about a packet is taken for granted."""
    v = values[i] if i < len(values) else None
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return float(v) if math.isfinite(v) and low <= v <= high else None


def _epoch(values: list) -> int | None:
    t = _num(values, 0, 1, 2 ** 33)
    return None if t is None else int(t)


def parse_packet(data: bytes) -> list[Wind | Observation]:
    """What a datagram says about the weather: [] for hub and device status, other
    programs' packets and anything malformed."""
    try:
        msg = json.loads(data)
    except (ValueError, RecursionError):         # ValueError includes bad UTF-8
        return []
    return parse_message(msg)


def parse_message(msg: object) -> list[Wind | Observation]:
    """A decoded report, from the hub or from Tempest's servers (which send the same arrays)."""
    if not isinstance(msg, dict) or not isinstance(msg.get("serial_number"), str):
        return []
    serial, kind = msg["serial_number"], msg.get("type")
    if kind == "rapid_wind":
        ob = msg.get("ob")
        if not isinstance(ob, list):
            return []
        epoch, speed = _epoch(ob), _num(ob, 1, 0, 150)
        if epoch is None or speed is None:
            return []
        return [Wind(serial, epoch, speed, _num(ob, 2, 0, 360))]
    if kind == "obs_st":
        obs = msg.get("obs")
        out = []
        for o in obs if isinstance(obs, list) else []:
            if isinstance(o, list) and (epoch := _epoch(o)) is not None:
                out.append(Observation(
                    serial, epoch, wind_avg=_num(o, 2, 0, 150), gust=_num(o, 3, 0, 150),
                    direction=_num(o, 4, 0, 360), pressure=_num(o, 6, 300, 1100),
                    temperature=_num(o, 7, -90, 70), humidity=_num(o, 8, 0, 100),
                    rain=_num(o, 12, 0, 500), interval=_num(o, 17, 1, 60) or 1.0))
        return out
    return []


class Source(QObject):
    """Where the reports come from: the hub on this network (``Station``) or Tempest's servers
    (``online.OnlineStation``). Both show one station, and notice when it goes quiet."""

    wind = pyqtSignal(object)                # Wind
    observation = pyqtSignal(object)         # Observation
    connected_changed = pyqtSignal(bool)     # the station is being heard, or has gone quiet
    problem_changed = pyqtSignal(str)        # why it can't get reports (it keeps trying); "" = none

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self.serial = ""                     # the station being shown, "" until one is heard
        self.heard: list[str] = []           # every station heard, for Setup
        self.is_connected = False
        self.problem = ""
        self._last = 0.0
        self._silence = MIN_SILENCE_S
        self._check = QTimer(self, interval=CHECK_MS)
        self._check.timeout.connect(self.check_silence)

    def take(self, reports: list[Wind | Observation]) -> bool:
        """Pass on the chosen station's reports; True if there was one."""
        took = False
        for report in reports:
            if report.serial not in self.heard:
                self.heard.append(report.serial)
            if not self.serial:
                self.serial = report.serial
            if report.serial != self.serial:
                continue
            took = True
            self._last = time.monotonic()
            if isinstance(report, Observation):
                self._silence = max(MIN_SILENCE_S, report.interval * 60 * 2 + 30)
            self._set_connected(True)
            (self.wind if isinstance(report, Wind) else self.observation).emit(report)
        return took

    def check_silence(self) -> None:
        if self.is_connected and time.monotonic() - self._last > self._silence:
            self._set_connected(False)

    def _set_problem(self, text: str) -> None:
        if text != self.problem:
            self.problem = text
            self.problem_changed.emit(text)

    def _set_connected(self, on: bool) -> None:
        if on != self.is_connected:
            self.is_connected = on
            self.connected_changed.emit(on)


class Station(Source):
    """Listens for one station's broadcasts. With no serial number given it takes the
    first station it hears and stays with it, so two on one network don't get mixed."""

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self.port = 0
        self.sender = ""                     # the hub's address
        self._sock: QUdpSocket | None = None
        self._retry = QTimer(self, singleShot=True, interval=RETRY_MS)
        self._retry.timeout.connect(self._open)

    def start(self, port: int, serial: str = "") -> None:
        """Listen on ``port`` for station ``serial`` ("" = the first one heard)."""
        self.stop()
        self.port, self.serial = port, serial
        self._open()

    def stop(self) -> None:
        self._retry.stop()
        self._check.stop()
        if self._sock is not None:
            self._sock.close()
            self._sock.deleteLater()
            self._sock = None
        self._set_problem("")
        self._set_connected(False)

    def local_port(self) -> int:
        return self._sock.localPort() if self._sock is not None else 0

    def _open(self) -> None:
        sock = QUdpSocket(self)
        # Shared, so other Tempest programs on this computer can listen at the same time
        mode = QAbstractSocket.BindFlag.ShareAddress | QAbstractSocket.BindFlag.ReuseAddressHint
        if not sock.bind(QHostAddress(QHostAddress.SpecialAddress.AnyIPv4), self.port, mode):
            why = sock.errorString()
            sock.deleteLater()
            self._retry.start()
            self._set_problem(f"Can't listen on UDP port {self.port}: {why}")
            return
        self._set_problem("")
        sock.readyRead.connect(self._read)
        self._sock = sock
        self._check.start()

    def _read(self) -> None:
        while self._sock is not None and self._sock.hasPendingDatagrams():
            d = self._sock.receiveDatagram()
            self.handle(bytes(d.data()), d.senderAddress().toString())

    def handle(self, data: bytes, sender: str = "") -> None:
        if self.take(parse_packet(data)):
            self.sender = sender
