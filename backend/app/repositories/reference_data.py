from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Employee, Expense, GlAccount, PolicyRule


class ReferenceDataRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def ensure_seed_data(self) -> None:
        employee = self.db.scalar(select(Employee).where(Employee.employee_number == "EMP-1001"))
        if employee is None:
            self.db.add(
                Employee(
                    employee_number="EMP-1001",
                    full_name="Alex Morgan",
                    email="alex.morgan@meridian.example",
                    manager_email="manager@meridian.example",
                    cost_center="CC-4100",
                )
            )

        reviewer = self.db.scalar(select(Employee).where(Employee.employee_number == "FIN-2001"))
        if reviewer is None:
            self.db.add(
                Employee(
                    employee_number="FIN-2001",
                    full_name="Morgan Lee",
                    email="morgan.lee@meridian.example",
                    manager_email="controller@meridian.example",
                    cost_center="FINANCE",
                )
            )

        payroll = self.db.scalar(select(Employee).where(Employee.employee_number == "PAY-4001"))
        if payroll is None:
            self.db.add(
                Employee(
                    employee_number="PAY-4001",
                    full_name="Casey Payroll",
                    email="payroll@meridian.example",
                    manager_email="controller@meridian.example",
                    cost_center="PAYROLL",
                )
            )


        accounting = self.db.scalar(select(Employee).where(Employee.employee_number == "ACC-5001"))
        if accounting is None:
            self.db.add(
                Employee(
                    employee_number="ACC-5001",
                    full_name="Jordan Accounting",
                    email="accounting@meridian.example",
                    manager_email="controller@meridian.example",
                    cost_center="ACCOUNTING",
                )
            )

        manager = self.db.scalar(select(Employee).where(Employee.employee_number == "MGR-3001"))
        if manager is None:
            self.db.add(
                Employee(
                    employee_number="MGR-3001",
                    full_name="Taylor Jordan",
                    email="manager@meridian.example",
                    manager_email="director@meridian.example",
                    cost_center="CC-4100",
                )
            )

        seed_rules = (
            ("EXP-MEALS", "Meals", "75.00"),
            ("EXP-LODGING", "Lodging", "300.00"),
            ("EXP-TRANSPORTATION", "Transportation", "150.00"),
            ("EXP-OTHER", "Other", "50.00"),
        )
        for policy_code, category, limit in seed_rules:
            rule = self.db.scalar(
                select(PolicyRule).where(
                    PolicyRule.policy_code == policy_code,
                    PolicyRule.version == 1,
                )
            )
            if rule is None:
                self.db.add(
                    PolicyRule(
                        policy_code=policy_code,
                        version=1,
                        category=category,
                        limit_amount=Decimal(limit),
                        currency="CAD",
                        approval_required_above_limit=True,
                        effective_from=date(2000, 1, 1),
                        jurisdiction="CA-AB",
                        employee_group="ALL",
                        created_by="system-seed",
                        approved_by="finance-controller",
                    )
                )

        seed_accounts = (
            ("6225", "Meals and Entertainment", "Meals", None),
            ("6100", "Travel and Transportation", "Transportation", None),
            ("6110", "Lodging", "Lodging", None),
            ("6990", "General Business Expense", "Other", None),
            ("6226", "Meals - Operations", "Meals", "CC-4100"),
        )
        for code, name, category, cost_center in seed_accounts:
            account = self.db.scalar(select(GlAccount).where(GlAccount.code == code))
            if account is None:
                self.db.add(
                    GlAccount(
                        code=code,
                        name=name,
                        category=category,
                        cost_center=cost_center,
                        legal_entity="MERIDIAN-CA",
                        currency="CAD",
                        mapping_version=1,
                        effective_from=date(2000, 1, 1),
                        created_by="system-seed",
                        approved_by="finance-controller",
                        is_active=True,
                    )
                )

        self.db.commit()

    def counts(self) -> dict[str, int]:
        return {
            "employees": self.db.scalar(select(func.count()).select_from(Employee)) or 0,
            "policy_rules": self.db.scalar(select(func.count()).select_from(PolicyRule)) or 0,
            "gl_accounts": self.db.scalar(select(func.count()).select_from(GlAccount)) or 0,
            "expenses": self.db.scalar(select(func.count()).select_from(Expense)) or 0,
        }
