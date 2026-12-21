import json
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from gnosis.config import Settings
from gnosis.db.repositories import (
    AccountRepository,
    AuditRepository,
    NerveRepository,
)
from gnosis.main import create_app
from gnosis.models import Nerve, NerveVersion

PASSWORD = "correct horse battery staple"


def seed_nerve(app) -> str:
    with Session(app.state.engine) as db:
        row = NerveRepository(db).create(
            slug="plain-replies",
            title="Write plain replies",
            region="model_layer",
            trigger={"always": True},
            action="Use plain words.",
            priority=70,
            status="active",
        )
        db.commit()
        return row.id


def setup_client(client: TestClient) -> dict[str, str]:
    response = client.post("/api/setup", json={"name": "Ada", "password": PASSWORD})
    assert response.status_code == 201
    return {"X-CSRF-Token": response.json()["csrf_token"]}


def test_edit_creates_version_closes_old_and_writes_audit(tmp_path: Path) -> None:
    app = create_app(Settings(gnosis_data_dir=str(tmp_path / "data")))
    with TestClient(app, base_url="https://testserver") as client:
        headers = setup_client(client)
        nerve_id = seed_nerve(app)

        response = client.patch(
            f"/api/nerves/{nerve_id}",
            json={
                "expected_version": 1,
                "title": "Write very plain replies",
                "priority": 80,
                "requires": ["tool_calling"],
                "trigger": {"keyword": "hello"},
            },
            headers=headers,
        )
        assert response.status_code == 200
        edited = response.json()
        assert edited["version"] == 2
        assert edited["title"] == "Write very plain replies"
        assert edited["priority"] == 80
        assert edited["requires"] == ["tool_calling"]
        assert edited["trigger"] == {"keyword": "hello"}

        versions = client.get(f"/api/nerves/{nerve_id}/versions")
        assert versions.status_code == 200
        history = versions.json()
        assert [item["version"] for item in history] == [1, 2]
        assert history[0]["snapshot"]["title"] == "Write plain replies"
        assert history[0]["snapshot"]["priority"] == 70
        assert history[0]["snapshot"]["requires"] == []
        assert history[0]["valid_to"] is not None
        assert history[0]["valid_to"] == history[1]["valid_from"]
        assert history[1]["valid_to"] is None
        assert history[1]["snapshot"]["title"] == "Write very plain replies"
        assert history[1]["snapshot"]["trigger"] == {"keyword": "hello"}

        with Session(app.state.engine) as db:
            account = AccountRepository(db).get()
            assert account is not None
            audits = AuditRepository(db).entries(entity_type="nerve", entity_id=nerve_id)
            assert len(audits) == 1
            assert audits[0].action == "nerve.update"
            assert audits[0].actor == account.id
            assert json.loads(audits[0].data_json) == {
                "version": 2,
                "previous_version": 1,
                "changes": {
                    "title": "Write very plain replies",
                    "priority": 80,
                    "requires": ["tool_calling"],
                    "trigger": {"keyword": "hello"},
                },
            }

        second = client.patch(
            f"/api/nerves/{nerve_id}",
            json={"expected_version": 2, "why": "Plain replies are easier to read."},
            headers=headers,
        )
        assert second.status_code == 200
        assert second.json()["version"] == 3
        history = client.get(f"/api/nerves/{nerve_id}/versions").json()
        assert [item["version"] for item in history] == [1, 2, 3]
        assert history[0]["valid_to"] is not None
        assert history[1]["valid_to"] is not None
        assert history[2]["valid_to"] is None

        stale = client.patch(
            f"/api/nerves/{nerve_id}",
            json={"expected_version": 1, "title": "Stale edit"},
            headers=headers,
        )
        assert stale.status_code == 409
        assert client.get(f"/api/nerves/{nerve_id}/versions").json() == history
        with Session(app.state.engine) as db:
            assert db.get(Nerve, nerve_id).version == 3
            assert len(AuditRepository(db).entries(entity_type="nerve")) == 2


def test_restore_creates_new_version_from_old(tmp_path: Path) -> None:
    app = create_app(Settings(gnosis_data_dir=str(tmp_path / "data")))
    with TestClient(app, base_url="https://testserver") as client:
        headers = setup_client(client)
        nerve_id = seed_nerve(app)

        assert (
            client.patch(
                f"/api/nerves/{nerve_id}",
                json={"expected_version": 1, "title": "Second title", "priority": 90},
                headers=headers,
            ).status_code
            == 200
        )
        assert (
            client.patch(
                f"/api/nerves/{nerve_id}",
                json={"expected_version": 2, "action": "Third action."},
                headers=headers,
            ).status_code
            == 200
        )
        before = client.get(f"/api/nerves/{nerve_id}/versions").json()
        assert [item["version"] for item in before] == [1, 2, 3]
        original = before[0]["snapshot"]

        restored = client.post(
            f"/api/nerves/{nerve_id}/restore",
            json={"version": 1, "expected_version": 3},
            headers=headers,
        )
        assert restored.status_code == 200
        body = restored.json()
        assert body["version"] == 4
        assert body["title"] == "Write plain replies"
        assert body["priority"] == 70
        assert body["action"] == "Use plain words."

        after = client.get(f"/api/nerves/{nerve_id}/versions").json()
        assert [item["version"] for item in after] == [1, 2, 3, 4]
        for prior, current in zip(before, after[:3], strict=True):
            assert current["version"] == prior["version"]
            assert current["snapshot"] == prior["snapshot"]
            assert current["valid_from"] == prior["valid_from"]
            assert current["reason"] == prior["reason"]
        assert before[2]["valid_to"] is None
        assert after[0]["valid_to"] is not None
        assert after[1]["valid_to"] is not None
        assert after[3]["snapshot"] == original
        assert after[3]["reason"] == "restored from version 1"
        assert after[3]["valid_to"] is None
        assert after[2]["valid_to"] == after[3]["valid_from"]

        with Session(app.state.engine) as db:
            audits = AuditRepository(db).entries(entity_type="nerve")
            assert [row.action for row in audits] == [
                "nerve.update",
                "nerve.update",
                "nerve.restore",
            ]
            assert json.loads(audits[-1].data_json) == {
                "version": 4,
                "previous_version": 3,
                "restored_from": 1,
            }
            versions = (
                db.query(NerveVersion)
                .filter(NerveVersion.nerve_id == nerve_id)
                .order_by(NerveVersion.version)
                .all()
            )
            assert len(versions) == 4

        missing_version = client.post(
            f"/api/nerves/{nerve_id}/restore",
            json={"version": 99, "expected_version": 4},
            headers=headers,
        )
        assert missing_version.status_code == 404
        stale = client.post(
            f"/api/nerves/{nerve_id}/restore",
            json={"version": 1, "expected_version": 3},
            headers=headers,
        )
        assert stale.status_code == 409


def test_edit_rolls_back_when_audit_write_fails(tmp_path: Path, monkeypatch) -> None:
    app = create_app(Settings(gnosis_data_dir=str(tmp_path / "data")))
    with TestClient(app, base_url="https://testserver", raise_server_exceptions=False) as client:
        headers = setup_client(client)
        nerve_id = seed_nerve(app)

        def boom(self, **kwargs):
            raise RuntimeError("audit log is unavailable")

        monkeypatch.setattr(AuditRepository, "add", boom)
        failed = client.patch(
            f"/api/nerves/{nerve_id}",
            json={"expected_version": 1, "title": "Should not stick"},
            headers=headers,
        )
        assert failed.status_code == 500

        with Session(app.state.engine) as db:
            row = db.get(Nerve, nerve_id)
            assert row is not None
            assert row.title == "Write plain replies"
            assert row.version == 1
            assert db.query(NerveVersion).filter_by(nerve_id=nerve_id).count() == 0
            assert AuditRepository(db).entries() == []

        monkeypatch.undo()
        ok = client.patch(
            f"/api/nerves/{nerve_id}",
            json={"expected_version": 1, "title": "Second title"},
            headers=headers,
        )
        assert ok.status_code == 200
        assert ok.json()["version"] == 2

        monkeypatch.setattr(AuditRepository, "add", boom)
        failed_restore = client.post(
            f"/api/nerves/{nerve_id}/restore",
            json={"version": 1, "expected_version": 2},
            headers=headers,
        )
        assert failed_restore.status_code == 500
        with Session(app.state.engine) as db:
            row = db.get(Nerve, nerve_id)
            assert row is not None
            assert row.title == "Second title"
            assert row.version == 2
            versions = (
                db.query(NerveVersion)
                .filter(NerveVersion.nerve_id == nerve_id)
                .order_by(NerveVersion.version)
                .all()
            )
            assert [item.version for item in versions] == [1, 2]
            assert len(AuditRepository(db).entries()) == 1


def test_edit_route_checks_auth_csrf_and_input(tmp_path: Path) -> None:
    app = create_app(Settings(gnosis_data_dir=str(tmp_path / "data")))
    with TestClient(app, base_url="https://testserver") as client:
        headers = setup_client(client)
        nerve_id = seed_nerve(app)

        anonymous = TestClient(app, base_url="https://testserver").patch(
            f"/api/nerves/{nerve_id}",
            json={"expected_version": 1, "title": "No session"},
        )
        assert anonymous.status_code == 401

        no_csrf = client.patch(
            f"/api/nerves/{nerve_id}",
            json={"expected_version": 1, "title": "No csrf"},
        )
        assert no_csrf.status_code == 403

        for payload in (
            {"expected_version": 1},
            {"expected_version": 1, "region": "unknown"},
            {"expected_version": 1, "requires": ["telepathy"]},
            {"expected_version": 1, "trigger": {"bogus": "x"}},
            {"expected_version": 1, "slug": "Not A Slug"},
            {"expected_version": 1, "priority": 0},
        ):
            response = client.patch(f"/api/nerves/{nerve_id}", json=payload, headers=headers)
            assert response.status_code == 422, payload

        missing = client.patch(
            "/api/nerves/does-not-exist",
            json={"expected_version": 1, "title": "Nothing"},
            headers=headers,
        )
        assert missing.status_code == 404
        assert client.get("/api/nerves/does-not-exist/versions").status_code == 404
