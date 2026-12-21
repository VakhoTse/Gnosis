from gnosis.main import create_app
from gnosis.openapi import SNAPSHOT, render_spec


def test_openapi_snapshot_matches_generated_spec() -> None:
    assert SNAPSHOT.exists()
    assert render_spec() == SNAPSHOT.read_text(encoding="utf-8")


def test_snapshot_check_detects_a_route_change() -> None:
    app = create_app()
    app.add_api_route("/api/extra", lambda: {"ok": True})
    assert render_spec(app) != SNAPSHOT.read_text(encoding="utf-8")
