import hashlib
import json
from decimal import Decimal

from sqlalchemy.exc import IntegrityError

from app.models import AuditEvent, Employee, PolicyEvaluation, PolicyRule
from app.repositories.policy import PolicyRepository
from app.schemas.policy import PolicyDecision, PolicyReasonCode
from app.workflow.engine import ExpenseWorkflow
from app.workflow.states import ExpenseStatus


class PolicyService:
    def __init__(self, repo: PolicyRepository) -> None:
        self.repo = repo

    @staticmethod
    def _snapshot(rule: PolicyRule | None) -> dict[str, object]:
        if rule is None:
            return {"matched": False}
        return {
            "matched": True,
            "rule_id": rule.id,
            "policy_code": rule.policy_code,
            "version": rule.version,
            "category": rule.category,
            "limit_amount": str(rule.limit_amount),
            "currency": rule.currency,
            "approval_required_above_limit": rule.approval_required_above_limit,
            "effective_from": rule.effective_from.isoformat(),
            "effective_to": rule.effective_to.isoformat() if rule.effective_to else None,
            "jurisdiction": rule.jurisdiction,
            "employee_group": rule.employee_group,
            "cost_center": rule.cost_center,
            "approved_by": rule.approved_by,
        }

    @staticmethod
    def _hash_snapshot(snapshot: dict[str, object]) -> str:
        canonical = json.dumps(snapshot, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def evaluate(self, expense_id: int, employee: Employee) -> PolicyEvaluation | None:
        expense = self.repo.get_owned_expense(expense_id, employee.id)
        if expense is None:
            return None
        existing = self.repo.get_evaluation(expense_id)
        if existing is not None:
            return existing
        if expense.status != ExpenseStatus.EMPLOYEE_CONFIRMED:
            raise ValueError("Policy evaluation requires EMPLOYEE_CONFIRMED expense data")
        if expense.amount is None or expense.category is None or expense.expense_date is None:
            raise ValueError("Confirmed expense is missing amount, category, or expense date")

        rule = self.repo.get_applicable_rule(
            category=expense.category,
            currency=expense.currency,
            expense_date=expense.expense_date,
            cost_center=employee.cost_center,
        )
        category_rule = rule or self.repo.get_category_rule(
            category=expense.category,
            expense_date=expense.expense_date,
            cost_center=employee.cost_center,
        )

        reasons: list[str]
        reason_codes: list[str]
        limit: Decimal | None = category_rule.limit_amount if category_rule else None
        variance: Decimal | None = None
        approval_required = False
        processing_hold = False
        downstream_allowed = True

        if rule is None and category_rule is None:
            decision = PolicyDecision.MANUAL_REVIEW
            reason_codes = [PolicyReasonCode.NO_APPLICABLE_POLICY.value]
            reasons = [f"No effective policy rule applies to category {expense.category}"]
            processing_hold = True
            downstream_allowed = False
        elif rule is None:
            assert category_rule is not None
            decision = PolicyDecision.MANUAL_REVIEW
            reason_codes = [PolicyReasonCode.CURRENCY_MISMATCH.value]
            reasons = [
                f"Expense currency {expense.currency} does not match the applicable policy currency "
                f"{category_rule.currency}"
            ]
            processing_hold = True
            downstream_allowed = False
        elif expense.amount <= rule.limit_amount:
            decision = PolicyDecision.WITHIN_POLICY
            variance = Decimal("0.00")
            reason_codes = [PolicyReasonCode.WITHIN_CATEGORY_LIMIT.value]
            reasons = [
                f"{expense.category} amount {expense.amount} {expense.currency} is within the "
                f"{rule.limit_amount} {rule.currency} limit"
            ]
        elif rule.approval_required_above_limit:
            decision = PolicyDecision.REQUIRES_APPROVAL
            variance = expense.amount - rule.limit_amount
            approval_required = True
            reason_codes = [PolicyReasonCode.CATEGORY_LIMIT_EXCEEDED.value]
            reasons = [f"{expense.category} amount exceeds the policy limit by {variance} {expense.currency}"]
        else:
            decision = PolicyDecision.MANUAL_REVIEW
            variance = expense.amount - rule.limit_amount
            processing_hold = True
            downstream_allowed = False
            reason_codes = [
                PolicyReasonCode.CATEGORY_LIMIT_EXCEEDED.value,
                PolicyReasonCode.NO_APPROVAL_ROUTE.value,
            ]
            reasons = [
                f"{expense.category} amount exceeds the policy limit by {variance} {expense.currency}, "
                "but the matched rule has no approval route"
            ]

        snapshot = self._snapshot(category_rule)
        snapshot_hash = self._hash_snapshot(snapshot)
        next_status = (
            ExpenseStatus.POLICY_REVIEW_REQUIRED if processing_hold else ExpenseStatus.POLICY_CHECKED
        )
        evaluation = PolicyEvaluation(
            expense_id=expense.id,
            original_expense_id=expense.id,
            policy_rule_id=category_rule.id if category_rule else None,
            policy_code=category_rule.policy_code if category_rule else None,
            policy_version=category_rule.version if category_rule else None,
            decision=decision.value,
            category=expense.category,
            expense_amount=expense.amount,
            currency=expense.currency,
            limit_amount=limit,
            variance_amount=variance,
            approval_required=approval_required,
            processing_hold=processing_hold,
            downstream_allowed=downstream_allowed,
            reason_codes=reason_codes,
            reasons=reasons,
            rule_snapshot=snapshot,
            snapshot_hash=snapshot_hash,
        )
        expense.status = ExpenseWorkflow(expense.status).transition_to(next_status)
        self.repo.add(evaluation)
        self.repo.add(
            AuditEvent(
                expense_id=expense.id,
                actor_type="SYSTEM",
                actor_id="policy-service",
                action="POLICY_EVALUATED",
                details={
                    "decision": decision.value,
                    "category": expense.category,
                    "expense_amount": str(expense.amount),
                    "currency": expense.currency,
                    "limit_amount": str(limit) if limit is not None else None,
                    "variance_amount": str(variance) if variance is not None else None,
                    "approval_required": approval_required,
                    "processing_hold": processing_hold,
                    "downstream_allowed": downstream_allowed,
                    "reason_codes": reason_codes,
                    "policy_code": category_rule.policy_code if category_rule else None,
                    "policy_version": category_rule.version if category_rule else None,
                    "snapshot_hash": snapshot_hash,
                },
            )
        )
        try:
            self.repo.commit()
        except IntegrityError:
            self.repo.rollback()
            existing = self.repo.get_evaluation(expense_id)
            if existing is not None:
                return existing
            raise
        self.repo.refresh(evaluation)
        return evaluation

    def get(self, expense_id: int, employee: Employee) -> PolicyEvaluation | None:
        expense = self.repo.get_owned_expense(expense_id, employee.id)
        if expense is None:
            return None
        return self.repo.get_evaluation(expense_id)
