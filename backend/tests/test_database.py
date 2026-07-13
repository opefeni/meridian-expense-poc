from decimal import Decimal

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.db.init_db import seed_reference_data
from app.db.session import SessionLocal
from app.models import Employee, PolicyRule


def test_seed_data_is_idempotent() -> None:
    with SessionLocal() as db:
        seed_reference_data(db)
        seed_reference_data(db)
        assert db.scalar(select(func.count()).select_from(Employee)) == 5
        assert db.scalar(select(func.count()).select_from(PolicyRule)) == 4


def test_policy_constraint_rejects_negative_limit() -> None:
    with SessionLocal() as db:
        db.add(PolicyRule(category="Invalid", limit_amount=Decimal("-1.00"), currency="CAD"))
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
