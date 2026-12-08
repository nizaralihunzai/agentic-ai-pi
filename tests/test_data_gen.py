from collections import Counter

from payment_assistant.data_gen import DEFAULT_DATA_PATH, generate, to_json
from payment_assistant.domain.models import (
    Customer,
    FailureCode,
    PaymentStatus,
    RiskTier,
    Transaction,
)
from payment_assistant.repository import InMemoryRepository


def _load(seed: int = 42) -> tuple[list[Customer], list[Transaction]]:
    data = generate(seed)
    return (
        [Customer.model_validate(c) for c in data["customers"]],
        [Transaction.model_validate(t) for t in data["transactions"]],
    )


def test_same_seed_same_output() -> None:
    assert generate(42) == generate(42)
    assert generate(42) != generate(7)


def test_every_failure_code_is_present() -> None:
    _, txns = _load()
    assert {t.failure_code for t in txns if t.failure_code} == set(FailureCode)


def test_scenarios_are_present() -> None:
    customers, txns = _load()
    assert any(t.attempt_count >= 3 for t in txns)
    high_risk = {c.id for c in customers if c.risk_tier is RiskTier.HIGH}
    failures = Counter(t.customer_id for t in txns if t.status is PaymentStatus.FAILED)
    assert any(failures[c] >= 3 for c in high_risk)


def test_records_are_synthetic() -> None:
    customers, txns = _load()
    assert all(c.email.endswith("@example.com") for c in customers)
    assert all(t.masked_card is None or t.masked_card.startswith("**** ") for t in txns)
    assert len({t.id for t in txns}) == len(txns)


def test_committed_data_file_is_up_to_date() -> None:
    expected = to_json(generate(42))
    actual = DEFAULT_DATA_PATH.read_text(encoding="utf-8")
    assert actual == expected, "Regenerate with: python -m payment_assistant.data_gen"


def test_committed_data_loads_into_repository() -> None:
    repo = InMemoryRepository.from_json(DEFAULT_DATA_PATH)
    assert repo.list_transactions(status=PaymentStatus.FAILED)
