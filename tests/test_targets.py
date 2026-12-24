import pytest

from app.targets import BodyStats, calculate_targets, feet_inches_to_cm, maintenance_calories


def stats(**overrides) -> BodyStats:
    base = dict(
        weight_kg=80, height_cm=175, age=30, sex="male",
        activity="moderate", target_weight_kg=80, pace_kg_per_week=0.5,
    )
    return BodyStats(**{**base, **overrides})


def test_feet_inches_to_cm():
    assert feet_inches_to_cm(5, 9) == pytest.approx(175.26)
    assert feet_inches_to_cm(6) == pytest.approx(182.88)


def test_maintenance_matches_mifflin_st_jeor():
    # BMR = 10*80 + 6.25*175 - 5*30 + 5 = 1748.75; x1.55 activity
    assert maintenance_calories(stats()) == pytest.approx(1748.75 * 1.55)


def test_maintain_weight_eats_at_maintenance():
    assert calculate_targets(stats()).calories == round(1748.75 * 1.55)


def test_losing_weight_creates_a_deficit():
    result = calculate_targets(stats(target_weight_kg=72))
    # 0.5 kg/week = 550 kcal/day below maintenance
    assert result.calories == round(1748.75 * 1.55 - 550)


def test_gaining_weight_creates_a_surplus():
    result = calculate_targets(stats(target_weight_kg=85))
    assert result.calories == round(1748.75 * 1.55 + 550)


def test_deficit_is_capped_at_a_quarter_of_maintenance():
    result = calculate_targets(stats(target_weight_kg=60, pace_kg_per_week=2))
    assert result.calories == round(1748.75 * 1.55 * 0.75)


def test_calorie_floor_applies():
    tiny = stats(weight_kg=45, height_cm=150, age=60, sex="female",
                 activity="sedentary", target_weight_kg=40, pace_kg_per_week=1)
    assert calculate_targets(tiny).calories == 1200


def test_protein_uses_target_weight_when_losing():
    assert calculate_targets(stats(target_weight_kg=70)).protein_g == round(70 * 1.6)


def test_macros_roughly_add_up_to_calories():
    result = calculate_targets(stats(target_weight_kg=72))
    total = result.protein_g * 4 + result.carbs_g * 4 + result.fat_g * 9
    assert total == pytest.approx(result.calories, abs=20)
