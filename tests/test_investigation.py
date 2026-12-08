import pytest

from payment_assistant.domain.models import ActionType, FailureCode
from payment_assistant.repository import InMemoryRepository, NotFoundError
from payment_assistant.services.investigation import NotAFailedPaymentError, investigate


def test_investigate_failed_payment(repo: InMemoryRepository) -> None:
    report = investigate(repo, "TXN-0001")
    assert report.diagnosis.code is FailureCode.INSUFFICIENT_FUNDS
    assert report.source == "rules"
    assert [r.action for r in report.recommendations] == [
        ActionType.NOTIFY_CUSTOMER,
        ActionType.RETRY_PAYMENT,
    ]
    assert [t.id for t in report.related_transactions] == ["TXN-0002"]


def test_investigate_unknown_transaction(repo: InMemoryRepository) -> None:
    with pytest.raises(NotFoundError):
        investigate(repo, "TXN-9999")


def test_investigate_rejects_successful_payment(repo: InMemoryRepository) -> None:
    with pytest.raises(NotAFailedPaymentError):
        investigate(repo, "TXN-0002")


def test_investigation_is_read_only(repo: InMemoryRepository) -> None:
    investigate(repo, "TXN-0001")
    investigate(repo, "TXN-0003")
    assert repo.list_action_requests() == []
    assert repo.list_audit() == []
