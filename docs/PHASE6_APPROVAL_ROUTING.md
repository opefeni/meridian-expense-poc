# Phase 6 — Approval Routing

Phase 6 routes only expenses with confirmed GL assignments. Expenses within policy are auto-approved; expenses requiring approval are assigned to the employee's configured manager. The expense owner cannot decide their own request, and only the assigned approver can approve or reject it.

## Workflow

- `GL_ASSIGNED -> APPROVED` for policy-cleared auto-approval.
- `GL_ASSIGNED -> PENDING_APPROVAL -> APPROVED` for manager approval.
- `GL_ASSIGNED -> PENDING_APPROVAL -> REJECTED` for manager rejection.

Every route and decision creates an audit event. Approval evidence is retained independently through `original_expense_id` if an operational expense is later deleted.

## POC identities

- `EMP-1001`: expense owner
- `FIN-2001`: finance reviewer
- `MGR-3001`: assigned manager approver

These trusted headers are local-demo adapters, not production authentication.
