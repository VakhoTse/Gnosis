import json
from pathlib import Path

from fastapi import FastAPI

SNAPSHOT = Path(__file__).resolve().parents[1] / "openapi.json"


def render_spec(app: FastAPI | None = None) -> str:
    from gnosis.main import create_app

    application = app or create_app()
    return json.dumps(application.openapi(), indent=2, sort_keys=True) + "\n"


def main() -> int:
    SNAPSHOT.write_text(render_spec(), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
