from __future__ import annotations

import logging
import sys
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import MAX_REQUEST_BYTES, STATIC_DIR, get_api_docs, get_seed_demo
from app.database import db_session, init_db
from app.routers import auth, catalog, dashboard, testing, users, versions


# Rozhraní načítá jen vlastní skripty, styly a písma. Náhledy snímků před nahráním jsou blob: adresy.
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self'; "
    "img-src 'self' blob: data:; "
    "font-src 'self'; "
    "connect-src 'self'; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "form-action 'self'; "
    "frame-ancestors 'none'"
)
SECURITY_HEADERS = {
    "Content-Security-Policy": CONTENT_SECURITY_POLICY,
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "same-origin",
}


def _configure_logging() -> None:
    """Záznamy aplikace (přihlášení, upozornění při startu) posílá na standardní výstup."""
    logger = logging.getLogger("rm")
    if logger.handlers:
        return
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    init_db()
    if get_seed_demo():
        with db_session() as conn:
            count = conn.execute("SELECT COUNT(*) FROM test_groups").fetchone()[0]
        if count == 0:
            from app.seed import seed_demo_data

            seed_demo_data()
            logging.getLogger("rm").warning(
                "RM_SEED_DEMO je zapnuté: databáze obsahuje ukázkové účty s veřejně známými hesly. "
                "Nepoužívejte ji pro skutečné testování."
            )
    yield


def create_app() -> FastAPI:
    _configure_logging()
    docs_enabled = get_api_docs()
    application = FastAPI(
        title="Release Manager (RM) — NIS Chameleon",
        version="1.0.0",
        lifespan=lifespan,
        docs_url="/docs" if docs_enabled else None,
        redoc_url="/redoc" if docs_enabled else None,
        openapi_url="/openapi.json" if docs_enabled else None,
    )
    application.add_middleware(GZipMiddleware, minimum_size=2048)

    @application.middleware("http")
    async def guard_and_headers(request: Request, call_next):  # type: ignore[no-untyped-def]
        # Příliš velký požadavek odmítne dřív, než ho server začne ukládat.
        declared = request.headers.get("content-length")
        if declared is not None:
            try:
                too_large = int(declared) > MAX_REQUEST_BYTES
            except ValueError:
                too_large = True
            if too_large:
                response = JSONResponse(
                    status_code=413,
                    content={"detail": "Soubor je příliš velký. Jeden snímek může mít nejvýše 10 MB."},
                )
                for name, value in SECURITY_HEADERS.items():
                    response.headers.setdefault(name, value)
                return response
        response = await call_next(request)
        docs_page = docs_enabled and request.url.path in ("/docs", "/redoc")
        for name, value in SECURITY_HEADERS.items():
            if docs_page and name == "Content-Security-Policy":
                continue  # stránka s popisem API načítá skripty z CDN
            response.headers.setdefault(name, value)
        if response.headers.get("content-type", "").startswith("application/json"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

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
