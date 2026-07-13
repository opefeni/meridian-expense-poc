from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.engine import Row
from sqlalchemy.orm import Session

from app.models import (
    AdpExportItem,
    ApprovalRequest,
    AuditEvent,
    Employee,
    Expense,
    GlRecommendation,
    NetSuitePosting,
    NetSuitePostingAttempt,
)


@dataclass(frozen=True)
class EligiblePostingExpense:
    expense: Expense
    employee: Employee
    gl: GlRecommendation
    approval: ApprovalRequest
    adp_item: AdpExportItem


class NetSuiteRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def eligible_expense(self, expense_id: int) -> EligiblePostingExpense | None:
        stmt = (
            select(Expense, Employee, GlRecommendation, ApprovalRequest, AdpExportItem)
            .join(Employee, Employee.id == Expense.employee_id)
            .join(
                GlRecommendation,
                (GlRecommendation.original_expense_id == Expense.id)
                & (GlRecommendation.status.in_(["CONFIRMED", "OVERRIDDEN"])),
            )
            .join(
                ApprovalRequest,
                (ApprovalRequest.original_expense_id == Expense.id)
                & (ApprovalRequest.status.in_(["APPROVED", "AUTO_APPROVED"])),
            )
            .join(AdpExportItem, AdpExportItem.original_expense_id == Expense.id)
            .where(Expense.id == expense_id, Expense.status == "APPROVED")
        )
        row: Row[tuple[Expense, Employee, GlRecommendation, ApprovalRequest, AdpExportItem]] | None = self.db.execute(stmt).first()
        if row is None:
            return None
        expense, employee, gl, approval, adp_item = row._tuple()
        return EligiblePostingExpense(expense, employee, gl, approval, adp_item)

    def by_expense(self, expense_id: int) -> NetSuitePosting | None:
        return self.db.scalar(select(NetSuitePosting).where(NetSuitePosting.original_expense_id == expense_id))

    def by_idempotency_key(self, key: str) -> NetSuitePosting | None:
        return self.db.scalar(select(NetSuitePosting).where(NetSuitePosting.idempotency_key == key))

    def attempts(self, posting_id: int) -> list[NetSuitePostingAttempt]:
        return list(self.db.scalars(select(NetSuitePostingAttempt).where(NetSuitePostingAttempt.posting_id == posting_id).order_by(NetSuitePostingAttempt.attempt_number)))

    def add(self, value: object) -> None:
        self.db.add(value)

    def commit(self) -> None:
        self.db.commit()

    def rollback(self) -> None:
        self.db.rollback()

    def flush(self) -> None:
        self.db.flush()

    def refresh(self, value: object) -> None:
        self.db.refresh(value)

    def add_audit(self, event: AuditEvent) -> None:
        self.db.add(event)
