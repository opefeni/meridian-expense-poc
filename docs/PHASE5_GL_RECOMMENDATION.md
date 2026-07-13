# Phase 5 — Explainable GL Recommendation

Phase 5 recommends a general-ledger account only for expenses that have employee-confirmed data and a policy evaluation with `downstream_allowed=true`. Manual-review expenses are rejected.

The deterministic mapping engine prefers an active cost-centre-specific account and falls back to a general category account. It records the account, confidence, reason codes, and engine provenance. Creating a recommendation does not change expense state. Explicit confirmation transitions `POLICY_CHECKED` to `GL_ASSIGNED` and writes an audit event.

The POC does not post entries or permit free-form account creation. Production usage requires finance-owned mappings, effective dates, segregation of duties, and authenticated reviewer roles.
