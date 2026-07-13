from dataclasses import dataclass
from enum import StrEnum
from typing import Annotated, Protocol

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import Employee

DbSession = Annotated[Session, Depends(get_db)]


class UserRole(StrEnum):
    EMPLOYEE = "EMPLOYEE"
    FINANCE_REVIEWER = "FINANCE_REVIEWER"
    APPROVER = "APPROVER"
    PAYROLL_OPERATOR = "PAYROLL_OPERATOR"
    ACCOUNTING_POSTER = "ACCOUNTING_POSTER"


@dataclass(frozen=True)
class CurrentUser:
    employee: Employee
    role: UserRole


class CurrentUserProvider(Protocol):
    def resolve(self, db: Session, employee_number: str, role: UserRole) -> CurrentUser: ...


class TrustedHeaderUserProvider:
    """POC-only identity adapter. Headers are trusted only in a local demo."""

    def resolve(self, db: Session, employee_number: str, role: UserRole) -> CurrentUser:
        employee = db.scalar(select(Employee).where(Employee.employee_number == employee_number))
        if employee is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Unknown employee identity")
        if role is UserRole.FINANCE_REVIEWER and not employee.employee_number.startswith("FIN-"):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Finance reviewer role is not permitted")
        if role is UserRole.APPROVER and not employee.employee_number.startswith("MGR-"):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Approver role is not permitted")
        if role is UserRole.PAYROLL_OPERATOR and not employee.employee_number.startswith("PAY-"):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Payroll operator role is not permitted")
        if role is UserRole.ACCOUNTING_POSTER and not employee.employee_number.startswith("ACC-"):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Accounting poster role is not permitted")
        return CurrentUser(employee=employee, role=role)


def get_current_user(
    db: DbSession,
    employee_number: Annotated[str | None, Header(alias="X-Employee-Number")] = None,
    role_header: Annotated[str | None, Header(alias="X-User-Role")] = None,
) -> CurrentUser:
    if not employee_number:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Employee identity is required")
    try:
        role = UserRole(role_header or UserRole.EMPLOYEE)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported user role") from exc
    return TrustedHeaderUserProvider().resolve(db, employee_number, role)


AuthenticatedUser = Annotated[CurrentUser, Depends(get_current_user)]
