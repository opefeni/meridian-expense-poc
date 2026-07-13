# Meridian Expense POC specification

## Objective

Demonstrate one controlled, auditable expense lifecycle from receipt upload to mock financial posting.

## Target workflow

`UPLOADED → OCR_COMPLETED → EMPLOYEE_CONFIRMED → POLICY_CHECKED → GL_ASSIGNED → PENDING_APPROVAL → APPROVED → POSTED`

Exception states are `REJECTED` and `FAILED`.

## Phase 1 acceptance criteria

1. Backend starts and exposes health and system-information endpoints.
2. Frontend starts and confirms backend connectivity.
3. SQLite schema is created automatically for local development.
4. Seed data is idempotently inserted.
5. Workflow transitions are explicitly validated.
6. Automated tests cover health checks and workflow rules.
7. The repository can run locally or through Docker Compose.

## POC constraints

- SQLite is used for fast local setup.
- Authentication is deferred; user context will initially be simulated.
- External ADP and NetSuite integrations will use adapters and mock implementations.
- AI capabilities remain behind agent interfaces so deterministic fallbacks are possible.
