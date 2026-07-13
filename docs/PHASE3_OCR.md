# Phase 3 — Controlled OCR and Employee Confirmation

## Workflow

1. An employee starts OCR for an owned `UPLOADED` expense.
2. A unique OCR row is created in `PENDING`, preventing duplicate concurrent jobs.
3. A background task moves it to `PROCESSING` and invokes local Tesseract with a timeout.
4. The provider parses untrusted receipt text deterministically into a strict schema.
5. Success persists extraction fields and advances the expense to `OCR_COMPLETED`.
6. Classified failure persists `FAILED`, a safe error code, attempt count, and `OCR_FAILED` audit event.
7. The employee edits and confirms the extracted fields before the expense advances to `EMPLOYEE_CONFIRMED`.

## AI and security controls

- Receipt text is data, never executable instruction.
- Common instruction-like phrases are flagged for reviewer visibility.
- Output fields and confidence values are schema validated.
- Raw provider response is allow-listed and size-bounded by schema.
- Provider timeouts and retries are configurable.
- Original receipt evidence remains unchanged.
- Synthetic confidence is not used; confidence represents parser field-presence heuristics and is labelled as such in the POC.

## Production replacement boundaries

- Replace FastAPI background tasks with a durable queue.
- Replace trusted demo identity with OIDC/JWT.
- Replace local storage with encrypted managed object storage.
- Add PDF page rendering, real malware scanning, cost/usage telemetry, and a receipt evaluation dataset.
