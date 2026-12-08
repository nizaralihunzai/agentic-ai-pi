from datetime import timedelta

import pytest

from conftest import T0, make_txn
from payment_assistant.domain.models import (
    ActionType,
    Customer,
    FailureCategory,
    FailureCode,
    PaymentStatus,
    RiskTier,
)
from payment_assistant.domain.rules import RULES, diagnose

EXPECTED = {
    FailureCode.INSUFFICIENT_FUNDS: (
        FailureCategory.CUSTOMER,
        [ActionType.NOTIFY_CUSTOMER, ActionType.RETRY_PAYMENT],
    ),
    FailureCode.CARD_EXPIRED: (FailureCategory.CUSTOMER, [ActionType.NOTIFY_CUSTOMER]),
    FailureCode.INVALID_CVV: (FailureCategory.CUSTOMER, [ActionType.NOTIFY_CUSTOMER]),
    FailureCode.LIMIT_EXCEEDED: (FailureCategory.CUSTOMER, [ActionType.NOTIFY_CUSTOMER]),
    FailureCode.ISSUER_UNAVAILABLE: (FailureCategory.ISSUER, [ActionType.RETRY_PAYMENT]),
    FailureCode.NETWORK_TIMEOUT: (FailureCategory.TECHNICAL, [ActionType.RETRY_PAYMENT]),
    FailureCode.FRAUD_SUSPECTED: (
        FailureCategory.FRAUD,
        [ActionType.BLOCK_CARD, ActionType.ESCALATE_FRAUD],
    ),
    FailureCode.DUPLICATE_TRANSACTION: (FailureCategory.TECHNICAL, []),
    FailureCode.UNKNOWN: (FailureCategory.UNKNOWN, []),
}


def test_every_failure_code_has_a_rule() -> None:
    assert set(RULES) == set(FailureCode) == set(EXPECTED)


@pytest.mark.parametrize("code", list(FailureCode))
def test_diagnosis_per_failure_code(code: FailureCode) -> None:
    txn = make_txn("TXN-0001", failure_code=code)
    diagnosis, recs = diagnose(txn, [txn])
    category, actions = EXPECTED[code]
    assert diagnosis.code is code
    assert diagnosis.category is category
    assert [r.action for r in recs] == actions
    assert 0 <= diagnosis.confidence <= 1


def test_unknown_code_asks_for_manual_review() -> None:
    diagnosis, _ = diagnose(make_txn("TXN-0001", failure_code=FailureCode.UNKNOWN), [])
    assert any("manual review" in e for e in diagnosis.evidence)


def test_retry_dropped_when_retry_limit_reached() -> None:
    txn = make_txn("TXN-0001", attempt_count=3)
    diagnosis, recs = diagnose(txn, [txn])
    assert ActionType.RETRY_PAYMENT not in [r.action for r in recs]
    assert ActionType.NOTIFY_CUSTOMER in [r.action for r in recs]
    assert any("Retry limit" in e for e in diagnosis.evidence)


def _success(txn_id: str, **overrides: object):
    return make_txn(txn_id, status=PaymentStatus.SUCCEEDED, failure_code=None, **overrides)


DUPLICATE = make_txn(
    "TXN-0009",
    failure_code=FailureCode.DUPLICATE_TRANSACTION,
    created_at=T0 + timedelta(minutes=2),
)


def test_declined_duplicate_of_one_success_notifies_not_refunds() -> None:
    diagnosis, recs = diagnose(DUPLICATE, [_success("TXN-0001"), DUPLICATE])
    assert [r.action for r in recs] == [ActionType.NOTIFY_CUSTOMER]
    assert ActionType.ISSUE_REFUND not in [r.action for r in recs]
    assert any("charged only once" in e and "TXN-0001" in e for e in diagnosis.evidence)


def test_two_successful_charges_recommend_refund() -> None:
    history = [_success("TXN-0001"), _success("TXN-0002"), DUPLICATE]
    diagnosis, recs = diagnose(DUPLICATE, history)
    assert [r.action for r in recs] == [ActionType.ISSUE_REFUND]
    assert any("charged 2 times" in e for e in diagnosis.evidence)


def test_duplicate_without_match_needs_manual_review() -> None:
    different = [
        _success("TXN-0001", amount="99.00"),
        _success("TXN-0002", merchant_id="MRC-002"),
        _success("TXN-0003", customer_id="CUS-002"),
        make_txn("TXN-0004"),  # same details but failed, so not a charge
    ]
    diagnosis, recs = diagnose(DUPLICATE, [*different, DUPLICATE])
    assert recs == []
    assert any("manual review" in e for e in diagnosis.evidence)


def test_repeated_failures_high_risk_boost_confidence() -> None:
    history = [
        make_txn(f"TXN-000{i}", failure_code=FailureCode.FRAUD_SUSPECTED) for i in range(1, 4)
    ]
    high = Customer(
        id="CUS-001", name="A", email="a@example.com", country="GB", risk_tier=RiskTier.HIGH
    )
    base, _ = diagnose(history[0], history[:1])
    boosted, _ = diagnose(history[0], history, high)
    assert boosted.confidence > base.confidence
    assert any("3 failed payments" in e for e in boosted.evidence)
    assert any("high risk" in e for e in boosted.evidence)


def test_diagnose_rejects_non_failed_transaction() -> None:
    ok = make_txn("TXN-0001", status=PaymentStatus.SUCCEEDED, failure_code=None)
    with pytest.raises(ValueError, match="not a failed payment"):
        diagnose(ok, [ok])
