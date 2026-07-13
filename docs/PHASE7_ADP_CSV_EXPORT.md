# Phase 7 — Governed ADP CSV Export

Phase 7 creates persisted reimbursement CSV batches from approved expenses. Only the seeded payroll operator can generate, list, retrieve, or download exports.

## Controls

- Every expense must be `APPROVED` and have approved routing and confirmed GL evidence.
- A batch contains one currency and at most 100 explicitly selected expenses.
- Each expense can appear in only one ADP export.
- `batch_key` makes retries idempotent.
- CSV content, row snapshots, file hash, schema version, actor, and audit events are retained.
- Downloads use `Cache-Control: no-store` and an SHA-256 ETag.
- Expense state remains `APPROVED`; NetSuite posting is intentionally deferred.

## Demo identity

`PAY-4001` with role `PAYROLL_OPERATOR` is a trusted local-demo identity, not production authentication.


## Contract and lifecycle

The schema is an explicit mock contract for the POC, not certified ADP compatibility. Batch keys are bound to canonical request fingerprints. Downloads are audited, status changes from `GENERATED` to `DOWNLOADED`, and the stored SHA-256 can be independently reverified through the API. Spreadsheet formula prefixes are neutralized in textual fields.
