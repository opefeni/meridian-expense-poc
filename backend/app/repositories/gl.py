from datetime import date

from sqlalchemy import case, desc, or_, select
from sqlalchemy.orm import Session

from app.models import Expense, GlAccount, GlRecommendation, PolicyEvaluation


class GlRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def get_owned_expense(self, expense_id: int, employee_id: int) -> Expense | None:
        return self._db.scalar(select(Expense).where(Expense.id == expense_id, Expense.employee_id == employee_id))

    def get_expense(self, expense_id: int) -> Expense | None:
        return self._db.get(Expense, expense_id)

    def get_policy(self, expense_id: int) -> PolicyEvaluation | None:
        return self._db.scalar(select(PolicyEvaluation).where(PolicyEvaluation.expense_id == expense_id))

    def get_recommendation(self, expense_id: int) -> GlRecommendation | None:
        return self._db.scalar(select(GlRecommendation).where(GlRecommendation.expense_id == expense_id))

    def get_account_by_code(self, code: str, as_of: date) -> GlAccount | None:
        return self._db.scalar(
            select(GlAccount).where(
                GlAccount.code == code,
                GlAccount.is_active.is_(True),
                GlAccount.effective_from <= as_of,
                (GlAccount.effective_to.is_(None) | (GlAccount.effective_to >= as_of)),
            ).order_by(desc(GlAccount.mapping_version))
        )

    def get_account(
        self,
        category: str,
        cost_center: str,
        currency: str,
        as_of: date,
        legal_entity: str = "MERIDIAN-CA",
    ) -> GlAccount | None:
        precedence = case((GlAccount.cost_center == cost_center, 0), else_=1)
        return self._db.scalar(
            select(GlAccount)
            .where(
                GlAccount.category == category,
                or_(GlAccount.cost_center == cost_center, GlAccount.cost_center.is_(None)),
                GlAccount.currency == currency,
                GlAccount.legal_entity == legal_entity,
                GlAccount.is_active.is_(True),
                GlAccount.effective_from <= as_of,
                (GlAccount.effective_to.is_(None) | (GlAccount.effective_to >= as_of)),
            )
            .order_by(precedence, desc(GlAccount.mapping_version), GlAccount.code)
        )

    def add(self, entity: object) -> None:
        self._db.add(entity)

    def commit(self) -> None:
        self._db.commit()

    def rollback(self) -> None:
        self._db.rollback()

    def refresh(self, entity: object) -> None:
        self._db.refresh(entity)
