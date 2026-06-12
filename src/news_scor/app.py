"""FastAPI application factory."""

from fastapi import FastAPI

from news_scor.api.analysis_runs import router as analysis_runs_router
from news_scor.api.errors import register_error_handlers
from news_scor.api.health import router as health_router


def create_app() -> FastAPI:
    app = FastAPI(title="News Scor API", version="0.1.0")
    register_error_handlers(app)
    app.include_router(analysis_runs_router)
    app.include_router(health_router)
    return app


app = create_app()
