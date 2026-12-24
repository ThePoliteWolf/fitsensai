"""Geometry for the two charts on the Progress page. Pure maths: the template just draws what it's given.

The charts are inline SVG built on the server, so the page needs no chart library and no JavaScript.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from app.progress import DAY_TOLERANCE, fraction_from_target

WIDTH, HEIGHT = 320, 150
LEFT, RIGHT, TOP, BOTTOM = 36, 8, 10, 22  # room around the plot for axis labels
KCAL_AXIS_STEP = 500
MIN_WEIGHT_PADDING_KG = 0.5


@dataclass(frozen=True)
class Bar:
    day: date
    kcal: float
    x: float
    y: float
    width: float
    height: float
    level: str  # "on" (near target) | "over" | "under"


@dataclass(frozen=True)
class Tick:
    """A day label under the chart. Every day gets one, including days with nothing logged."""

    day: date
    x: float


@dataclass(frozen=True)
class Marker:
    """A short tick across one day's slot at that day's lighter, carried-over target."""

    day: date
    kcal: int
    x1: float
    x2: float
    y: float


@dataclass(frozen=True)
class CalorieChart:
    width: int
    height: int
    bars: list[Bar]  # only days with food logged
    ticks: list[Tick]
    target_y: float
    target_kcal: int
    top_kcal: int  # the value at the top of the axis
    baseline_y: float
    markers: list[Marker]  # days whose target was lighter than the base one


@dataclass(frozen=True)
class WeightPoint:
    day: date
    kg: float
    x: float
    y: float


@dataclass(frozen=True)
class WeightChart:
    width: int
    height: int
    points: list[WeightPoint]
    path: str
    low_kg: float
    high_kg: float
    target_y: float | None  # None when the goal weight is off the chart
    target_kg: float | None
    start_day: date
    end_day: date


def _plot_size() -> tuple[int, int]:
    return WIDTH - LEFT - RIGHT, HEIGHT - TOP - BOTTOM


def calorie_chart(
    daily: Sequence[tuple[date, float]], target_kcal: float, carryovers: Sequence[int] | None = None,
) -> CalorieChart:
    """Bars stay coloured against the BASE target; `carryovers` (kcal off each day's target) only add markers."""
    plot_width, plot_height = _plot_size()
    peak = max([kcal for _, kcal in daily] + [target_kcal])
    top = max(KCAL_AXIS_STEP, math.ceil(peak * 1.1 / KCAL_AXIS_STEP) * KCAL_AXIS_STEP)

    def y_for(kcal: float) -> float:
        return TOP + plot_height * (1 - kcal / top)

    slot = plot_width / max(len(daily), 1)
    ticks = [Tick(day, LEFT + index * slot + slot / 2) for index, (day, _) in enumerate(daily)]
    bars = []
    for index, (day, kcal) in enumerate(daily):
        if kcal <= 0:
            continue
        deviation = fraction_from_target(kcal, target_kcal)
        level = "on" if abs(deviation) <= DAY_TOLERANCE else ("over" if deviation > 0 else "under")
        y = y_for(kcal)
        bars.append(Bar(day, kcal, LEFT + index * slot + slot * 0.2, y, slot * 0.6, TOP + plot_height - y, level))
    markers = [
        Marker(day, round(target_kcal - carry), LEFT + index * slot + slot * 0.1, LEFT + (index + 1) * slot - slot * 0.1,
               y_for(target_kcal - carry))
        for index, ((day, _), carry) in enumerate(zip(daily, carryovers or [], strict=False)) if carry > 0
    ]
    return CalorieChart(
        WIDTH, HEIGHT, bars, ticks, y_for(target_kcal), round(target_kcal), top, TOP + plot_height, markers)


def weight_chart(entries: Sequence[tuple[date, float]], target_kg: float | None = None) -> WeightChart | None:
    """Oldest-first (day, kg) pairs. None when there are fewer than two points to draw a line through."""
    if len(entries) < 2:
        return None
    plot_width, plot_height = _plot_size()
    weights = [kg for _, kg in entries]
    padding = max(MIN_WEIGHT_PADDING_KG, (max(weights) - min(weights)) * 0.15)
    low, high = min(weights) - padding, max(weights) + padding
    first, last = entries[0][0], entries[-1][0]
    span_days = max((last - first).days, 1)

    def x_for(day: date) -> float:
        return LEFT + plot_width * (day - first).days / span_days

    def y_for(kg: float) -> float:
        return TOP + plot_height * (1 - (kg - low) / (high - low))

    points = [WeightPoint(day, kg, x_for(day), y_for(kg)) for day, kg in entries]
    path = " ".join(f"{'M' if i == 0 else 'L'}{p.x:.1f},{p.y:.1f}" for i, p in enumerate(points))
    on_chart = target_kg is not None and low <= target_kg <= high
    return WeightChart(
        WIDTH, HEIGHT, points, path, round(low, 1), round(high, 1),
        y_for(target_kg) if on_chart else None, target_kg, first, last,
    )
