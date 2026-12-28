"""The station's metric values as text, in US or metric units. None (nothing received, or
a failed sensor) is an em dash."""

from __future__ import annotations

UNITS = [("us", "US (°F, mph, inches)"), ("metric", "Metric (°C, km/h, mm)")]
NONE = "—"
FOOT = 0.3048             # m
POINTS = ("N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
          "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW")


def temperature(c: float | None, units: str) -> str:
    if c is None:
        return NONE
    v, unit = (c, "°C") if units == "metric" else (c * 9 / 5 + 32, "°F")
    return f"{round(v, 1) + 0.0:.1f} {unit}"            # + 0.0: never "-0.0"


def degrees(c: float | None, units: str) -> str:
    """The temperature as a bare whole number, for the tray icon."""
    if c is None:
        return NONE
    return str(round(c if units == "metric" else c * 9 / 5 + 32))


def humidity(percent: float | None) -> str:
    return NONE if percent is None else f"{percent:.0f} %"


def sea_level(hpa: float | None, elevation: float) -> float | None:
    """Station pressure adjusted to sea level, as weather reports give it. ``elevation`` in
    metres. The formula is the one WeatherFlow publishes, so it matches the Tempest app."""
    if hpa is None:
        return None
    lapse, temp = 0.0065, 288.15             # standard atmosphere: K/m, K
    k = 287.05 * lapse / 9.80665
    return hpa * (1 + (1013.25 / hpa) ** k * lapse * elevation / temp) ** (1 / k)


def pressure(hpa: float | None, units: str) -> str:
    if hpa is None:
        return NONE
    return f"{hpa:.1f} hPa" if units == "metric" else f"{hpa / 33.8639:.2f} in"


def speed(ms: float | None, units: str) -> str:
    if ms is None:
        return NONE
    return f"{ms * 3.6:.0f} km/h" if units == "metric" else f"{ms * 2.236936:.0f} mph"


def rain(mm: float | None, units: str) -> str:
    if mm is None:
        return NONE
    return f"{mm:.1f} mm" if units == "metric" else f"{mm / 25.4:.2f} in"


def rain_rate(mm_per_hour: float | None, units: str) -> str:
    text = rain(mm_per_hour, units)
    return text if text == NONE else f"{text}/h"


def compass_point(degrees: float) -> str:
    """The nearest of the 16 compass points: 42 -> NE."""
    return POINTS[round(degrees / 22.5) % 16]
