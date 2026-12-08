from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest

from payment_assistant.domain.models import (
    Customer,
    FailureCode,
    PaymentMethod,
    PaymentStatus,
    RiskTier,
    Transaction,
)
from payment_assistant.repository import InMemoryRepository

T0 = datetime(2026, 11, 1, 12, 0, tzinfo=UTC)


def make_txn(txn_id: str, **overrides: Any) -> Transaction:
    fields: dict[str, Any] = {
        "id": txn_id,
        "customer_id": "CUS-001",
        "amount": Decimal("25.00"),
        "currency": "GBP",
        "method": PaymentMethod.CARD,
        "status": PaymentStatus.FAILED,
        "failure_code": FailureCode.INSUFFICIENT_FUNDS,
        "merchant_id": "MRC-001",
        "created_at": T0,
        "attempt_count": 1,
        "masked_card": "**** 4242",
    }
    fields.update(overrides)
    return Transaction(**fields)


@pytest.fixture
def customers() -> list[Customer]:
    return [
        Customer(
            id="CUS-001",
            name="Ava Archer",
            email="ava@example.com",
            country="GB",
            risk_tier=RiskTier.LOW,
        ),
        Customer(
            id="CUS-002",
            name="Ben Brook",
            email="ben@example.com",
            country="US",
            risk_tier=RiskTier.HIGH,
        ),
    ]


@pytest.fixture
def transactions() -> list[Transaction]:
    return [
        make_txn("TXN-0001"),
        make_txn(
            "TXN-0002",
            status=PaymentStatus.SUCCEEDED,
            failure_code=None,
            created_at=T0 + timedelta(hours=1),
        ),
        make_txn("TXN-0003", customer_id="CUS-002", failure_code=FailureCode.FRAUD_SUSPECTED),
    ]


@pytest.fixture
def repo(customers: list[Customer], transactions: list[Transaction]) -> InMemoryRepository:
    return InMemoryRepository(customers, transactions)
