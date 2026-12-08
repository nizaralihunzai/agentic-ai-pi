"""Read-only investigation of failed payments. Never creates action requests."""

from payment_assistant.domain.models import InvestigationReport, PaymentStatus
from payment_assistant.domain.rules import diagnose
from payment_assistant.repository import NotFoundError, PaymentRepository


class NotAFailedPaymentError(ValueError):
    """Raised when asked to investigate a payment that did not fail."""


def investigate(repo: PaymentRepository, txn_id: str) -> InvestigationReport:
    txn = repo.get_transaction(txn_id)
    if txn.status is not PaymentStatus.FAILED:
        raise NotAFailedPaymentError(
            f"transaction {txn_id} has status {txn.status.value}; "
            "only failed payments are investigated"
        )

    history = repo.list_transactions(customer_id=txn.customer_id)
    try:
        customer = repo.get_customer(txn.customer_id)
    except NotFoundError:
        customer = None

    diagnosis, recommendations = diagnose(txn, history, customer)
    related = sorted((t for t in history if t.id != txn.id), key=lambda t: t.created_at)
    return InvestigationReport(
        transaction=txn,
        diagnosis=diagnosis,
        recommendations=recommendations,
        related_transactions=related,
    )
