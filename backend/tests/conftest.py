# ruff: noqa: E402
import os
from pathlib import Path

TEST_DB = Path(__file__).parent / "test.db"
if TEST_DB.exists():
    TEST_DB.unlink()
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB}"

import pytest
from fastapi.testclient import TestClient

from alembic import command
from alembic.config import Config
from app.core.config import get_settings

get_settings.cache_clear()
from app.db.init_db import seed_reference_data
from app.db.session import SessionLocal

alembic_cfg = Config("alembic.ini")
alembic_cfg.set_main_option("sqlalchemy.url", f"sqlite:///{TEST_DB}")
command.upgrade(alembic_cfg, "head")
with SessionLocal() as db:
    seed_reference_data(db)

from app.main import app


@pytest.fixture
def client() -> TestClient:
    with TestClient(app) as value:
        yield value


@pytest.fixture
def db_session():
    with SessionLocal() as db:
        yield db
