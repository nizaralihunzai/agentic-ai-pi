from decimal import Decimal

import pytest
from pydantic import ValidationError

from conftest import make_txn
from payment_assistant.domain.models import Customer, PaymentStatus, RiskTier


def test_valid_transaction_builds() -> None:
    txn = make_txn("TXN-0001")
    assert txn.amount == Decimal("25.00")


def test_failed_transaction_requires_failure_code() -> None:
    with pytest.raises(ValidationError, match="must have a failure_code"):
        make_txn("TXN-0001", failure_code=None)


def test_only_failed_transactions_have_failure_code() -> None:
    with pytest.raises(ValidationError, match="only failed transactions"):
        make_txn("TXN-0001", status=PaymentStatus.SUCCEEDED)


@pytest.mark.parametrize("card", ["4242424242424242", "**** 42", "1234 5678"])
def test_unmasked_card_rejected(card: str) -> None:
    with pytest.raises(ValidationError, match="masked_card"):
        make_txn("TXN-0001", masked_card=card)


@pytest.mark.parametrize("amount", [Decimal("0"), Decimal("-5.00"), Decimal("1.234")])
def test_invalid_amount_rejected(amount: Decimal) -> None:
    with pytest.raises(ValidationError):
        make_txn("TXN-0001", amount=amount)


def test_non_synthetic_email_rejected() -> None:
    with pytest.raises(ValidationError, match="example.com"):
        Customer(id="C", name="X", email="x@gmail.com", country="GB", risk_tier=RiskTier.LOW)


def test_models_are_immutable() -> None:
    txn = make_txn("TXN-0001")
    with pytest.raises(ValidationError):
        txn.amount = Decimal("1.00")  # type: ignore[misc]
