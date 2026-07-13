# Phase 8 — Hardened Mock NetSuite Posting

## Objective

Prove a safe external financial-write boundary without requiring real NetSuite credentials.

## Key decisions

- A durable posting intent is separate from individual attempts.
- Definitive failures may be retried; uncertain outcomes must be reconciled.
- Timeout does not imply failure because a remote journal may have been created.
- Payloads are generated from server-side approved evidence only.
- The mock adapter exposes the same posting and status-check methods expected from a future real adapter.

## Mock contract

Schema version: `MERIDIAN-NETSUITE-MOCK-2`.

The mock external reference is deterministic:

```text
NS-JE-{expense_id padded to six digits}
```

This is not a certified NetSuite SuiteTalk or RESTlet contract.

## Recovery rules

| Status | Allowed action |
|---|---|
| `POSTED` | Read only |
| `FAILED` | Retry if below maximum attempts |
| `UNCERTAIN` | Reconcile only |
| `RECONCILING` | Wait for reconciliation result |

## Real-adapter requirements

A production adapter must provide:

- credential retrieval from a secret manager;
- HTTP connect and read timeouts;
- externally enforced idempotency;
- bounded response parsing;
- status lookup or reconciliation;
- safe error classification;
- sandbox contract tests;
- rate-limit and retry guidance.
