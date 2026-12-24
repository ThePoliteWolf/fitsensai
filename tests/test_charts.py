from datetime import date, timedelta

import pytest

from app.charts import HEIGHT, LEFT, TOP, WIDTH, calorie_chart, weight_chart

START = date(2026, 1, 1)


def days(*kcals: float):
    return [(START + timedelta(days=i), kcal) for i, kcal in enumerate(kcals)]


# --- calorie bars ---

def test_only_days_with_food_get_a_bar():
    chart = calorie_chart(days(2000, 0, 1800, 0), 2000)
    assert [bar.day for bar in chart.bars] == [START, START + timedelta(days=2)]


def test_a_bar_at_the_target_reaches_exactly_the_target_line():
    chart = calorie_chart(days(2000), 2000)
    assert chart.bars[0].y == pytest.approx(chart.target_y)


def test_bar_height_is_proportional_to_calories():
    one, two = calorie_chart(days(1000, 2000), 1500).bars
    assert two.height == pytest.approx(one.height * 2)


def test_bars_sit_on_the_baseline_and_inside_the_plot():
    chart = calorie_chart(days(500, 2000, 3500, 1000), 2000)
    for bar in chart.bars:
        assert bar.y + bar.height == pytest.approx(chart.baseline_y)
        assert bar.y >= TOP
        assert LEFT <= bar.x and bar.x + bar.width <= WIDTH


def test_axis_top_covers_the_biggest_day_and_the_target():
    assert calorie_chart(days(4200), 2000).top_kcal >= 4200
    assert calorie_chart(days(100), 3000).top_kcal >= 3000
    assert calorie_chart(days(), 2000).top_kcal >= 2000  # no data at all is fine


def test_bars_are_coloured_with_the_same_tolerance_as_the_verdict():
    levels = [bar.level for bar in calorie_chart(days(2000, 2200, 2201, 1800, 1799), 2000).bars]
    assert levels == ["on", "on", "over", "on", "under"]  # exactly +10% / -10% still counts as near target


def test_every_day_gets_a_label_even_with_nothing_logged():
    chart = calorie_chart(days(2000, 0, 0, 1800), 2000)
    assert [tick.day for tick in chart.ticks] == [START + timedelta(days=i) for i in range(4)]
    # a bar is centred over its own label
    bar = chart.bars[0]
    assert bar.x + bar.width / 2 == pytest.approx(chart.ticks[0].x)


def test_bars_follow_the_order_of_the_days():
    xs = [bar.x for bar in calorie_chart(days(1, 2, 3, 4), 2000).bars]
    assert xs == sorted(xs)


# --- weight line ---

def kg_entries(*kgs: float):
    return [(START + timedelta(days=7 * i), kg) for i, kg in enumerate(kgs)]


def test_no_line_without_two_points():
    assert weight_chart([]) is None
    assert weight_chart(kg_entries(80)) is None


def test_heavier_weights_are_drawn_higher_up():
    chart = weight_chart(kg_entries(82, 80, 81))
    high, low, mid = (p.y for p in chart.points)
    assert high < mid < low  # smaller y = higher on the screen


def test_points_are_spaced_by_date_not_by_count():
    entries = [(START, 80), (START + timedelta(days=1), 79.5), (START + timedelta(days=9), 79)]
    xs = [p.x for p in weight_chart(entries).points]
    assert xs[0] == pytest.approx(LEFT)
    assert xs[2] - xs[1] == pytest.approx((xs[1] - xs[0]) * 8)


def test_the_line_stays_inside_the_plot():
    chart = weight_chart(kg_entries(90, 60, 75))
    assert all(TOP <= p.y <= HEIGHT and LEFT <= p.x <= WIDTH for p in chart.points)
    assert chart.low_kg < 60 and chart.high_kg > 90


def test_flat_weight_does_not_divide_by_zero():
    chart = weight_chart(kg_entries(80, 80, 80))
    assert chart is not None and chart.high_kg > chart.low_kg


def test_path_walks_through_every_point():
    chart = weight_chart(kg_entries(80, 79, 78))
    assert chart.path.startswith("M") and chart.path.count("L") == 2


def test_goal_line_only_when_the_goal_fits_on_the_chart():
    near = weight_chart(kg_entries(80, 79), target_kg=78.5)
    far = weight_chart(kg_entries(80, 79), target_kg=60)
    assert near.target_y is not None
    assert far.target_y is None and far.target_kg == 60  # still reported, just not drawn
    assert weight_chart(kg_entries(80, 79)).target_y is None
