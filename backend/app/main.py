from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.auth import router as auth_router
from app.api.health import router as health_router
from app.auth.csrf import require_csrf_header
from app.config import get_settings
from app.errors import register_error_handlers


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    get_settings()
    yield


def create_app() -> FastAPI:
    app = FastAPI(title="Asset Lending API", lifespan=lifespan)
    app.middleware("http")(require_csrf_header)
    register_error_handlers(app)
    app.include_router(health_router)
    app.include_router(auth_router)
    return app


app = create_app()
