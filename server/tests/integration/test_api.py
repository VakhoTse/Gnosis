import asyncio
import json
import socket
import threading
import time
from pathlib import Path

import httpx
import uvicorn
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from gnosis.config import Settings
from gnosis.db.repositories import NerveRepository
from gnosis.main import create_app
from gnosis.providers.base import ProviderNotRunning, StreamChunk, Usage

PASSWORD = "correct horse battery staple"


class FakeAdapter:
    provider = "ollama"

    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.calls: list[tuple[str, list[dict[str, object]], dict[str, object] | None]] = []

    async def get_capabilities(self, model: str) -> frozenset[str]:
        return frozenset({"completion", "tool_calling"})

    async def chat_stream(self, model, messages, options=None, tools=None):
        self.calls.append((model, messages, options))
        if self.fail:
            raise ProviderNotRunning("Ollama is not running")
        yield StreamChunk(text="rea")
        yield StreamChunk(text="dy")
        yield StreamChunk(done=True, usage=Usage(12, 2, 100, 10, 20))


def parse_sse(text: str) -> list[dict[str, object]]:
    events: list[dict[str, object]] = []
    for block in text.split("\n\n"):
        if not block.strip():
            continue
        fields: dict[str, str] = {}
        for line in block.splitlines():
            key, value = line.split(": ", 1)
            fields[key] = value
        payload = json.loads(fields["data"])
        assert fields["id"] == str(payload["sequence"])
        assert fields["event"] == payload["kind"]
        events.append(payload)
    return events


def iter_sse(lines) -> object:
    fields: dict[str, str] = {}
    for line in lines:
        if line == "":
            if fields:
                payload = json.loads(fields["data"])
                assert fields["id"] == str(payload["sequence"])
                assert fields["event"] == payload["kind"]
                yield payload
                fields = {}
        else:
            key, value = line.split(": ", 1)
            fields[key] = value


def seed_nerves(app) -> None:
    with Session(app.state.engine) as db:
        repository = NerveRepository(db)
        repository.create(
            slug="safety-baseline",
            title="Safety baseline",
            region="policies",
            trigger={"always": True},
            action="Refuse harm.",
            priority=100,
            status="active",
        )
        repository.create(
            slug="file-delete-safety",
            title="Confirm before deleting files",
            region="policies",
            trigger={"keyword": "delete|remove"},
            action="Confirm first.",
            priority=90,
            status="active",
        )
        repository.create(
            slug="plain-replies",
            title="Write plain replies",
            region="model_layer",
            trigger={"always": True},
            action="Use plain words.",
            priority=70,
            status="active",
        )
        repository.create(
            slug="old-draft",
            title="Old draft",
            region="model_layer",
            trigger={"always": True},
            action="Draft.",
            priority=10,
            status="disabled",
        )
        db.commit()


def setup_client(client: TestClient) -> str:
    response = client.post("/api/setup", json={"name": "Ada", "password": PASSWORD})
    assert response.status_code == 201
    return response.json()["csrf_token"]


def test_conversation_turn_events_and_nerve_routes(tmp_path: Path) -> None:
    app = create_app(Settings(gnosis_data_dir=str(tmp_path / "data")))
    with TestClient(app, base_url="https://testserver") as client:
        adapter = FakeAdapter()
        app.state.adapters = {"ollama": adapter}
        seed_nerves(app)
        csrf = setup_client(client)
        headers = {"X-CSRF-Token": csrf}

        assert client.post("/api/conversations", json={"title": "No token"}).status_code == 403
        created = client.post("/api/conversations", json={"title": "  Demo  "}, headers=headers)
        assert created.status_code == 201
        conversation = created.json()
        conversation_id = conversation["id"]
        assert conversation["title"] == "Demo"

        empty = client.get(f"/api/conversations/{conversation_id}")
        assert empty.status_code == 200
        assert empty.json()["messages"] == []

        nerves = client.get("/api/nerves")
        assert nerves.status_code == 200
        listed = nerves.json()
        assert [item["slug"] for item in listed] == [
            "safety-baseline",
            "file-delete-safety",
            "plain-replies",
            "old-draft",
        ]
        assert listed[0]["trigger"] == {"always": True}
        assert listed[0]["requires"] == []
        assert listed[0]["status"] == "active"

        anonymous = TestClient(app, base_url="https://testserver")
        assert anonymous.get("/api/nerves").status_code == 401
        assert anonymous.get(f"/api/conversations/{conversation_id}").status_code == 401
        assert anonymous.get("/api/turns/missing/events").status_code == 401

        sent = client.post(
            f"/api/conversations/{conversation_id}/turns",
            json={"message": "  please delete old logs  "},
            headers=headers,
        )
        assert sent.status_code == 201
        started = sent.json()
        turn_id = started["turn_id"]
        assert started == {
            "conversation_id": conversation_id,
            "turn_id": turn_id,
            "status": "running",
        }

        response = client.get(f"/api/turns/{turn_id}/events")
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        events = parse_sse(response.text)
        assert [event["sequence"] for event in events] == list(range(1, len(events) + 1))
        assert [event["kind"] for event in events] == [
            "attempt",
            "prompt",
            "injected",
            "injected",
            "injected",
            "token",
            "token",
            "usage",
            "done",
        ]
        assert events[0]["data"] == {
            "attempt": 1,
            "provider": "ollama",
            "model": app.state.settings.chat_model,
        }
        assert events[1]["data"] == {"hash": events[1]["data"]["hash"]}
        assert len(events[1]["data"]["hash"]) == 64
        injected_events = [event["data"]["slug"] for event in events if event["kind"] == "injected"]
        assert injected_events == [
            "safety-baseline",
            "file-delete-safety",
            "plain-replies",
        ]
        tokens = [event["data"]["text"] for event in events if event["kind"] == "token"]
        assert tokens == ["rea", "dy"]
        assert events[7]["data"] == {
            "provider": "ollama",
            "model": app.state.settings.chat_model,
            "input_tokens": 12,
            "output_tokens": 2,
            "estimated_cost": 0.0,
        }
        assert events[8]["data"] == {"status": "done"}
        assert adapter.calls[0][1][-1] == {
            "role": "user",
            "content": "please delete old logs",
        }

        history = client.get(f"/api/conversations/{conversation_id}")
        assert history.status_code == 200
        messages = history.json()["messages"]
        assert [(item["role"], item["content"], item["summary"]) for item in messages] == [
            ("user", "please delete old logs", False),
            ("assistant", "ready", False),
        ]

        trace = client.get(f"/api/turns/{turn_id}/trace")
        assert trace.status_code == 200
        assert trace.json() == {"turn_id": turn_id, "events": events}

        resumed = client.get(
            f"/api/turns/{turn_id}/events",
            headers={"Last-Event-ID": "4"},
        )
        assert resumed.status_code == 200
        assert parse_sse(resumed.text) == events[4:]
        resumed_query = client.get(
            f"/api/turns/{turn_id}/events",
            params={"last_sequence": 6},
        )
        assert parse_sse(resumed_query.text) == events[6:]
        finished = client.get(
            f"/api/turns/{turn_id}/events",
            headers={"Last-Event-ID": str(len(events))},
        )
        assert parse_sse(finished.text) == []

        assert client.get("/api/conversations/missing").status_code == 404
        assert (
            client.post(
                "/api/conversations/missing/turns",
                json={"message": "hello"},
                headers=headers,
            ).status_code
            == 404
        )
        assert client.get("/api/turns/missing/trace").status_code == 404
        assert client.get("/api/turns/missing/events").status_code == 404
        assert (
            client.post(
                f"/api/conversations/{conversation_id}/turns",
                json={"message": "   "},
                headers=headers,
            ).status_code
            == 422
        )


def test_provider_failure_is_streamed_as_error_and_turn_stops(tmp_path: Path) -> None:
    app = create_app(Settings(gnosis_data_dir=str(tmp_path / "data")))
    with TestClient(app, base_url="https://testserver") as client:
        app.state.adapters = {"ollama": FakeAdapter(fail=True)}
        csrf = setup_client(client)
        headers = {"X-CSRF-Token": csrf}
        conversation_id = client.post(
            "/api/conversations", json={"title": ""}, headers=headers
        ).json()["id"]
        response = client.post(
            f"/api/conversations/{conversation_id}/turns",
            json={"message": "hello"},
            headers=headers,
        )
        assert response.status_code == 201
        turn_id = response.json()["turn_id"]
        stream = client.get(f"/api/turns/{turn_id}/events")
        assert stream.status_code == 200
        events = parse_sse(stream.text)
        assert [event["kind"] for event in events] == ["attempt", "prompt", "error"]
        assert events[2]["data"] == {
            "kind": "not_running",
            "message": "Ollama is not running",
        }
        history = client.get(f"/api/conversations/{conversation_id}").json()
        assert [(item["role"], item["content"]) for item in history["messages"]] == [
            ("user", "hello")
        ]
        trace = client.get(f"/api/turns/{turn_id}/trace").json()
        assert trace == {"turn_id": turn_id, "events": events}


class GatedAdapter(FakeAdapter):
    def __init__(self) -> None:
        super().__init__()
        self.gate = threading.Event()

    async def chat_stream(self, model, messages, options=None, tools=None):
        self.calls.append((model, messages, options))
        yield StreamChunk(text="first ")
        await asyncio.to_thread(self.gate.wait, 5)
        yield StreamChunk(text="second")
        yield StreamChunk(done=True, usage=Usage(12, 2, 100, 10, 20))


def test_disconnect_mid_turn_reconnect_receives_missing_events_once(tmp_path: Path) -> None:
    app = create_app(Settings(gnosis_data_dir=str(tmp_path / "data")))
    sock = socket.socket()
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("127.0.0.1", 0))
    sock.listen(128)
    port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, log_level="error", lifespan="on"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    try:
        deadline = time.time() + 5
        while not server.started and time.time() < deadline:
            time.sleep(0.01)
        assert server.started
        adapter = GatedAdapter()
        app.state.adapters = {"ollama": adapter}
        base = f"http://127.0.0.1:{port}"
        with httpx.Client(base_url=base, timeout=10) as client:
            setup = client.post("/api/setup", json={"name": "Ada", "password": PASSWORD})
            assert setup.status_code == 201
            csrf = setup.json()["csrf_token"]
            cookie = setup.cookies["gnosis_session"]
            auth = {"Cookie": f"gnosis_session={cookie}"}
            write_headers = {**auth, "X-CSRF-Token": csrf}
            conversation = client.post(
                "/api/conversations", json={"title": "Stream"}, headers=write_headers
            )
            conversation_id = conversation.json()["id"]
            sent = client.post(
                f"/api/conversations/{conversation_id}/turns",
                json={"message": "hello"},
                headers=write_headers,
            )
            assert sent.status_code == 201
            turn_id = sent.json()["turn_id"]

            first: list[dict[str, object]] = []
            with client.stream("GET", f"/api/turns/{turn_id}/events", headers=auth) as response:
                assert response.status_code == 200
                for event in iter_sse(response.iter_lines()):
                    first.append(event)
                    if event["kind"] == "token":
                        break
            assert first[-1]["data"] == {"text": "first "}
            last_sequence = first[-1]["sequence"]
            assert adapter.gate.is_set() is False

            adapter.gate.set()
            second: list[dict[str, object]] = []
            with client.stream(
                "GET",
                f"/api/turns/{turn_id}/events",
                headers={**auth, "Last-Event-ID": str(last_sequence)},
            ) as response:
                assert response.status_code == 200
                for event in iter_sse(response.iter_lines()):
                    second.append(event)
                    if event["kind"] == "done":
                        break

            combined = first + second
            assert [event["sequence"] for event in combined] == list(range(1, len(combined) + 1))
            assert [event["kind"] for event in combined] == [
                "attempt",
                "prompt",
                "token",
                "token",
                "usage",
                "done",
            ]
            tokens = [event["data"]["text"] for event in combined if event["kind"] == "token"]
            assert tokens == ["first ", "second"]
    finally:
        server.should_exit = True
        thread.join(timeout=5)
        sock.close()
