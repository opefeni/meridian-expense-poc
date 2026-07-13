from dataclasses import dataclass

from app.workflow.states import ExpenseStatus


class InvalidStateTransition(ValueError):
    """Raised when an expense attempts an unsupported lifecycle transition."""


_ALLOWED_TRANSITIONS: dict[ExpenseStatus, frozenset[ExpenseStatus]] = {
    ExpenseStatus.UPLOADED: frozenset({ExpenseStatus.OCR_COMPLETED, ExpenseStatus.FAILED}),
    ExpenseStatus.OCR_COMPLETED: frozenset({ExpenseStatus.EMPLOYEE_CONFIRMED, ExpenseStatus.FAILED}),
    ExpenseStatus.EMPLOYEE_CONFIRMED: frozenset(
        {
            ExpenseStatus.POLICY_CHECKED,
            ExpenseStatus.POLICY_REVIEW_REQUIRED,
            ExpenseStatus.FAILED,
        }
    ),
    ExpenseStatus.POLICY_CHECKED: frozenset(
        {ExpenseStatus.GL_ASSIGNED, ExpenseStatus.REJECTED, ExpenseStatus.FAILED}
    ),
    ExpenseStatus.POLICY_REVIEW_REQUIRED: frozenset(
        {ExpenseStatus.POLICY_CHECKED, ExpenseStatus.REJECTED, ExpenseStatus.FAILED}
    ),
    ExpenseStatus.GL_ASSIGNED: frozenset(
        {ExpenseStatus.PENDING_APPROVAL, ExpenseStatus.APPROVED, ExpenseStatus.FAILED}
    ),
    ExpenseStatus.PENDING_APPROVAL: frozenset({ExpenseStatus.APPROVED, ExpenseStatus.REJECTED}),
    ExpenseStatus.APPROVED: frozenset({ExpenseStatus.POSTED, ExpenseStatus.FAILED}),
    ExpenseStatus.REJECTED: frozenset(),
    ExpenseStatus.POSTED: frozenset(),
    ExpenseStatus.FAILED: frozenset(),
}


@dataclass(frozen=True)
class ExpenseWorkflow:
    current: ExpenseStatus

    def can_transition_to(self, target: ExpenseStatus) -> bool:
        return target in _ALLOWED_TRANSITIONS[self.current]

    def transition_to(self, target: ExpenseStatus) -> ExpenseStatus:
        if not self.can_transition_to(target):
            raise InvalidStateTransition(f"Cannot transition expense from {self.current} to {target}")
        return target


def allowed_transitions(status: ExpenseStatus) -> list[ExpenseStatus]:
    return sorted(_ALLOWED_TRANSITIONS[status], key=str)
