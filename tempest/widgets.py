"""Painted widgets of MP Tempest: the compass rose, and read-outs that let the window be narrow."""

from __future__ import annotations

import math

from PyQt6.QtCore import QPointF, QRectF, QSize, Qt
from PyQt6.QtGui import QFont, QFontMetrics, QFontMetricsF, QPainter, QPen, QPolygonF
from PyQt6.QtWidgets import QLabel, QSizePolicy, QWidget

from .style import (DIM_TEXT, FORWARD_COLOR, OFFLINE, REFLECTED_COLOR, RING_COLOR, TEXT_COLOR,
                    Hud, ReadoutBox, big_font, paint_panel)
from .units import compass_point


class StackingBox(ReadoutBox):
    """A ReadoutBox that can put its label above the value, for a narrow window. Its minimum
    width is always the stacked one; the window decides when to stack (``set_stacked``)."""

    def __init__(self, label: str, sample: str, parent=None):
        super().__init__(label, sample, parent)
        self.stacked = False

    def wide_width(self) -> int:
        """The width it needs with the label beside the value."""
        return super().sizeHint().width()

    def set_stacked(self, on: bool) -> None:
        if on != self.stacked:
            self.stacked = on
            self.updateGeometry()
            self.update()

    def minimumSizeHint(self) -> QSize:
        small, big = (QFontMetrics(f) for f in self._fonts())
        w = max(small.horizontalAdvance(self.label), big.horizontalAdvance(self.sample)) + 16
        return QSize(w, small.height() + big.height() + 6 if self.stacked else self.sizeHint().height())

    def sizeHint(self) -> QSize:
        return self.minimumSizeHint() if self.stacked else super().sizeHint()

    def paintEvent(self, e) -> None:
        if not self.stacked:
            super().paintEvent(e)
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        paint_panel(p, r)
        small, big = self._fonts()
        r.adjust(7, 2, -7, -2)
        p.setFont(small)
        p.setPen(DIM_TEXT)
        p.drawText(r, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft, self.label)
        p.setFont(big)
        p.setPen(self.color)
        p.drawText(r, Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignRight, self.value)
        p.end()


class TemperatureHud(Hud):
    """The big temperature. The connection dot is beside the label, above the value, so
    unlike a plain Hud it needs no room to the value's right."""

    def sizeHint(self) -> QSize:
        key, label, scale, *_ = self.rows[0]
        value = QFontMetrics(big_font(self.font(), self._scale(scale))).horizontalAdvance(self.samples[key])
        name = QFontMetrics(self.font()).horizontalAdvance(label) + self.DOT_ROOM
        return QSize(max(value, name) + 20, super().sizeHint().height())


class CompassRose(QWidget):
    """Where the wind comes from: an arrow on the rim at that bearing, pointing inwards the
    way the wind blows, with the compass point and degrees in the middle."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.direction: float | None = None
        self.calm = False
        self.dim = False                     # grey: the last reading before the station went quiet
        self.compact = False
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set(self, direction: float | None, calm: bool = False, dim: bool = False) -> None:
        if (direction, calm, dim) != (self.direction, self.calm, self.dim):
            self.direction, self.calm, self.dim = direction, calm, dim
            self.update()

    def set_compact(self, on: bool) -> None:
        if on != self.compact:
            self.compact = on
            self.updateGeometry()
            self.update()

    def text(self) -> tuple[str, str]:
        """The two lines in the middle."""
        if self.calm:
            return "Calm", ""
        if self.direction is None:
            return "—", ""
        return compass_point(self.direction), f"{round(self.direction) % 360}°"

    def sizeHint(self) -> QSize:
        side = QFontMetrics(self.font()).height() * (8 if self.compact else 11)
        return QSize(side, side)

    def minimumSizeHint(self) -> QSize:
        side = QFontMetrics(self.font()).height() * 6
        return QSize(side, side)

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint_panel(p, QRectF(self.rect()).adjusted(1, 1, -1, -1))
        letters = QFont(self.font())
        letters.setBold(True)
        fm = QFontMetricsF(letters)
        c = QRectF(self.rect()).center()
        r = min(self.width(), self.height()) / 2 - fm.height() - 5        # the letters go outside it

        def at(bearing: float, radius: float) -> QPointF:
            a = math.radians(bearing)
            return QPointF(c.x() + radius * math.sin(a), c.y() - radius * math.cos(a))

        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(RING_COLOR, 1.5))
        p.drawEllipse(c, r, r)
        for i in range(16):
            p.setPen(QPen(DIM_TEXT if i % 4 == 0 else RING_COLOR, 2 if i % 4 == 0 else 1))
            p.drawLine(at(i * 22.5, r), at(i * 22.5, r * (0.88 if i % 2 == 0 else 0.93)))
        p.setFont(letters)
        for i, name in enumerate("NESW"):
            p.setPen(FORWARD_COLOR if name == "N" else DIM_TEXT)
            m = at(i * 90, r + fm.height() / 2 + 1)
            p.drawText(QRectF(m.x() - 20, m.y() - 20, 40, 40), Qt.AlignmentFlag.AlignCenter, name)

        if self.direction is not None and not self.calm:
            tip, d = r * 0.56, self.direction
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(OFFLINE if self.dim else REFLECTED_COLOR)
            p.drawPolygon(QPolygonF([at(d, tip), at(d - 13, r), at(d, r * 0.9), at(d + 13, r)]))

        top, bottom = self.text()
        big = big_font(self.font(), 1.0 if self.compact else 1.45)
        # a small rose: shrink the text to stay inside the arrow's circle
        widest = QFontMetricsF(big).horizontalAdvance("NNW")
        if widest > r * 0.95:
            big.setPointSizeF(big.pointSizeF() * r * 0.95 / widest)
        fb, fs = QFontMetricsF(big), QFontMetricsF(self.font())
        h = fb.height() + (fs.height() * 0.9 if bottom else 0)
        y = c.y() - h / 2
        p.setFont(big)
        p.setPen(OFFLINE if self.dim or top == "—" else TEXT_COLOR)
        p.drawText(QRectF(c.x() - r, y, 2 * r, fb.height()), Qt.AlignmentFlag.AlignCenter, top)
        if bottom:
            p.setFont(self.font())
            p.setPen(OFFLINE if self.dim else DIM_TEXT)
            p.drawText(QRectF(c.x() - r, y + fb.height() * 0.95, 2 * r, fs.height()),
                       Qt.AlignmentFlag.AlignCenter, bottom)
        p.end()


class ElidedLabel(QLabel):
    """A status-bar label cut short with "…" rather than widening this narrow window; the
    whole text is in the tooltip."""

    def minimumSizeHint(self) -> QSize:
        return QSize(0, super().minimumSizeHint().height())

    def sizeHint(self) -> QSize:
        return self.minimumSizeHint()

    def setText(self, text: str) -> None:
        super().setText(text)
        self.setToolTip(text)

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        text = self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight, self.width())
        p.setPen(self.palette().color(self.foregroundRole()))
        p.drawText(self.rect(), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)
        p.end()
