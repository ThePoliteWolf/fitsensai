"""The day selected on the dashboard follows the user through workout logging."""
from datetime import timedelta
from html import unescape

from tests.helpers import saved_workout, workout


def test_past_day_workout_links_and_planner(logged_in, settings):
    day = settings.today() - timedelta(days=8)
    home = unescape(logged_in.get(f"/?day={day}").text)
    assert "What did you train?" in home
    assert "Today’s workout" not in home
    assert "What did you eat?" in home
    for view in ("", "quick&", "library&", "saved&"):
        url = f"/workouts?{view}day={day}"
        assert f'href="{url}"' in home
        page = logged_in.get(url).text
        assert f'data-day="{day}"' in page
        assert f'id="w-back" href="/?day={day}"' in page
        assert f'<time datetime="{day}">' in page
        assert f'href="/workouts?saved&amp;day={day}"' in page


def test_backdated_workout_stays_on_original_day_after_retry_and_edit(logged_in, settings):
    day = settings.today() - timedelta(days=1)
    body = workout()
    response = logged_in.post(f"/workouts/log?day={day}", json=body)
    response.raise_for_status()
    activity = response.json()["id"]
    assert saved_workout(logged_in, body)["id"] == activity
    edited = saved_workout(logged_in, {**body, "minutes": 45}, activity)
    assert edited["day"] == day.isoformat()
    assert edited["minutes"] == 45
    link = f'href="/workouts?activity={activity}"'
    assert logged_in.get(f"/?day={day}").text.count(link) == 1
    assert link not in logged_in.get("/").text


def test_workout_defaults_to_today_and_rejects_invalid_dates(logged_in, settings):
    today = settings.today()
    assert "Today’s workout" in logged_in.get("/").text
    assert saved_workout(logged_in, workout())["day"] == today.isoformat()
    for day in (today + timedelta(days=1), "invalid"):
        assert logged_in.get(f"/workouts?day={day}").status_code == 422
        assert logged_in.post(f"/workouts/log?day={day}", json=workout()).status_code == 422
