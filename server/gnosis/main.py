"""Application entry point: routes and, later, the built website.

No logic lives here; routes call services (section 6.4 of the plan).
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from gnosis import __version__
from gnosis.config import Settings
from gnosis.db.connection import migrate


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.engine = migrate(app.state.settings.gnosis_data_dir)
        yield
        app.state.engine.dispose()

    app = FastAPI(title="Gnosis", version=__version__, lifespan=lifespan)
    app.state.settings = settings

    @app.get("/api/health")
    def health() -> dict[str, object]:
        return {"status": "ok", "version": __version__, "settings_loaded": True}

    return app


app = create_app()
