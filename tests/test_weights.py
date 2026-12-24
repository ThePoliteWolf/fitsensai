from datetime import date

import pytest

from app.weights import (
    change_over, delete_weight, latest_weight, parse_weight, recent_weights, save_weight, weights_since,
)

D = date(2026, 1, 10)


# --- reading what the person typed ---

@pytest.mark.parametrize("text, expected", [
    ("72", 72.0), ("72.46", 72.5), ("72,5", 72.5), (" 70 ", 70.0), ("25", 25.0), ("400", 400.0),
])
def test_parse_weight_accepts_sensible_input(text, expected):
    assert parse_weight(text) == expected


@pytest.mark.parametrize("text", ["", "abc", "nan", "inf", "-inf", "24.9", "400.1", "-5", "0", "7 2", "1e9"])
def test_parse_weight_rejects_nonsense_with_a_friendly_message(text):
    with pytest.raises(ValueError, match="between 25 and 400"):
        parse_weight(text)


# --- saving ---

def test_saving_twice_on_the_same_day_replaces_the_entry(session):
    save_weight(session, "1", D, 80.0)
    save_weight(session, "1", D, 79.4)
    entries = recent_weights(session, "1", 10)
    assert [(e.day, e.weight_kg) for e in entries] == [(D, 79.4)]


def test_each_person_has_their_own_entry_for_the_same_day(session):
    save_weight(session, "1", D, 80.0)
    save_weight(session, "2", D, 55.0)
    assert latest_weight(session, "1").weight_kg == 80.0
    assert latest_weight(session, "2").weight_kg == 55.0


def test_delete_only_removes_your_own_entry(session):
    mine = save_weight(session, "1", D, 80.0)
    delete_weight(session, "2", mine.id)  # someone else tries
    assert latest_weight(session, "1") is not None
    delete_weight(session, "1", mine.id)
    assert latest_weight(session, "1") is None
    delete_weight(session, "1", 9999)  # unknown id: quietly nothing


# --- reading back ---

def seed(session, owner="1"):
    for day, kg in [(date(2026, 1, 1), 82.0), (date(2026, 1, 8), 81.0), (date(2026, 1, 15), 80.5), (date(2026, 1, 20), 80.0)]:
        save_weight(session, owner, day, kg)


def test_weights_since_is_oldest_first_and_respects_the_start(session):
    seed(session)
    entries = weights_since(session, "1", date(2026, 1, 8))
    assert [e.weight_kg for e in entries] == [81.0, 80.5, 80.0]


def test_recent_weights_is_newest_first_and_limited(session):
    seed(session)
    assert [e.weight_kg for e in recent_weights(session, "1", 2)] == [80.0, 80.5]


def test_latest_weight_is_none_for_a_new_person(session):
    assert latest_weight(session, "1") is None


def test_change_over_compares_with_the_oldest_entry_in_the_window(session):
    seed(session)
    entries = weights_since(session, "1", date(2026, 1, 1))
    assert change_over(entries, 30) == -2.0  # 80.0 vs 82.0
    assert change_over(entries, 14) == -1.0  # window starts 6 Jan: 81.0 -> 80.0
    assert change_over(entries, 3) is None  # only the latest entry falls inside


def test_change_over_needs_two_entries(session):
    save_weight(session, "1", D, 80.0)
    assert change_over(weights_since(session, "1", D), 30) is None
