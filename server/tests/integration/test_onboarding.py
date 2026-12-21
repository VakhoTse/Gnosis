import json
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from gnosis.config import Settings
from gnosis.db.repositories import AuditRepository, MemoryRepository, NerveRepository
from gnosis.main import create_app
from gnosis.models import NerveVersion

PASSWORD = "correct horse battery staple"


def setup_client(client: TestClient) -> dict[str, str]:
    response = client.post("/api/setup", json={"name": "Ada", "password": PASSWORD})
    assert response.status_code == 201
    return {"X-CSRF-Token": response.json()["csrf_token"]}


def flatten(preview: dict) -> list[dict]:
    return [item for pack in preview["packs"] for item in pack["items"]]


def test_questions_preview_maps_answers_without_creating(tmp_path: Path) -> None:
    app = create_app(Settings(gnosis_data_dir=str(tmp_path / "data")))
    with TestClient(app, base_url="https://testserver") as client:
        headers = setup_client(client)
        response = client.post(
            "/api/onboarding",
            json={
                "name": "Ada",
                "path": "questions",
                "answers": {
                    "uses": ["coding", "learning", "writing"],
                    "sub_topics": {"coding": "Python APIs"},
                    "tools": ["git", "pytest"],
                    "detail_level": "short",
                    "tone": "direct",
                    "ask_before_large_tasks": True,
                    "approval_level": "confirm",
                    "save_memories": True,
                    "language": "English",
                },
            },
            headers=headers,
        )
        assert response.status_code == 200
        preview = response.json()
        assert preview["name"] == "Ada"
        assert preview["path"] == "questions"
        packs = {pack["id"]: pack for pack in preview["packs"]}
        assert list(packs) == [
            "core",
            "profile",
            "writing",
            "coding",
            "learning",
            "tools",
            "approval",
        ]
        assert all(pack["version"] == 1 for pack in preview["packs"])
        items = flatten(preview)
        keys = {item["key"] for item in items}
        assert "core:safety-baseline" in keys
        assert "core:file-delete-safety" in keys
        assert "coding:project-conventions" in keys
        assert "learning:explanation-style" in keys
        assert "writing:plain-replies" in keys
        assert "approval:confirm-large-tasks" in keys
        assert "profile:name" in keys
        assert "profile:language" in keys
        assert "tools:used" in keys
        assert {"key", "kind", "pack", "title", "nerve", "memory"} <= set(items[0])
        name_memory = next(item for item in items if item["key"] == "profile:name")
        assert name_memory["kind"] == "memory"
        assert name_memory["memory"] == {
            "type": "profile",
            "source": "onboarding",
            "text": "User's name is Ada.",
        }
        tools_memory = next(item for item in items if item["key"] == "tools:used")
        assert tools_memory["memory"]["text"] == "Tools the user uses: git, pytest."

        with Session(app.state.engine) as db:
            assert NerveRepository(db).list_all() == []
            assert MemoryRepository(db).entries() == []


def test_confirm_creates_only_checked_items(tmp_path: Path) -> None:
    app = create_app(Settings(gnosis_data_dir=str(tmp_path / "data")))
    body = {
        "name": "Ada",
        "path": "questions",
        "answers": {
            "uses": ["coding"],
            "tools": ["git"],
            "language": "English",
            "save_memories": True,
        },
    }
    with TestClient(app, base_url="https://testserver") as client:
        headers = setup_client(client)
        preview = client.post("/api/onboarding", json=body, headers=headers)
        assert preview.status_code == 200
        selected = [
            "core:safety-baseline",
            "coding:project-conventions",
            "profile:name",
        ]
        response = client.post(
            "/api/onboarding/confirm",
            json={**body, "selected": selected},
            headers=headers,
        )
        assert response.status_code == 200
        result = response.json()
        assert [item["key"] for item in result["created"]] == selected
        assert [item["kind"] for item in result["created"]] == ["nerve", "nerve", "memory"]

        with Session(app.state.engine) as db:
            nerves = NerveRepository(db).list_all()
            assert [nerve.slug for nerve in nerves] == [
                "safety-baseline",
                "project-conventions",
            ]
            for nerve in nerves:
                version = db.get(NerveVersion, (nerve.id, 1))
                assert version is not None and version.valid_to is None
            memories = MemoryRepository(db).entries()
            assert [memory.text for memory in memories] == ["User's name is Ada."]
            audits = AuditRepository(db).entries()
            assert sorted(audit.action for audit in audits) == [
                "memory.create",
                "nerve.create",
                "nerve.create",
            ]
            assert all(json.loads(audit.data_json)["source"] == "onboarding" for audit in audits)

        again = client.post(
            "/api/onboarding/confirm",
            json={**body, "selected": selected},
            headers=headers,
        )
        assert again.status_code == 409


def test_manual_path_creates_only_safety_baseline(tmp_path: Path) -> None:
    app = create_app(Settings(gnosis_data_dir=str(tmp_path / "data")))
    body = {
        "name": "Ada",
        "path": "manual",
        "answers": {
            "uses": ["coding", "writing"],
            "tools": ["git"],
            "language": "English",
        },
    }
    with TestClient(app, base_url="https://testserver") as client:
        headers = setup_client(client)
        preview = client.post("/api/onboarding", json=body, headers=headers)
        assert preview.status_code == 200
        data = preview.json()
        assert data["path"] == "manual"
        assert [pack["id"] for pack in data["packs"]] == ["core"]
        items = flatten(data)
        assert [item["key"] for item in items] == ["core:safety-baseline"]
        assert items[0]["kind"] == "nerve"

        response = client.post(
            "/api/onboarding/confirm",
            json={**body, "selected": ["core:safety-baseline"]},
            headers=headers,
        )
        assert response.status_code == 200
        assert [item["kind"] for item in response.json()["created"]] == ["nerve"]

        with Session(app.state.engine) as db:
            nerves = NerveRepository(db).list_all()
            assert [nerve.slug for nerve in nerves] == ["safety-baseline"]
            assert MemoryRepository(db).entries() == []


def test_manual_unchecked_safety_baseline_is_not_created(tmp_path: Path) -> None:
    app = create_app(Settings(gnosis_data_dir=str(tmp_path / "data")))
    body = {"name": "Ada", "path": "manual", "answers": {}}
    with TestClient(app, base_url="https://testserver") as client:
        headers = setup_client(client)
        response = client.post(
            "/api/onboarding/confirm",
            json={**body, "selected": []},
            headers=headers,
        )
        assert response.status_code == 200
        assert response.json()["created"] == []
        with Session(app.state.engine) as db:
            assert NerveRepository(db).list_all() == []
            assert MemoryRepository(db).entries() == []


def test_confirm_rejects_unknown_or_unselected_items_atomically(tmp_path: Path) -> None:
    app = create_app(Settings(gnosis_data_dir=str(tmp_path / "data")))
    body = {"name": "Ada", "path": "manual", "answers": {}}
    with TestClient(app, base_url="https://testserver") as client:
        headers = setup_client(client)
        unknown = client.post(
            "/api/onboarding/confirm",
            json={**body, "selected": ["core:safety-baseline", "core:not-real"]},
            headers=headers,
        )
        assert unknown.status_code == 422

        unselected = client.post(
            "/api/onboarding/confirm",
            json={
                "name": "Ada",
                "path": "questions",
                "answers": {"uses": ["coding"]},
                "selected": ["profile:name"],
            },
            headers=headers,
        )
        assert unselected.status_code == 200
        assert [item["key"] for item in unselected.json()["created"]] == ["profile:name"]

        with Session(app.state.engine) as db:
            assert NerveRepository(db).list_all() == []
            assert len(MemoryRepository(db).entries()) == 1


def test_onboarding_requires_session_and_csrf(tmp_path: Path) -> None:
    app = create_app(Settings(gnosis_data_dir=str(tmp_path / "data")))
    body = {"name": "Ada", "path": "manual", "answers": {}, "selected": []}
    with TestClient(app, base_url="https://testserver") as client:
        no_session = client.post("/api/onboarding", json=body)
        assert no_session.status_code == 401
        no_confirm = client.post("/api/onboarding/confirm", json=body)
        assert no_confirm.status_code == 401

        setup_client(client)
        no_csrf = client.post("/api/onboarding", json=body)
        assert no_csrf.status_code == 403
        confirm_no_csrf = client.post("/api/onboarding/confirm", json=body)
        assert confirm_no_csrf.status_code == 403


def test_onboarding_validation(tmp_path: Path) -> None:
    app = create_app(Settings(gnosis_data_dir=str(tmp_path / "data")))
    with TestClient(app, base_url="https://testserver") as client:
        headers = setup_client(client)
        bad_path = client.post(
            "/api/onboarding",
            json={"name": "Ada", "path": "other", "answers": {}},
            headers=headers,
        )
        assert bad_path.status_code == 422
        bad_use = client.post(
            "/api/onboarding",
            json={"name": "Ada", "path": "questions", "answers": {"uses": ["magic"]}},
            headers=headers,
        )
        assert bad_use.status_code == 422
        blank_name = client.post(
            "/api/onboarding",
            json={"name": "   ", "path": "manual", "answers": {}},
            headers=headers,
        )
        assert blank_name.status_code == 422
