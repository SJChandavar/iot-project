"""Pytest fixtures providing isolated Flask app and SQLite database per test."""

import os
import sys
import pytest

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

import database  # noqa: E402
from app import create_app  # noqa: E402
from config import TestConfig  # noqa: E402
from services.simulator import simulator  # noqa: E402


@pytest.fixture()
def app(tmp_path):
    db_file = tmp_path / "test_agri.db"

    class IsolatedTestConfig(TestConfig):
        DATABASE_PATH = str(db_file)
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{db_file}"
        TESTING = True
        SIMULATION_AUTO_START = False

    simulator.stop()
    flask_app = create_app(
        IsolatedTestConfig,
        seed_db=True,
        with_history=False,
        auto_start_simulator=False,
    )
    yield flask_app
    simulator.stop()
    database.dispose_engine()


@pytest.fixture()
def client(app):
    return app.test_client()
