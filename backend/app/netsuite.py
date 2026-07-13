from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class NetSuitePostResult:
    external_reference: str
    response: dict[str, object]


@dataclass(frozen=True)
class NetSuiteStatusResult:
    found: bool
    external_reference: str | None
    response: dict[str, object]


class NetSuiteAdapterError(RuntimeError):
    def __init__(
        self, code: str, message: str, *, uncertain: bool = False, retryable: bool = False
    ) -> None:
        super().__init__(message)
        self.code = code
        self.uncertain = uncertain
        self.retryable = retryable


class NetSuiteAdapter(Protocol):
    name: str
    version: str
    supports_external_idempotency: bool

    def post_journal(self, payload: dict[str, object], idempotency_key: str) -> NetSuitePostResult: ...

    def get_posting_status(self, idempotency_key: str) -> NetSuiteStatusResult: ...


class MockNetSuiteAdapter:
    name = "mock-netsuite"
    version = "2"
    supports_external_idempotency = True

    def post_journal(self, payload: dict[str, object], idempotency_key: str) -> NetSuitePostResult:
        raw_expense_id = payload["expense_id"]
        if not isinstance(raw_expense_id, int):
            raise NetSuiteAdapterError("INVALID_PAYLOAD", "expense_id must be an integer")
        reference = f"NS-JE-{raw_expense_id:06d}"
        return NetSuitePostResult(
            external_reference=reference,
            response={
                "status": "SUCCESS",
                "journal_id": reference,
                "idempotency_key": idempotency_key,
            },
        )

    def get_posting_status(self, idempotency_key: str) -> NetSuiteStatusResult:
        # The mock adapter derives the deterministic journal from the key suffix when possible.
        parts = idempotency_key.split("-")
        expense_id = next((int(part) for part in parts if part.isdigit()), None)
        if expense_id is None:
            return NetSuiteStatusResult(found=False, external_reference=None, response={"status": "NOT_FOUND"})
        reference = f"NS-JE-{expense_id:06d}"
        return NetSuiteStatusResult(
            found=True,
            external_reference=reference,
            response={"status": "SUCCESS", "journal_id": reference, "idempotency_key": idempotency_key},
        )


def build_netsuite_adapter(provider: str) -> NetSuiteAdapter:
    if provider == "mock":
        return MockNetSuiteAdapter()
    raise ValueError(f"Unsupported NetSuite provider: {provider}")
