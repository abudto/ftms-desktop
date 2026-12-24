"""Altitude against speed plot of the test points and the program limits (SRS-TP-007)."""

from collections.abc import Sequence
from typing import Any

import pyqtgraph as pg
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from ftms.domain.atmosphere import as_kcas, speed_limit_kcas
from ftms.domain.statuses import TestPointStatus
from ftms.domain.units import Quantity, UnitSystem, from_si, unit_label
from ftms.services.inputs import LimitsInput
from ftms.services.test_points import Point
from ftms.ui.theme import POINT_COLOURS

# Each status has its own shape as well, so the colour is never the only sign.
_SYMBOLS = {
    TestPointStatus.PLANNED: "o",
    TestPointStatus.READY: "s",
    TestPointStatus.SCHEDULED: "t1",
    TestPointStatus.FLOWN: "d",
    TestPointStatus.CLEARED: "star",
}
_SIZES = {TestPointStatus.CLEARED: 16}  # a star looks smaller than the other shapes
_LIMIT_COLOUR = "#A32D2D"
_DEFAULT_TOP_M = 12_000.0
_DEFAULT_SPEED_KCAS = 100.0
_STEPS = 60


class EnvelopePlot(QWidget):
    point_clicked = Signal(int)

    def __init__(self) -> None:
        super().__init__()
        self.plot = pg.PlotWidget(background="w")
        self.plot.setMenuEnabled(False)
        self.plot.setLabel("bottom", "Speed (KCAS)")
        self.plot.showGrid(x=True, y=True, alpha=0.15)
        self.plot.addLegend(offset=(8, -8), brush="#FFFFFFDD", pen="#DDE1E6", labelTextColor="k")
        for name in ("left", "bottom"):
            axis = self.plot.getAxis(name)
            axis.setPen("#5B6470")
            axis.setTextPen("#374151")
            axis.enableAutoSIPrefix(False)
        self.note = QLabel()
        self.note.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.plot, stretch=1)
        layout.addWidget(self.note)
        self.shown: dict[int, tuple[float, float]] = {}  # point ID: KCAS and displayed altitude
        self._ring: Any = None

    def show_points(self, points: Sequence[Point], limits: LimitsInput, units: UnitSystem) -> None:
        self.plot.clear()
        self.plot.setLabel("left", f"Altitude ({unit_label(Quantity.ALTITUDE, units)})")
        self.shown = {}
        for point in points:
            content = point.content
            if content.alt_m is None or content.speed is None:
                continue
            kcas = as_kcas(content.speed, content.speed_type, content.alt_m)
            if kcas is not None:
                self.shown[point.id] = (kcas, from_si(content.alt_m, Quantity.ALTITUDE, units))

        altitudes = [p.content.alt_m for p in points if p.content.alt_m is not None]
        top_m = limits.max_alt_m or max([*altitudes, _DEFAULT_TOP_M])
        curve_speed = self._draw_limits(limits, units, top_m)
        for status, symbol in _SYMBOLS.items():
            ids = [p.id for p in points if p.status is status and p.id in self.shown]
            if ids:
                scatter = pg.ScatterPlotItem(
                    pos=[self.shown[i] for i in ids],
                    data=ids,
                    symbol=symbol,
                    size=_SIZES.get(status, 11),
                    brush=POINT_COLOURS[status].text,
                    pen="w",
                    name=status.value,
                )
                scatter.sigClicked.connect(self._clicked)
                self.plot.addItem(scatter)
        self._ring = pg.ScatterPlotItem(size=19, brush=None, pen=pg.mkPen("#1F6FBF", width=2))
        self.plot.addItem(self._ring)

        # Both axes start at zero, which leaves the low speed corner free for the legend.
        highest = from_si(max([*altitudes, top_m]), Quantity.ALTITUDE, units)
        fastest = max([speed for speed, _ in self.shown.values()] + [curve_speed])
        self.plot.getPlotItem().setRange(xRange=(0, fastest), yRange=(0, highest), padding=0.05)

        missing = len(points) - len(self.shown)
        self.note.setText(
            f"{missing} of {len(points)} points not shown: no altitude or speed is given, "
            "or it cannot be converted to KCAS."
        )
        self.note.setVisible(missing > 0)

    def highlight(self, point_id: int | None) -> None:
        if self._ring is not None:
            position = self.shown.get(point_id) if point_id is not None else None
            self._ring.setData(pos=[position] if position else [])

    def _draw_limits(self, limits: LimitsInput, units: UnitSystem, top_m: float) -> float:
        """Draw the limits up to this altitude and return the highest speed drawn."""
        pen = pg.mkPen(_LIMIT_COLOUR, width=2, style=Qt.PenStyle.DashLine)
        curve = []
        for step in range(_STEPS + 1):
            altitude_m = top_m * step / _STEPS
            kcas = speed_limit_kcas(limits.vmo_kcas, limits.mmo, altitude_m)
            if kcas is not None:
                curve.append((kcas, from_si(altitude_m, Quantity.ALTITUDE, units)))
        if curve:
            speeds, altitudes = zip(*curve, strict=True)
            self.plot.plot(speeds, altitudes, pen=pen, name="Program limits")
        if limits.max_alt_m is not None:
            shown = from_si(limits.max_alt_m, Quantity.ALTITUDE, units)
            if curve:
                self.plot.plot([0, curve[-1][0]], [shown, shown], pen=pen)
            else:
                self.plot.addItem(pg.InfiniteLine(shown, angle=0, pen=pen))
        return max((speed for speed, _ in curve), default=_DEFAULT_SPEED_KCAS)

    def _clicked(self, _scatter: object, spots: Sequence[Any], _event: object) -> None:
        if len(spots):
            self.point_clicked.emit(int(spots[0].data()))
