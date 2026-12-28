"""Rain and the peak gust since local midnight.

The hub broadcasts only the rain since its previous report, never a daily total, so the
app adds it up. It's saved as it changes, so a restart carries on from where it was, but
rain that falls while the app isn't running is missed."""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass

from .station import Observation, Wind

FUTURE_S = 3600            # a report stamped further ahead than this has a broken clock


def local_date(epoch: float | None = None) -> str:
    """The local date as YYYY-MM-DD, which also sorts by date."""
    return time.strftime("%Y-%m-%d", time.localtime(epoch))


@dataclass
class Today:
    date: str = ""                   # local date the values are for
    serial: str = ""                 # and the station
    rain: float = 0.0                # mm
    gust: float | None = None        # m/s
    last: int = 0                    # time of the last report added, so none counts twice

    @classmethod
    def from_json(cls, text: str) -> Today:
        try:
            d = json.loads(text)
            gust = d["gust"]
            return cls(str(d["date"]), str(d["serial"]), float(d["rain"]),
                       None if gust is None else float(gust), int(d["last"]))
        except (ValueError, TypeError, KeyError):
            return cls()

    def to_json(self) -> str:
        return json.dumps(asdict(self))

    def roll(self, date: str | None = None) -> bool:
        """Start again from zero if a new day has begun; True if it had."""
        date = date or local_date()
        if date <= self.date:
            return False
        self.date, self.rain, self.gust = date, 0.0, None
        return True

    def _belongs(self, report: Wind | Observation) -> bool:
        """Whether a report counts towards today, after moving on to its day or station."""
        if report.epoch > time.time() + FUTURE_S:
            return False
        if report.serial != self.serial:
            self.date, self.serial, self.rain, self.gust, self.last = "", report.serial, 0.0, None, 0
        date = local_date(report.epoch)
        self.roll(date)
        return date == self.date

    def _add_gust(self, speed: float | None) -> bool:
        if speed is None or (self.gust is not None and speed <= self.gust):
            return False
        self.gust = speed
        return True

    def add_wind(self, w: Wind) -> bool:
        """Live wind counts as a gust too: otherwise the wind speed could read higher than
        the peak gust until the next one-minute report. True if anything changed."""
        return self._belongs(w) and self._add_gust(w.speed)

    def add_observation(self, o: Observation) -> bool:
        """True if anything changed (and so needs saving)."""
        if not self._belongs(o) or o.epoch <= self.last:
            return False
        self.last = o.epoch
        self.rain += o.rain or 0.0
        return self._add_gust(o.gust) or bool(o.rain)
