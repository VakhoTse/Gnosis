from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from gnosis.config import Settings
from gnosis.db.repositories import AccountRepository
from gnosis.main import create_app
from gnosis.models import AuthSession

PASSWORD = "correct horse battery staple"


def app_for(tmp_path: Path, **overrides: object):
    return create_app(Settings(gnosis_data_dir=str(tmp_path / "data"), **overrides))


def setup_account(client: TestClient, name: str = "Ada") -> str:
    response = client.post("/api/setup", json={"name": name, "password": PASSWORD})
    assert response.status_code == 201
    return response.json()["csrf_token"]


def test_first_run_setup_creates_one_account_and_secure_session(tmp_path: Path) -> None:
    app = app_for(tmp_path)
    with TestClient(app, base_url="https://testserver") as client:
        status = client.get("/api/session").json()
        assert status == {
            "setup_required": True,
            "authenticated": False,
            "name": None,
            "access_mode": None,
            "csrf_token": None,
        }
        response = client.post("/api/setup", json={"name": "  Ada  ", "password": PASSWORD})
        assert response.status_code == 201
        body = response.json()
        assert body["name"] == "Ada"
        assert body["access_mode"] == "private"
        cookie_header = response.headers["set-cookie"].lower()
        assert "httponly" in cookie_header
        assert "secure" in cookie_header
        assert "samesite=lax" in cookie_header

        with Session(app.state.engine) as db:
            account = AccountRepository(db).get()
            assert account is not None
            assert account.name == "Ada"
            assert account.password_hash.startswith("$argon2id$")
            assert account.password_hash != PASSWORD
            sessions = db.scalars(select(AuthSession)).all()
            assert len(sessions) == 1
            assert sessions[0].csrf_token == body["csrf_token"]
            assert sessions[0].token_hash != client.cookies.get("gnosis_session")

        status = client.get("/api/session").json()
        assert status == {
            "setup_required": False,
            "authenticated": True,
            "name": "Ada",
            "access_mode": "private",
            "csrf_token": body["csrf_token"],
        }
        repeat = client.post("/api/setup", json={"name": "Eve", "password": PASSWORD})
        assert repeat.status_code == 409


def test_login_accepts_correct_password_and_rejects_wrong_password(tmp_path: Path) -> None:
    app = app_for(tmp_path)
    with TestClient(app, base_url="https://testserver") as client:
        csrf = setup_account(client)
        assert client.post("/api/logout", headers={"X-CSRF-Token": csrf}).status_code == 200
        assert client.get("/api/session").json()["authenticated"] is False

        assert client.post("/api/login", json={"password": "wrong password"}).status_code == 401
        response = client.post("/api/login", json={"password": PASSWORD})
        assert response.status_code == 200
        body = response.json()
        assert body["name"] == "Ada"
        assert body["csrf_token"] != csrf
        assert "secure" in response.headers["set-cookie"].lower()
        assert client.get("/api/session").json()["csrf_token"] == body["csrf_token"]


def test_write_routes_require_session_and_csrf_token(tmp_path: Path) -> None:
    app = app_for(tmp_path)
    with TestClient(app, base_url="https://testserver") as client:
        assert client.post("/api/logout").status_code == 401
        assert client.post("/api/logout", headers={"X-CSRF-Token": "x"}).status_code == 401

        csrf = setup_account(client)
        assert client.post("/api/logout").status_code == 403
        assert client.post("/api/logout", headers={"X-CSRF-Token": "wrong"}).status_code == 403
        assert client.get("/api/session").json()["authenticated"] is True

        response = client.post("/api/logout", headers={"X-CSRF-Token": csrf})
        assert response.status_code == 200
        assert client.get("/api/session").json()["authenticated"] is False
        assert client.post("/api/logout", headers={"X-CSRF-Token": csrf}).status_code == 401


def test_too_many_failed_logins_are_rate_limited(tmp_path: Path) -> None:
    app = app_for(tmp_path, login_max_attempts=3, login_window_seconds=60)
    with TestClient(app, base_url="https://testserver") as client:
        csrf = setup_account(client)
        assert client.post("/api/logout", headers={"X-CSRF-Token": csrf}).status_code == 200
        for _ in range(3):
            response = client.post("/api/login", json={"password": "wrong password"})
            assert response.status_code == 401
        limited = client.post("/api/login", json={"password": PASSWORD})
        assert limited.status_code == 429


def test_expired_session_is_rejected(tmp_path: Path) -> None:
    app = app_for(tmp_path)
    with TestClient(app, base_url="https://testserver") as client:
        csrf = setup_account(client)
        with Session(app.state.engine) as db:
            db.execute(update(AuthSession).values(expires_at="2000-01-01T00:00:00+00:00"))
            db.commit()
        assert client.get("/api/session").json()["authenticated"] is False
        assert client.post("/api/logout", headers={"X-CSRF-Token": csrf}).status_code == 401
