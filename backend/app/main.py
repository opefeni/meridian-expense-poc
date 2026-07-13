from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.init_db import seed_reference_data
from app.db.session import SessionLocal
from app.errors.handlers import unhandled_exception_handler
from app.middleware.request_context import RequestContextMiddleware

configure_logging()
settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    with SessionLocal() as db:
        seed_reference_data(db)
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="AI-assisted expense workflow proof of concept",
    lifespan=lifespan,
)
app.add_exception_handler(Exception, unhandled_exception_handler)
app.add_middleware(RequestContextMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=settings.cors_allow_credentials,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID", "X-Employee-Number", "Idempotency-Key", "X-User-Role"],
)
app.include_router(api_router, prefix=settings.api_v1_prefix)


@app.get("/", include_in_schema=False)
def root() -> dict[str, str]:
    return {"message": settings.app_name, "docs": "/docs"}
