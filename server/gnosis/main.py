"""Application entry point: routes and, later, the built website.

No logic lives here; routes call services (section 6.4 of the plan).
"""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from gnosis import __version__
from gnosis.api.auth import router as auth_router
from gnosis.api.conversations import router as conversations_router
from gnosis.api.nerves import router as nerves_router
from gnosis.api.onboarding import router as onboarding_router
from gnosis.config import Settings
from gnosis.db.connection import migrate
from gnosis.keys import load_gemini_key
from gnosis.providers.gemini import GeminiAdapter
from gnosis.providers.ollama import OllamaAdapter
from gnosis.schemas.system import HealthResponse
from gnosis.security import LoginRateLimiter


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = migrate(app.state.settings.gnosis_data_dir)
        ollama = OllamaAdapter(app.state.settings.ollama_base_url)
        gemini = GeminiAdapter(load_gemini_key)
        app.state.engine = engine
        app.state.adapters = {"ollama": ollama, "gemini": gemini}
        try:
            yield
        finally:
            tasks = list(app.state.turn_tasks)
            for task in tasks:
                task.cancel()
            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)
            await ollama.aclose()
            await gemini.aclose()
            engine.dispose()

    app = FastAPI(title="Gnosis", version=__version__, lifespan=lifespan)
    app.state.settings = settings
    app.state.turn_tasks = set()
    app.state.login_limiter = LoginRateLimiter(
        settings.login_max_attempts, settings.login_window_seconds
    )
    app.include_router(auth_router)
    app.include_router(conversations_router)
    app.include_router(nerves_router)
    app.include_router(onboarding_router)

    @app.get("/api/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse(status="ok", version=__version__, settings_loaded=True)

    return app


app = create_app()
