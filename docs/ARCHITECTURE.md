# Meridian Expense POC Architecture

## System context

The POC demonstrates a governed expense lifecycle from receipt evidence through external-accounting posting while retaining a human decision point at every consequential finance boundary.

```text
Employee browser
      ↓
React frontend
      ↓ /api/v1
FastAPI modular monolith
      ├── Receipt ingestion and secure storage
      ├── OCR job and employee confirmation
      ├── Policy evaluation
      ├── GL recommendation and finance review
      ├── Approval routing
      ├── Payroll CSV export
      ├── NetSuite posting orchestration
      └── Audit events
      ↓
SQLite + local object storage (POC only)
```

## Trust boundaries

1. Browser-to-API identity headers are trusted only in the local demo.
2. Receipt files are untrusted and validated before storage.
3. OCR output is untrusted and cannot advance without employee confirmation.
4. Policy and GL decisions use confirmed server-side data.
5. GL confirmation, approval, payroll export, and posting use distinct demo roles.
6. External posting responses are untrusted and persisted only through bounded schemas.

## Phase 8 posting architecture

```text
POST request
    ↓
Accounting authorization
    ↓
Eligibility query
    ├── Expense APPROVED
    ├── GL CONFIRMED/OVERRIDDEN
    ├── Approval APPROVED/AUTO_APPROVED
    └── Payroll export evidence
    ↓
Durable posting intent
    ├── idempotency key
    ├── canonical fingerprint
    ├── request snapshot
    └── request SHA-256
    ↓
Posting attempt
    ↓
NetSuiteAdapter
    ├── Mock adapter in POC
    └── Real adapter in future
    ↓
┌───────────────┬────────────────┬─────────────────┐
│ POSTED        │ FAILED         │ UNCERTAIN       │
│ workflow done │ explicit retry │ reconciliation  │
└───────────────┴────────────────┴─────────────────┘
```

## Posting lifecycle

- `PENDING`: durable intent exists and provider operation has started.
- `POSTED`: external reference confirmed; expense becomes `POSTED`.
- `FAILED`: provider confirmed no posting; retry is allowed within the attempt limit.
- `UNCERTAIN`: request may have succeeded externally; blind retry is prohibited.
- `RECONCILING`: adapter status lookup is in progress.

A posting intent has many attempt records. Attempts distinguish `POST`, `RETRY`, and `RECONCILE` operations.

## Idempotency

The canonical fingerprint hashes:

- accounting actor;
- server-generated posting payload;
- payload schema version.

A repeated key is accepted only when the stored expense, actor, key, and fingerprint are equivalent. The application also assumes the real external adapter will support an external idempotency mechanism before automatic financial-write retries are enabled.

## Timeout model

The API bounds how long it waits for an adapter operation. A timed-out financial write becomes `UNCERTAIN`; it is not automatically retried. A real adapter must additionally configure HTTP connection and read timeouts because Python cannot forcibly terminate a running thread.

## Integrity and audit

Each posting stores:

- request and response snapshots;
- SHA-256 hashes for both snapshots;
- adapter name and version;
- external reference;
- actor;
- attempt count;
- safe error state;
- timestamps.

Each attempt and lifecycle decision is independently auditable.

## Minikube topology

```text
NodePort 30080
      ↓
Frontend Service → Nginx pod
                       ↓ proxy /api
                 Backend Service
                       ↓
          Backend pod (one replica)
          ├── Alembic init container
          ├── FastAPI container
          └── PVC mounted at /app/data
```

One backend replica is intentional because SQLite and the local receipt store use a `ReadWriteOnce` PVC. PostgreSQL and shared object storage are prerequisites for horizontal scaling.

## Production evolution

- Replace trusted headers with OIDC/JWT and scoped RBAC.
- Replace SQLite with PostgreSQL.
- Replace local storage with encrypted object storage.
- Replace in-process OCR and posting execution with durable workers.
- Implement SuiteTalk/RESTlet adapter contract tests in a NetSuite sandbox.
- Add centralized metrics, traces, audit retention, reconciliation, and reversals.
