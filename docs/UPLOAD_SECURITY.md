# Receipt Upload Security Contract

Implemented controls:

- JPEG, PNG, and PDF allow-list with extension/MIME agreement.
- Real image and PDF parsing instead of signature-only acceptance.
- Encrypted-PDF rejection and maximum image pixel count.
- 10 MB application and reverse-proxy limits.
- Bounded chunk streaming to temporary files while calculating SHA-256.
- Unicode-normalized display filenames with length and control-character restrictions.
- Opaque server-generated storage keys outside the web root.
- Mandatory explicit demo identity and employee-scoped reads.
- Idempotency-key support and cleanup after database failures.
- Audit metadata and retention deadlines.

Before using real data, replace the `POC_NOT_SCANNED` adapter with a malware scanner, introduce OIDC/JWT, encrypt managed object storage, enforce retention deletion, add rate limiting, and connect centralized security monitoring.
