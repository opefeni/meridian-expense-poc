# Phase 5 — Governed GL Recommendation

Phase 5 recommends an effective GL mapping only after policy clearance. The expense owner may request a recommendation, but a distinct finance reviewer must confirm, override, or reject it.

## Controls

- Segregation of duties between claimant and finance reviewer.
- Effective-dated, currency- and legal-entity-aware mappings.
- Cost-centre-specific precedence with general fallback.
- Immutable mapping snapshot and SHA-256 integrity hash.
- Deterministic match score, not statistical confidence.
- Confirmation-time stale mapping validation.
- Override and rejection require finance review; reasons are mandatory.
- Rejection leaves the expense in `POLICY_CHECKED`; confirmation or override advances to `GL_ASSIGNED`.

## POC identity

The local demo uses trusted headers. `EMP-1001` is the expense owner and `FIN-2001` is the seeded finance reviewer. This is not production authentication.
