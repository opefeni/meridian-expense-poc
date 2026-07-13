from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Expense, Receipt


class ReceiptRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def add(self, *entities: object) -> None:
        self._db.add_all(list(entities))

    def flush(self) -> None:
        self._db.flush()

    def commit(self) -> None:
        self._db.commit()

    def rollback(self) -> None:
        self._db.rollback()

    def refresh(self, entity: object) -> None:
        self._db.refresh(entity)

    def find_by_idempotency_key(self, key: str, employee_id: int) -> tuple[Expense, Receipt] | None:
        stmt = (
            select(Expense, Receipt)
            .join(Receipt, Receipt.expense_id == Expense.id)
            .where(Receipt.idempotency_key == key, Expense.employee_id == employee_id)
        )
        row = self._db.execute(stmt).one_or_none()
        return (row[0], row[1]) if row else None

    def list_for_employee(
        self, employee_id: int, *, limit: int, offset: int
    ) -> tuple[list[tuple[Expense, Receipt]], int]:
        base = (
            select(Expense, Receipt)
            .join(Receipt, Receipt.expense_id == Expense.id)
            .where(Expense.employee_id == employee_id)
        )
        rows = self._db.execute(base.order_by(Expense.created_at.desc()).limit(limit).offset(offset)).all()
        total = (
            self._db.scalar(
                select(func.count())
                .select_from(Receipt)
                .join(Expense)
                .where(Expense.employee_id == employee_id)
            )
            or 0
        )
        return [(row[0], row[1]) for row in rows], total

    def get_for_employee(self, expense_id: int, employee_id: int) -> tuple[Expense, Receipt] | None:
        stmt = (
            select(Expense, Receipt)
            .join(Receipt, Receipt.expense_id == Expense.id)
            .where(Expense.id == expense_id, Expense.employee_id == employee_id)
        )
        row = self._db.execute(stmt).one_or_none()
        return (row[0], row[1]) if row else None
