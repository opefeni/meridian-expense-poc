# Assumptions and POC Boundaries

## Business assumptions

- One expense belongs to one employee and one cost centre.
- Only employee-confirmed receipt data can drive policy, GL, approval, export, or posting decisions.
- Payroll export evidence must exist before mock NetSuite posting.
- The POC uses CAD-focused seeded policy and accounting reference data.
- The mock ADP and NetSuite contracts are Meridian demonstration contracts, not certified vendor specifications.

## Identity and security assumptions

- `X-Employee-Number` and `X-User-Role` are trusted only in a local demonstration environment.
- Demo receipts must not contain real employee, card, payroll, or customer information.
- The included malware scanner is a replaceable boundary and not an enterprise malware service.
- A real deployment requires OIDC/JWT, managed secrets, encrypted object storage, centralized audit retention, and scoped RBAC.

## Data and deployment assumptions

- SQLite and local receipt storage are intentionally used for the single-node POC.
- The backend must run as one replica when using the supplied Minikube manifests.
- The PVC uses `ReadWriteOnce`; horizontal scaling requires PostgreSQL and shared object storage.
- Minikube has at least 4 CPUs, 6 GB RAM, and a default storage class.
- Images are built locally and loaded into Minikube; no registry credentials are required.

## External integration assumptions

- The mock NetSuite adapter supports deterministic external idempotency and status lookup.
- Uncertain financial writes are reconciled, not blindly retried.
- Definitive failures may be retried only within the configured attempt limit.
- A real NetSuite adapter must enforce HTTP connect/read timeouts and prove external idempotency semantics.
