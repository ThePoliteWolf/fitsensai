import socket
import threading
import time
from pathlib import Path

import pytest

import app.db
from app.config import Settings
from app.main import create_app
from tests.helpers import fake_llm


@pytest.fixture
def black_hole():
    """A 'database' that accepts TCP connections and then never says a word.

    This is what a network that swallows Postgres traffic looks like: TCP connects,
    the handshake never completes, and an unprotected client hangs forever.
    """
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(5)
    held = []
    stop = threading.Event()

    def accept_and_ignore():
        server.settimeout(0.2)
        while not stop.is_set():
            try:
                held.append(server.accept()[0])
            except OSError:
                continue

    thread = threading.Thread(target=accept_and_ignore, daemon=True)
    thread.start()
    yield server.getsockname()[1]
    stop.set()
    thread.join()
    for conn in held:
        conn.close()
    server.close()


def test_silent_database_fails_fast_with_a_clear_message(black_hole, monkeypatch):
    monkeypatch.setattr(app.db, "CONNECT_TIMEOUT_SECONDS", 1)
    settings = Settings(_env_file=None, database_url=f"postgresql://u:p@127.0.0.1:{black_hole}/db")

    started = time.monotonic()
    with pytest.raises(RuntimeError, match="Can't connect to the database"):
        create_app(settings, ask_llm=fake_llm)

    assert time.monotonic() - started < 10  # would be "forever" without the timeout


def test_unopenable_database_gives_a_clear_startup_error(tmp_path):
    missing_dir = Path(tmp_path) / "does" / "not" / "exist" / "app.db"
    settings = Settings(_env_file=None, database_url=f"sqlite:///{missing_dir}")
    with pytest.raises(RuntimeError, match="Can't connect to the database"):
        create_app(settings, ask_llm=fake_llm)


def test_a_column_added_later_is_added_to_an_existing_table_without_losing_rows(tmp_path):
    """An old database (before carry-over existed) must keep working: same rows, new column defaulted to on."""
    from sqlalchemy import create_engine, text

    from app.db import Base, add_missing_columns
    from app import models  # noqa: F401

    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with engine.begin() as connection:  # the preferences table exactly as it was before the column existed
        connection.execute(text("CREATE TABLE preferences (owner VARCHAR NOT NULL PRIMARY KEY, roast BOOLEAN NOT NULL)"))
        connection.execute(text("INSERT INTO preferences (owner, roast) VALUES ('1', 0)"))
    Base.metadata.create_all(engine)  # leaves the old table alone, which is the problem we're solving

    add_missing_columns(engine)
    add_missing_columns(engine)  # safe to run on every start

    with engine.connect() as connection:
        row = connection.execute(text("SELECT owner, roast, carryover FROM preferences")).one()
    assert tuple(row) == ("1", 0, 1)


def test_meals_saved_before_labels_existed_keep_working_with_no_label(tmp_path):
    """The same migration, for the nullable meal label: old rows stay, and simply have no label."""
    from sqlalchemy import create_engine, text

    from app import models  # noqa: F401
    from app.db import Base, add_missing_columns

    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with engine.begin() as connection:  # meals exactly as they were before `slot` existed
        connection.execute(text(
            "CREATE TABLE meals (id INTEGER PRIMARY KEY, owner VARCHAR NOT NULL, eaten_on DATE NOT NULL, "
            "raw_text TEXT NOT NULL, created_at DATETIME NOT NULL)"))
        connection.execute(text("INSERT INTO meals VALUES (1, '1', '2026-01-05', '2 eggs', '2026-01-05 03:00:00')"))
    Base.metadata.create_all(engine)

    add_missing_columns(engine)

    with engine.connect() as connection:
        row = connection.execute(text("SELECT raw_text, slot FROM meals")).one()
    assert tuple(row) == ("2 eggs", None)
