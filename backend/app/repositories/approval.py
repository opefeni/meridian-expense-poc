from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ApprovalRequest, Employee, Expense, GlRecommendation, PolicyEvaluation


class ApprovalRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_owned_expense(self, expense_id: int, employee_id: int) -> Expense | None:
        return self.db.scalar(select(Expense).where(Expense.id == expense_id, Expense.employee_id == employee_id))

    def get_expense(self, expense_id: int) -> Expense | None:
        return self.db.get(Expense, expense_id)

    def get_policy(self, expense_id: int) -> PolicyEvaluation | None:
        return self.db.scalar(select(PolicyEvaluation).where(PolicyEvaluation.expense_id == expense_id))

    def get_gl(self, expense_id: int) -> GlRecommendation | None:
        return self.db.scalar(select(GlRecommendation).where(GlRecommendation.expense_id == expense_id))

    def get_request(self, expense_id: int) -> ApprovalRequest | None:
        return self.db.scalar(select(ApprovalRequest).where(ApprovalRequest.original_expense_id == expense_id))

    def get_employee_by_email(self, email: str) -> Employee | None:
        return self.db.scalar(select(Employee).where(Employee.email == email))

    def add(self, entity: object) -> None:
        self.db.add(entity)

    def commit(self) -> None:
        self.db.commit()

    def rollback(self) -> None:
        self.db.rollback()

    def refresh(self, entity: object) -> None:
        self.db.refresh(entity)
