import pytest

from app.workflow.engine import ExpenseWorkflow, InvalidStateTransition, allowed_transitions
from app.workflow.states import ExpenseStatus

VALID_TRANSITIONS = {
    ExpenseStatus.UPLOADED: {ExpenseStatus.OCR_COMPLETED, ExpenseStatus.FAILED},
    ExpenseStatus.OCR_COMPLETED: {ExpenseStatus.EMPLOYEE_CONFIRMED, ExpenseStatus.FAILED},
    ExpenseStatus.EMPLOYEE_CONFIRMED: {
        ExpenseStatus.POLICY_CHECKED,
        ExpenseStatus.POLICY_REVIEW_REQUIRED,
        ExpenseStatus.FAILED,
    },
    ExpenseStatus.POLICY_REVIEW_REQUIRED: {
        ExpenseStatus.POLICY_CHECKED,
        ExpenseStatus.REJECTED,
        ExpenseStatus.FAILED,
    },
    ExpenseStatus.POLICY_CHECKED: {ExpenseStatus.GL_ASSIGNED, ExpenseStatus.REJECTED, ExpenseStatus.FAILED},
    ExpenseStatus.GL_ASSIGNED: {ExpenseStatus.PENDING_APPROVAL, ExpenseStatus.APPROVED, ExpenseStatus.FAILED},
    ExpenseStatus.PENDING_APPROVAL: {ExpenseStatus.APPROVED, ExpenseStatus.REJECTED},
    ExpenseStatus.APPROVED: {ExpenseStatus.POSTED, ExpenseStatus.FAILED},
    ExpenseStatus.REJECTED: set(),
    ExpenseStatus.POSTED: set(),
    ExpenseStatus.FAILED: set(),
}


@pytest.mark.parametrize("source,targets", VALID_TRANSITIONS.items())
def test_allowed_transition_contract(source: ExpenseStatus, targets: set[ExpenseStatus]) -> None:
    assert set(allowed_transitions(source)) == targets
    workflow = ExpenseWorkflow(source)
    for target in ExpenseStatus:
        if target in targets:
            assert workflow.transition_to(target) == target
        else:
            with pytest.raises(InvalidStateTransition):
                workflow.transition_to(target)
