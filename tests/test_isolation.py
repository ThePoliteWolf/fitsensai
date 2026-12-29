"""The most important tests in the project: one person must never touch another person's data."""

from tests.helpers import HTMX, fake_llm, item_form

DAY = "2026-01-05"
GOAL = {"calories": "2000", "protein_g": "120", "carbs_g": "220", "fat_g": "60"}


def log_meal(browser, raw_text="2 eggs", **overrides):
    response = browser.post("/meals", data=item_form(day=DAY, raw_text=raw_text, **overrides), headers=HTMX)
    assert response.status_code == 204
    return response


def home(browser) -> str:
    return browser.get(f"/?day={DAY}").text


def test_you_only_see_your_own_meals(browser_for):
    priya, rahul = browser_for("priya@example.com"), browser_for("rahul@example.com")
    log_meal(priya, raw_text="priyas secret paneer")
    log_meal(rahul, raw_text="rahuls dal")

    assert "priyas secret paneer" in home(priya)
    assert "rahuls dal" not in home(priya)
    assert "rahuls dal" in home(rahul)
    assert "priyas secret paneer" not in home(rahul)


def test_you_cannot_delete_someone_elses_meal_even_by_guessing_its_id(browser_for):
    priya, rahul = browser_for("priya@example.com"), browser_for("rahul@example.com")
    log_meal(priya, raw_text="priyas meal")  # this is meal id 1

    rahul.post("/meals/1/delete", data={"day": DAY})  # Rahul tries to delete it

    assert "priyas meal" in home(priya)


def test_totals_and_week_strip_only_count_your_own_food(browser_for):
    priya, rahul = browser_for("priya@example.com"), browser_for("rahul@example.com")
    log_meal(priya, calories="731")  # an unusual number, so it can't match CSS class names like slate-900
    assert "731" in home(priya)
    assert "731" not in home(rahul)


def test_goals_are_separate_per_person(browser_for):
    priya, rahul = browser_for("priya@example.com"), browser_for("rahul@example.com")
    priya.post("/goals/save", data=GOAL, headers=HTMX)

    assert 'value="2000"' in priya.get("/goals").text
    assert 'value="2000"' not in rahul.get("/goals").text

    rahul.post("/goals/save", data={**GOAL, "calories": "1700"}, headers=HTMX)
    assert 'value="2000"' in priya.get("/goals").text  # Rahul's save didn't overwrite hers
    assert 'value="1700"' in rahul.get("/goals").text


def test_remembered_foods_are_private_and_never_reach_another_persons_prompt(app, browser_for):
    prompts: list[str] = []

    def spy(system_prompt: str, text: str) -> str:
        prompts.append(system_prompt)
        return fake_llm(system_prompt, text)

    app.state.ask_llm = spy
    priya, rahul = browser_for("priya@example.com"), browser_for("rahul@example.com")
    log_meal(priya, name="Priyas Special Thali", unit="plate", remember="1")

    assert "Priyas Special Thali" in priya.get("/").text  # shows up as her tap-to-add chip
    assert "Priyas Special Thali" not in rahul.get("/").text

    rahul.post("/parse", data={"text": "2 eggs", "day": DAY}, headers=HTMX)
    priya.post("/parse", data={"text": "2 eggs", "day": DAY}, headers=HTMX)
    rahuls_prompt, priyas_prompt = prompts
    assert "Priyas Special Thali" not in rahuls_prompt
    assert "Priyas Special Thali" in priyas_prompt


def test_remembered_numbers_are_not_applied_to_other_people(browser_for):
    priya, rahul = browser_for("priya@example.com"), browser_for("rahul@example.com")
    log_meal(priya, calories="120", remember="1")  # Priya: "2 eggs = 120 kcal"

    response = rahul.post("/parse", data={"text": "2 eggs", "day": DAY}, headers=HTMX)
    assert 'value="120"' not in response.text  # Rahul still gets the AI's own 155
    assert "saved numbers" not in response.text


def test_deleting_my_account_leaves_everyone_else_untouched(browser_for):
    priya, rahul = browser_for("priya@example.com"), browser_for("rahul@example.com")
    log_meal(priya, raw_text="priyas meal", remember="1")
    priya.post("/goals/save", data=GOAL, headers=HTMX)
    log_meal(rahul, raw_text="rahuls meal", remember="1")
    rahul.post("/goals/save", data={**GOAL, "calories": "1700"}, headers=HTMX)

    assert priya.post("/account/delete", data={"confirm": "DELETE"}).status_code == 303

    assert "rahuls meal" in home(rahul)
    assert 'value="1700"' in rahul.get("/goals").text
    assert priya.get(f"/?day={DAY}").status_code == 303  # Priya's session no longer works


def test_two_people_can_remember_the_same_food_name_independently(browser_for):
    priya, rahul = browser_for("priya@example.com"), browser_for("rahul@example.com")
    log_meal(priya, calories="100", remember="1")
    log_meal(rahul, calories="200", remember="1")  # same name+unit: must not collide

    assert 'value="100"' in priya.post("/parse", data={"text": "x", "day": DAY}, headers=HTMX).text
    assert 'value="200"' in rahul.post("/parse", data={"text": "x", "day": DAY}, headers=HTMX).text


def test_every_data_route_demands_a_login(client):
    for method, path in [
        ("get", f"/?day={DAY}"), ("get", "/?saved=1"), ("get", "/goals"), ("get", "/account"),
        ("post", "/parse"), ("post", "/meals"), ("post", "/meals/1/delete"),
        ("post", "/goals/save"), ("post", "/goals/calculate"), ("post", "/account/delete"),
        ("get", "/progress"), ("post", "/weight"), ("post", "/weight/1/delete"),
        ("post", "/activities"), ("post", "/activities/1/delete"), ("post", "/account/roast"),
    ]:
        response = getattr(client, method)(path)
        assert response.status_code == 303, f"{method.upper()} {path} did not require login"
        assert response.headers["location"] == "/login"
