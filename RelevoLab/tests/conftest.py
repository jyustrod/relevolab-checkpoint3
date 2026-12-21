import re
from pathlib import Path

import pytest

from relevolab import create_app, db


ROOT = Path(__file__).resolve().parents[1]
NOW = 1797613200


@pytest.fixture
def app(tmp_path):
    app = create_app({
        "TESTING": True,
        "DATABASE": str(tmp_path / "test.sqlite3"),
        "NOW": lambda: NOW,
        "DEMO": True,
    })
    with app.app_context():
        db.seed(db.connection(), NOW)
    return app


def token(html):
    return re.search(r'name="csrf_token" value="([^"]+)"', html.decode()).group(1)


def log_in(client, username):
    response = client.get("/login")
    return client.post("/login", data={
        "username": username, "password": "AulaDemo2026!", "csrf_token": token(response.data),
    })


def submit(client, path, values=None):
    return client.post(path, data={"csrf_token": token(client.get("/").data), **(values or {})})
