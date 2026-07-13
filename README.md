# Meridian Expense Platform POC — Hardened Phase 8

Prepared by **Gbeminiyi  Ajayi**.

This repository implements the complete local POC vertical slice:

```text
Receipt upload → OCR → employee confirmation → policy evaluation
→ GL review → approval routing → payroll CSV → mock NetSuite posting → audit trail
```

Phase 8 hardens the external financial-posting boundary with durable posting intents, attempt history, request/response integrity hashes, bounded API waiting, explicit retry for definitive failures, and reconciliation for uncertain outcomes.

## What Phase 8 proves

- Only an `ACCOUNTING_POSTER` may initiate posting.
- Posting uses only server-side approved, GL-confirmed, payroll-exported evidence.
- One durable posting intent exists per expense.
- Every provider operation is captured as a posting attempt.
- A definitive `FAILED` result may be retried within the configured limit.
- An `UNCERTAIN` result is never blindly retried; it must be reconciled through the adapter status contract.
- Idempotent replays validate expense, actor, key, and request fingerprint.
- Request and response snapshots carry SHA-256 integrity hashes.
- The expense reaches `POSTED` only after durable confirmed success.

## POC identities

| Employee number | Role | Purpose |
|---|---|---|
| `EMP-1001` | `EMPLOYEE` | Submit and confirm receipt |
| `FIN-2001` | `FINANCE_REVIEWER` | Review GL recommendation |
| `MGR-3001` | `APPROVER` | Approve over-limit expense |
| `PAY-4001` | `PAYROLL_OPERATOR` | Generate payroll CSV |
| `ACC-5001` | `ACCOUNTING_POSTER` | Post to mock NetSuite |

These trusted headers are for local demonstration only.

## Technology

- React + TypeScript + Vite
- FastAPI + SQLAlchemy + Alembic
- SQLite for the single-node POC
- Tesseract and Poppler for local OCR
- Docker Compose
- Kubernetes manifests for Minikube

## Run with Docker Compose

```bash
docker compose build --no-cache
docker compose up -d
docker compose ps
```

Open:

- Frontend: `http://localhost:5173`
- API docs: `http://localhost:8000/docs`
- Readiness: `http://localhost:8000/api/v1/health/ready`

Inspect logs:

```bash
docker compose logs --no-color migrate backend frontend
```

The Compose environment explicitly configures:

```text
NETSUITE_PROVIDER=mock
NETSUITE_TIMEOUT_SECONDS=5
NETSUITE_MAX_ATTEMPTS=2
```

## Run with Minikube

Follow [docs/MINIKUBE.md](docs/MINIKUBE.md).

The supplied manifests provide:

- an Alembic init container;
- one backend replica;
- a `ReadWriteOnce` PVC for SQLite and receipt storage;
- readiness and liveness probes;
- non-root containers with dropped Linux capabilities;
- a frontend NodePort service;
- explicit mock NetSuite configuration.

Quick deployment:

```bash
minikube start --cpus=4 --memory=6144 --disk-size=20g
docker build -t meridian-backend:1.4.0 ./backend
docker build --build-arg VITE_API_BASE_URL=/api/v1 -t meridian-frontend:1.4.0 ./frontend
minikube image load meridian-backend:1.4.0
minikube image load meridian-frontend:1.4.0
kubectl apply -k k8s/base
kubectl -n meridian-poc rollout status deployment/meridian-backend
kubectl -n meridian-poc rollout status deployment/meridian-frontend
minikube service meridian-frontend -n meridian-poc --url
```

## NetSuite endpoints

```text
POST /api/v1/expenses/{expense_id}/netsuite/post
POST /api/v1/expenses/{expense_id}/netsuite/retry
POST /api/v1/expenses/{expense_id}/netsuite/reconcile
GET  /api/v1/expenses/{expense_id}/netsuite/posting
GET  /api/v1/expenses/{expense_id}/netsuite/attempts
```

Initial posting requires:

```text
X-Employee-Number: ACC-5001
X-User-Role: ACCOUNTING_POSTER
Idempotency-Key: expense-21-netsuite-v2
```

## Quality gates

Backend:

```bash
cd backend
python -m pip install -r requirements.txt
alembic upgrade head
ruff check app tests alembic
mypy app
pytest --cov=app --cov-report=term-missing
```

Frontend:

```bash
cd frontend
npm ci
npm run lint
npm test -- --run
npm run build
npm audit --omit=dev
```

Repository hygiene:

```bash
python scripts/check_clean_source.py .
```

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Assumptions and boundaries](docs/ASSUMPTIONS.md)
- [Minikube guide](docs/MINIKUBE.md)
- [Phase 8 posting design](docs/PHASE8_NETSUITE_POSTING.md)
- [POC specification](docs/POC_SPEC.md)

## Important boundaries

This is a production-oriented local POC, not a production finance system. It does not include real NetSuite credentials, SuiteTalk compatibility, enterprise SSO, PostgreSQL, managed object storage, a durable distributed worker queue, or centralized audit retention.
