# Meridian POC Cursor rules

You are implementing an enterprise expense-management proof of concept.

## Architecture

- React and TypeScript frontend
- FastAPI backend
- SQLAlchemy persistence
- Repository and service boundaries
- Explicit expense state machine
- Structured agent interfaces
- Integration adapters for external systems

## Engineering rules

1. Implement only the requested phase; do not silently add later-phase functionality.
2. Keep HTTP handlers thin and place use-case logic in services.
3. Use Python and TypeScript type annotations.
4. Add validation, predictable errors, logging, and tests.
5. Do not bypass workflow transition validation.
6. Never commit secrets or API keys.
7. Prefer deterministic behavior for financial decisions; AI outputs must be structured and reviewable.
8. Update relevant documentation and tests whenever behavior changes.
9. Explain material design decisions before broad code generation.
