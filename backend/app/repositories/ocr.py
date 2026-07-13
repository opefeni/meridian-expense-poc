from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Expense, OcrResult, Receipt


class OcrRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def get_owned_expense(self, expense_id: int, employee_id: int) -> tuple[Expense, Receipt] | None:
        row = self._db.execute(
            select(Expense, Receipt)
            .join(Receipt, Receipt.expense_id == Expense.id)
            .where(Expense.id == expense_id, Expense.employee_id == employee_id)
        ).one_or_none()
        return (row[0], row[1]) if row else None

    def get_expense(self, expense_id: int) -> Expense | None:
        return self._db.get(Expense, expense_id)

    def get_result(self, expense_id: int) -> OcrResult | None:
        return self._db.scalar(select(OcrResult).where(OcrResult.expense_id == expense_id))

    def create_pending(self, expense_id: int) -> OcrResult:
        result = OcrResult(
            expense_id=expense_id,
            status="PENDING",
            provider="pending",
            model_name="pending",
            currency="CAD",
            confidence=0.0,
        )
        self._db.add(result)
        try:
            self._db.commit()
        except IntegrityError:
            self._db.rollback()
            existing = self.get_result(expense_id)
            if existing is None:
                raise
            return existing
        self._db.refresh(result)
        return result

    def add(self, entity: object) -> None:
        self._db.add(entity)

    def commit(self) -> None:
        self._db.commit()

    def rollback(self) -> None:
        self._db.rollback()

    def refresh(self, entity: object) -> None:
        self._db.refresh(entity)
