import logging
from datetime import date

from sqlalchemy import create_engine

from app.config import Settings
from app.main import create_app, describe_database
from app.parser import ParsedItem
from app.services import save_meal
from tests.helpers import fake_llm

LOGGER = "uvicorn.error"


def make_app(tmp_path):
    settings = Settings(_env_file=None, database_url=f"sqlite:///{tmp_path / 'log.db'}")
    return create_app(settings, ask_llm=fake_llm)


def startup_message(tmp_path, caplog) -> str:
    caplog.clear()
    with caplog.at_level(logging.INFO, logger=LOGGER):
        make_app(tmp_path)
    (message,) = [m for r in caplog.records if (m := r.getMessage()).startswith("Database:")]
    return message


def test_startup_says_which_database_and_how_much_is_in_it(tmp_path, caplog):
    message = startup_message(tmp_path, caplog)
    assert "sqlite local file" in message
    assert "accounts: 0" in message
    assert "waiting to be claimed: 0" in message


def test_startup_counts_old_meals_nobody_has_claimed(tmp_path, caplog):
    item = ParsedItem(name="Egg", quantity=1, unit="piece", grams=50, calories=78, protein_g=6, carbs_g=1, fat_g=5)
    with make_app(tmp_path).state.session_factory() as session:
        save_meal(session, "me", date(2026, 1, 5), "an egg", [item])
    assert "waiting to be claimed: 1" in startup_message(tmp_path, caplog)


def test_description_never_contains_the_database_password_or_user():
    engine = create_engine("postgresql+psycopg://neonuser:SuperSecret123@ep-example.neon.tech/neondb")
    described = describe_database(engine)
    assert "ep-example.neon.tech/neondb" in described
    assert "SuperSecret123" not in described and "neonuser" not in described
