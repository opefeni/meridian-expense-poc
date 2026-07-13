# Architecture Decision Record

## ADR-001 — Modular monolith
Use a single deployable backend with explicit API, service, repository, workflow, and persistence boundaries. This keeps the POC fast while preserving extraction seams.

## ADR-002 — SQLite with Alembic
SQLite minimizes local setup; Alembic prevents startup-time schema mutation and makes later PostgreSQL migration reviewable. Move to PostgreSQL before concurrent workers or multi-user pilot traffic.

## ADR-003 — Separate liveness and readiness
Liveness reports process health. Readiness executes `SELECT 1` so orchestration does not route traffic to an application without database access.

## ADR-004 — No authentication in Phase 1
Authentication is intentionally deferred, but Phase 2 must introduce a trusted user-context abstraction before accepting receipt data.

## ADR-005 — Secure upload contract before implementation
Receipt ingestion will not begin until MIME verification, size limits, opaque filenames, isolated storage, ownership metadata, and malware-scanning boundaries are represented.

## ADR-006: Trusted POC identity header
Use `X-Employee-Number` as a replaceable trusted-user boundary for the local POC. It demonstrates ownership checks without pretending to be production authentication. Replace it with OIDC/JWT before pilot deployment.

## ADR-007: Local opaque receipt storage
Store validated receipt bytes outside the web root using server-generated keys. The storage adapter permits replacement with object storage without changing API or domain logic.
