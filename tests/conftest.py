import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app import models  # noqa: F401  (registers the tables)
from app.config import Settings
from app.db import Base
from app.main import create_app
from tests.helpers import fake_llm


@pytest.fixture
def session():
    """A throwaway in-memory database for service-level tests (no web app involved)."""
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        yield s


@pytest.fixture
def settings(tmp_path):
    """Local-dev style settings: no Google credentials, so the dev login is available."""
    return Settings(
        session_secret="test-secret",
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        _env_file=None,
    )


@pytest.fixture
def app(settings):
    return create_app(settings, ask_llm=fake_llm)


@pytest.fixture
def client(app):
    with TestClient(app, follow_redirects=False) as c:
        yield c


def sign_in(client: TestClient, email: str = "me@example.com") -> TestClient:
    assert client.post("/dev/login", data={"email": email}).status_code == 303
    return client


@pytest.fixture
def logged_in(client):
    return sign_in(client)


@pytest.fixture
def browser_for(app):
    """Factory: a separate browser (own cookie jar) signed in as the given person.

    Use it twice to get two people using the same live app at the same time.
    """
    created = []

    def make(email: str) -> TestClient:
        browser = TestClient(app, follow_redirects=False)
        created.append(browser)
        return sign_in(browser, email)

    yield make
    for browser in created:
        browser.close()
