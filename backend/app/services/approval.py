from datetime import UTC, datetime

from sqlalchemy.exc import IntegrityError

from app.core.auth import CurrentUser, UserRole
from app.models import ApprovalRequest, AuditEvent
from app.repositories.approval import ApprovalRepository
from app.schemas.approval import ApprovalAction, ApprovalDecisionRequest
from app.workflow.engine import ExpenseWorkflow
from app.workflow.states import ExpenseStatus


class ApprovalConflictError(Exception):
    pass


class ApprovalAuthorizationError(Exception):
    pass


class ApprovalService:
    def __init__(self, repo: ApprovalRepository) -> None:
        self.repo = repo

    def route(self, expense_id: int, user: CurrentUser) -> ApprovalRequest | None:
        expense = self.repo.get_owned_expense(expense_id, user.employee.id)
        if expense is None:
            return None
        existing = self.repo.get_request(expense_id)
        if existing is not None:
            return existing
        if expense.status != ExpenseStatus.GL_ASSIGNED:
            raise ApprovalConflictError("Approval routing requires GL_ASSIGNED status")
        policy = self.repo.get_policy(expense_id)
        gl = self.repo.get_gl(expense_id)
        if policy is None or gl is None or gl.status not in {"CONFIRMED", "OVERRIDDEN"}:
            raise ApprovalConflictError("Confirmed policy and GL evidence are required")
        if expense.amount is None:
            raise ApprovalConflictError("Expense amount is required")

        if not policy.approval_required:
            request = ApprovalRequest(
                expense_id=expense.id, original_expense_id=expense.id, status="AUTO_APPROVED",
                amount=expense.amount, currency=expense.currency, route_code="AUTO_POLICY_PASS",
                route_snapshot={"policy_evaluation_id": policy.id, "gl_recommendation_id": gl.id},
                reason_codes=["NO_APPROVAL_REQUIRED"], reasons=["Policy permits automatic approval"],
                decided_at=datetime.now(UTC),
            )
            expense.status = ExpenseWorkflow(expense.status).transition_to(ExpenseStatus.APPROVED)
            audit_action = "APPROVAL_AUTO_APPROVED"
        else:
            if not user.employee.manager_email:
                raise ApprovalConflictError("Employee manager route is not configured")
            approver = self.repo.get_employee_by_email(user.employee.manager_email)
            if approver is None:
                raise ApprovalConflictError("Configured approver identity was not found")
            request = ApprovalRequest(
                expense_id=expense.id, original_expense_id=expense.id, approver_employee_id=approver.id,
                approver_employee_number=approver.employee_number, approver_email=approver.email, status="PENDING",
                amount=expense.amount, currency=expense.currency, route_code="EMPLOYEE_MANAGER",
                route_snapshot={"manager_email": user.employee.manager_email, "policy_evaluation_id": policy.id, "gl_recommendation_id": gl.id},
                reason_codes=["POLICY_APPROVAL_REQUIRED"], reasons=list(policy.reasons),
            )
            expense.status = ExpenseWorkflow(expense.status).transition_to(ExpenseStatus.PENDING_APPROVAL)
            audit_action = "APPROVAL_ROUTED"
        self.repo.add(request)
        self.repo.add(AuditEvent(expense_id=expense.id, actor_type="SYSTEM", actor_id="approval-service", action=audit_action, details={"route_code": request.route_code, "approver": request.approver_employee_number, "status": request.status}))
        try:
            self.repo.commit()
        except IntegrityError:
            self.repo.rollback()
            existing = self.repo.get_request(expense_id)
            if existing is not None:
                return existing
            raise
        self.repo.refresh(request)
        return request

    def decide(self, expense_id: int, user: CurrentUser, payload: ApprovalDecisionRequest) -> ApprovalRequest | None:
        if user.role is not UserRole.APPROVER:
            raise ApprovalAuthorizationError("Approver role is required")
        expense = self.repo.get_expense(expense_id)
        request = self.repo.get_request(expense_id)
        if expense is None or request is None:
            return None
        if request.status != "PENDING":
            return request
        if request.approver_employee_id != user.employee.id:
            raise ApprovalAuthorizationError("Approval request is assigned to another approver")
        if expense.employee_id == user.employee.id:
            raise ApprovalAuthorizationError("Expense owner cannot approve their own expense")
        if expense.status != ExpenseStatus.PENDING_APPROVAL:
            raise ApprovalConflictError("Expense is not pending approval")
        if payload.action is ApprovalAction.APPROVE:
            request.status = "APPROVED"
            expense.status = ExpenseWorkflow(expense.status).transition_to(ExpenseStatus.APPROVED)
            action = "APPROVAL_APPROVED"
        else:
            request.status = "REJECTED"
            expense.status = ExpenseWorkflow(expense.status).transition_to(ExpenseStatus.REJECTED)
            action = "APPROVAL_REJECTED"
        request.decision_reason = payload.reason
        request.decided_at = datetime.now(UTC)
        self.repo.add(AuditEvent(expense_id=expense.id, actor_type="APPROVER", actor_id=user.employee.employee_number, action=action, details={"approval_request_id": request.id, "status": request.status, "reason": payload.reason}))
        self.repo.commit()
        self.repo.refresh(request)
        return request

    def get(self, expense_id: int, user: CurrentUser) -> ApprovalRequest | None:
        request = self.repo.get_request(expense_id)
        if request is None:
            return None
        expense = self.repo.get_expense(expense_id)
        if expense is None:
            return request if user.role is UserRole.APPROVER else None
        if user.role is UserRole.APPROVER:
            return request if request.approver_employee_id == user.employee.id else None
        return request if expense.employee_id == user.employee.id else None
