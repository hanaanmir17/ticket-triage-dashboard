import os

import pytest

from app import create_app
from app import db as _db


@pytest.fixture()
def app(tmp_path):
    # A real (temp) file-backed SQLite DB is used instead of ":memory:" so
    # that every connection Flask opens during a test (test client requests,
    # direct db.session use, etc.) sees the same data -- an in-memory SQLite
    # DB is otherwise reset per-connection under Flask-SQLAlchemy's default
    # pooling, which causes flaky "table not found"/empty-data failures.
    db_path = tmp_path / "test_tickets.db"
    application = create_app(
        {
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_path}",
            "TESTING": True,
        }
    )
    yield application


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def db(app):
    with app.app_context():
        yield _db
