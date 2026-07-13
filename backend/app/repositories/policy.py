from datetime import date

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import Expense, PolicyEvaluation, PolicyRule


class PolicyRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def get_owned_expense(self, expense_id: int, employee_id: int) -> Expense | None:
        return self._db.scalar(
            select(Expense).where(Expense.id == expense_id, Expense.employee_id == employee_id)
        )

    def get_evaluation(self, expense_id: int) -> PolicyEvaluation | None:
        return self._db.scalar(select(PolicyEvaluation).where(PolicyEvaluation.expense_id == expense_id))

    def get_applicable_rule(
        self,
        *,
        category: str,
        currency: str,
        expense_date: date,
        cost_center: str,
    ) -> PolicyRule | None:
        return self._db.scalar(
            select(PolicyRule)
            .where(
                PolicyRule.category == category,
                PolicyRule.currency == currency,
                PolicyRule.is_active.is_(True),
                PolicyRule.effective_from <= expense_date,
                or_(PolicyRule.effective_to.is_(None), PolicyRule.effective_to >= expense_date),
                or_(PolicyRule.cost_center.is_(None), PolicyRule.cost_center == cost_center),
            )
            .order_by(
                PolicyRule.cost_center.desc().nullslast(),
                PolicyRule.version.desc(),
            )
        )

    def get_category_rule(
        self,
        *,
        category: str,
        expense_date: date,
        cost_center: str,
    ) -> PolicyRule | None:
        return self._db.scalar(
            select(PolicyRule)
            .where(
                PolicyRule.category == category,
                PolicyRule.is_active.is_(True),
                PolicyRule.effective_from <= expense_date,
                or_(PolicyRule.effective_to.is_(None), PolicyRule.effective_to >= expense_date),
                or_(PolicyRule.cost_center.is_(None), PolicyRule.cost_center == cost_center),
            )
            .order_by(
                PolicyRule.cost_center.desc().nullslast(),
                PolicyRule.version.desc(),
            )
        )

    def add(self, entity: object) -> None:
        self._db.add(entity)

    def commit(self) -> None:
        self._db.commit()

    def rollback(self) -> None:
        self._db.rollback()

    def refresh(self, entity: object) -> None:
        self._db.refresh(entity)
