"""Data access. In-memory for now; a database can replace it behind the same Protocol."""

import json
from pathlib import Path
from typing import Protocol

from payment_assistant.domain.models import (
    ActionRequest,
    AuditEvent,
    Customer,
    PaymentStatus,
    Transaction,
)


class NotFoundError(LookupError):
    """Raised when a requested record does not exist."""


class PaymentRepository(Protocol):
    def get_transaction(self, txn_id: str) -> Transaction: ...
    def list_transactions(
        self, status: PaymentStatus | None = None, customer_id: str | None = None
    ) -> list[Transaction]: ...
    def get_customer(self, customer_id: str) -> Customer: ...
    def next_action_request_id(self) -> str: ...
    def save_action_request(self, request: ActionRequest) -> None: ...
    def get_action_request(self, request_id: str) -> ActionRequest: ...
    def list_action_requests(self) -> list[ActionRequest]: ...
    def append_audit(self, event: AuditEvent) -> None: ...
    def list_audit(self) -> list[AuditEvent]: ...


class InMemoryRepository:
    def __init__(self, customers: list[Customer], transactions: list[Transaction]) -> None:
        self._customers = {c.id: c for c in customers}
        self._transactions = {t.id: t for t in transactions}
        self._action_requests: dict[str, ActionRequest] = {}
        self._audit: list[AuditEvent] = []

    @classmethod
    def from_json(cls, path: Path) -> "InMemoryRepository":
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(
            customers=[Customer.model_validate(c) for c in data["customers"]],
            transactions=[Transaction.model_validate(t) for t in data["transactions"]],
        )

    def get_transaction(self, txn_id: str) -> Transaction:
        try:
            return self._transactions[txn_id]
        except KeyError:
            raise NotFoundError(f"transaction {txn_id} not found") from None

    def list_transactions(
        self, status: PaymentStatus | None = None, customer_id: str | None = None
    ) -> list[Transaction]:
        return [
            t
            for t in self._transactions.values()
            if (status is None or t.status is status)
            and (customer_id is None or t.customer_id == customer_id)
        ]

    def get_customer(self, customer_id: str) -> Customer:
        try:
            return self._customers[customer_id]
        except KeyError:
            raise NotFoundError(f"customer {customer_id} not found") from None

    def next_action_request_id(self) -> str:
        return f"ACT-{len(self._action_requests) + 1:04d}"

    def save_action_request(self, request: ActionRequest) -> None:
        self._action_requests[request.id] = request

    def get_action_request(self, request_id: str) -> ActionRequest:
        try:
            return self._action_requests[request_id]
        except KeyError:
            raise NotFoundError(f"action request {request_id} not found") from None

    def list_action_requests(self) -> list[ActionRequest]:
        return list(self._action_requests.values())

    def append_audit(self, event: AuditEvent) -> None:
        self._audit.append(event)

    def list_audit(self) -> list[AuditEvent]:
        return list(self._audit)
