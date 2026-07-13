import hashlib
import json
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy.exc import IntegrityError

from app.core.auth import CurrentUser, UserRole
from app.models import AuditEvent, GlAccount, GlRecommendation
from app.repositories.gl import GlRepository
from app.schemas.gl import GlReviewAction, GlReviewRequest
from app.workflow.engine import ExpenseWorkflow
from app.workflow.states import ExpenseStatus


class GlConflictError(Exception):
    pass


class GlAuthorizationError(Exception):
    pass


class GlService:
    def __init__(self, repo: GlRepository) -> None:
        self.repo = repo

    @staticmethod
    def _snapshot(account: GlAccount) -> dict[str, object]:
        return {
            "account_id": account.id,
            "code": account.code,
            "name": account.name,
            "category": account.category,
            "cost_center": account.cost_center,
            "legal_entity": account.legal_entity,
            "currency": account.currency,
            "mapping_version": account.mapping_version,
            "effective_from": account.effective_from.isoformat(),
            "effective_to": account.effective_to.isoformat() if account.effective_to else None,
            "created_by": account.created_by,
            "approved_by": account.approved_by,
        }

    @staticmethod
    def _hash(snapshot: dict[str, object]) -> str:
        return hashlib.sha256(json.dumps(snapshot, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

    def recommend(self, expense_id: int, user: CurrentUser) -> GlRecommendation | None:
        expense = self.repo.get_owned_expense(expense_id, user.employee.id)
        if expense is None:
            return None
        existing = self.repo.get_recommendation(expense_id)
        if existing is not None:
            return existing
        if expense.status != ExpenseStatus.POLICY_CHECKED:
            raise GlConflictError("GL recommendation requires a policy-cleared expense")
        policy = self.repo.get_policy(expense_id)
        if policy is None or not policy.downstream_allowed or policy.processing_hold:
            raise GlConflictError("Policy disposition does not allow GL recommendation")
        if expense.category is None or expense.expense_date is None or expense.currency is None:
            raise GlConflictError("Confirmed category, date, and currency are required")
        account = self.repo.get_account(
            expense.category,
            user.employee.cost_center,
            expense.currency,
            expense.expense_date,
        )
        if account is None:
            raise GlConflictError("No active GL account mapping exists for this expense")
        exact = account.cost_center == user.employee.cost_center
        snapshot = self._snapshot(account)
        recommendation = GlRecommendation(
            expense_id=expense.id,
            original_expense_id=expense.id,
            gl_account_id=account.id,
            recommended_code=account.code,
            recommended_name=account.name,
            category=expense.category,
            cost_center=user.employee.cost_center,
            match_score=Decimal("1.000") if exact else Decimal("0.800"),
            status="PROPOSED",
            reason_codes=["COST_CENTER_OVERRIDE" if exact else "CATEGORY_ACCOUNT_MATCH"],
            reasons=[
                f"Matched {expense.category} to GL {account.code} ({account.name})"
                + (f" for cost center {user.employee.cost_center}" if exact else "")
            ],
            provenance={
                "engine": "deterministic-gl-mapping",
                "mapping_id": account.id,
                "mapping_version": account.mapping_version,
            },
            mapping_snapshot=snapshot,
            snapshot_hash=self._hash(snapshot),
        )
        self.repo.add(recommendation)
        self.repo.add(
            AuditEvent(
                expense_id=expense.id,
                actor_type="SYSTEM",
                actor_id="gl-service",
                action="GL_RECOMMENDED",
                details={
                    "code": account.code,
                    "mapping_version": account.mapping_version,
                    "match_score": str(recommendation.match_score),
                    "snapshot_hash": recommendation.snapshot_hash,
                },
            )
        )
        try:
            self.repo.commit()
        except IntegrityError:
            self.repo.rollback()
            existing = self.repo.get_recommendation(expense_id)
            if existing is not None:
                return existing
            raise
        self.repo.refresh(recommendation)
        return recommendation

    def review(self, expense_id: int, user: CurrentUser, request: GlReviewRequest) -> GlRecommendation | None:
        if user.role is not UserRole.FINANCE_REVIEWER:
            raise GlAuthorizationError("Finance reviewer role is required")
        expense = self.repo.get_expense(expense_id)
        if expense is None:
            return None
        recommendation = self.repo.get_recommendation(expense_id)
        if recommendation is None:
            raise GlConflictError("GL recommendation has not been created")
        if recommendation.status != "PROPOSED":
            return recommendation
        if expense.employee_id == user.employee.id:
            raise GlAuthorizationError("Expense owner cannot review their own GL recommendation")
        if expense.status != ExpenseStatus.POLICY_CHECKED:
            raise GlConflictError("GL review requires POLICY_CHECKED status")

        original_account = self.repo.get_account_by_code(recommendation.recommended_code, expense.expense_date)
        if request.action is GlReviewAction.CONFIRM:
            if original_account is None:
                raise GlConflictError("Recommended GL mapping is stale or inactive")
            recommendation.status = "CONFIRMED"
            action = "GL_CONFIRMED"
        elif request.action is GlReviewAction.OVERRIDE:
            assert request.account_code is not None
            account = self.repo.get_account_by_code(request.account_code, expense.expense_date)
            if account is None:
                raise GlConflictError("Override account is inactive or not effective")
            snapshot = self._snapshot(account)
            recommendation.gl_account_id = account.id
            recommendation.recommended_code = account.code
            recommendation.recommended_name = account.name
            recommendation.mapping_snapshot = snapshot
            recommendation.snapshot_hash = self._hash(snapshot)
            recommendation.provenance = {
                "engine": "finance-reviewer-override",
                "mapping_id": account.id,
                "mapping_version": account.mapping_version,
            }
            recommendation.status = "OVERRIDDEN"
            recommendation.reason_codes = [*recommendation.reason_codes, "FINANCE_OVERRIDE"]
            recommendation.reasons = [*recommendation.reasons, request.reason or "Finance override"]
            action = "GL_OVERRIDDEN"
        else:
            recommendation.status = "REJECTED"
            recommendation.reason_codes = [*recommendation.reason_codes, "FINANCE_REJECTED"]
            recommendation.reasons = [*recommendation.reasons, request.reason or "Finance rejected recommendation"]
            action = "GL_REJECTED"

        recommendation.reviewed_by = user.employee.employee_number
        recommendation.review_reason = request.reason
        recommendation.reviewed_at = datetime.now(UTC)
        if request.action is not GlReviewAction.REJECT:
            expense.status = ExpenseWorkflow(expense.status).transition_to(ExpenseStatus.GL_ASSIGNED)
        self.repo.add(
            AuditEvent(
                expense_id=expense.id,
                actor_type="FINANCE_REVIEWER",
                actor_id=user.employee.employee_number,
                action=action,
                details={
                    "recommendation_id": recommendation.id,
                    "code": recommendation.recommended_code,
                    "status": recommendation.status,
                    "reason": request.reason,
                    "snapshot_hash": recommendation.snapshot_hash,
                },
            )
        )
        self.repo.commit()
        self.repo.refresh(recommendation)
        return recommendation

    def get(self, expense_id: int, user: CurrentUser) -> GlRecommendation | None:
        if user.role is UserRole.FINANCE_REVIEWER:
            return self.repo.get_recommendation(expense_id)
        if self.repo.get_owned_expense(expense_id, user.employee.id) is None:
            return None
        return self.repo.get_recommendation(expense_id)
