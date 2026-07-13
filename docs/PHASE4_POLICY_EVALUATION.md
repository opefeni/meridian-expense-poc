# Phase 4 — Governed Policy Evaluation

## Objective

Evaluate only employee-confirmed expense data against the policy effective on the expense date. Persist enough evidence to explain the result even after the source rule changes or the expense is deleted.

## Decision table

| Condition | Decision | Approval required | Processing hold | Downstream allowed | Expense status |
|---|---|---:|---:|---:|---|
| Applicable rule and amount ≤ limit | `WITHIN_POLICY` | No | No | Yes | `POLICY_CHECKED` |
| Applicable rule, amount > limit, approval route exists | `REQUIRES_APPROVAL` | Yes | No | Yes | `POLICY_CHECKED` |
| Category rule exists but currency differs | `MANUAL_REVIEW` | No | Yes | No | `POLICY_REVIEW_REQUIRED` |
| No effective applicable rule | `MANUAL_REVIEW` | No | Yes | No | `POLICY_REVIEW_REQUIRED` |
| Amount > limit but rule has no approval route | `MANUAL_REVIEW` | No | Yes | No | `POLICY_REVIEW_REQUIRED` |

A later GL service must require both `status == POLICY_CHECKED` and `downstream_allowed == true`. It must never infer permission merely because a policy evaluation row exists.

## Rule selection

Rules are matched using:

- category;
- currency;
- expense date within effective dates;
- active status;
- cost centre, with a cost-centre-specific rule taking precedence over a general rule;
- highest applicable version.

Every rule includes policy code, version, jurisdiction, employee group, creator, and approver metadata.

## Explainability and evidence

Each evaluation stores:

- policy code and version;
- amount, currency, limit, and variance;
- stable reason codes;
- display explanations generated from trusted templates;
- the complete matched-rule snapshot;
- SHA-256 hash of the canonical snapshot;
- downstream and hold disposition;
- immutable audit details.

`PolicyEvaluation.expense_id` uses `ON DELETE SET NULL`, while `original_expense_id` preserves the historical reference.

## Governance boundary

This POC intentionally has no policy-editing API. Production policy administration requires:

- policy-admin role;
- separation of author and approver;
- before/after change audit;
- effective dating;
- policy simulation and regression tests;
- rollback and deactivation rather than destructive updates.

## Deferred production controls

- PostgreSQL and transaction-level concurrency testing;
- centralized decision metrics and alerts;
- rule administration with four-eyes approval;
- multi-jurisdiction and employee-grade inheritance;
- formal business-owner sign-off on policy fixtures.
