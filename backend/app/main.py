from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.alerts import router as alerts_router
from app.api.auth import router as auth_router
from app.api.dashboard import router as dashboard_router
from app.api.health import router as health_router
from app.api.imports import router as imports_router
from app.api.items import router as items_router
from app.api.loans import router as loans_router
from app.api.users import router as users_router
from app.auth.csrf import require_csrf_header
from app.config import get_settings
from app.errors import register_error_handlers

DEFAULT_STATIC_DIR = Path(__file__).resolve().parents[1] / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    get_settings()
    yield


def mount_spa(app: FastAPI, static_dir: Path) -> None:
    """Serve built Vite assets and SPA index.html without masking unknown /api/* 404s."""
    resolved_root = static_dir.resolve()
    index_file = resolved_root / "index.html"
    if not resolved_root.is_dir() or not index_file.is_file():
        return

    assets_dir = resolved_root / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa_fallback(full_path: str) -> FileResponse:
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found")
        if full_path:
            candidate = (resolved_root / full_path).resolve()
            if candidate.is_relative_to(resolved_root) and candidate.is_file():
                return FileResponse(candidate)
        return FileResponse(index_file)


def create_app(static_dir: Path | None = None) -> FastAPI:
    app = FastAPI(title="Asset Lending API", lifespan=lifespan)
    app.middleware("http")(require_csrf_header)
    register_error_handlers(app)
    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(alerts_router)
    app.include_router(dashboard_router)
    app.include_router(imports_router)
    app.include_router(items_router)
    app.include_router(loans_router)
    app.include_router(users_router)
    mount_spa(app, static_dir or DEFAULT_STATIC_DIR)
    return app


app = create_app()
