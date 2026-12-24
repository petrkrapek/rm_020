from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import STATIC_DIR, get_seed_demo
from app.database import db_session, init_db
from app.routers import auth, catalog, dashboard, testing, users, versions


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    init_db()
    if get_seed_demo():
        with db_session() as conn:
            count = conn.execute("SELECT COUNT(*) FROM test_groups").fetchone()[0]
        if count == 0:
            from app.seed import seed_demo_data

            seed_demo_data()
    yield


def create_app() -> FastAPI:
    application = FastAPI(
        title="Release Manager (RM) — NIS Chameleon",
        version="1.0.0",
        lifespan=lifespan,
    )

    @application.get("/api/health", tags=["health"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    application.include_router(auth.router)
    application.include_router(users.router)
    application.include_router(catalog.router)
    application.include_router(versions.router)
    application.include_router(testing.router)
    application.include_router(dashboard.router)

    if STATIC_DIR.is_dir():
        application.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @application.get("/")
    def index() -> FileResponse:
        return FileResponse(str(STATIC_DIR / "index.html"))

    return application


app = create_app()
