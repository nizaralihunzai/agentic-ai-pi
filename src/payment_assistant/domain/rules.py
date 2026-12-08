"""Deterministic failure diagnosis: failure code + context -> diagnosis and recommendations."""

from dataclasses import dataclass

from payment_assistant.domain.models import (
    ActionType,
    Customer,
    FailureCategory,
    FailureCode,
    FailureDiagnosis,
    PaymentStatus,
    Recommendation,
    RiskTier,
    Transaction,
)

RETRY_LIMIT = 3
REPEATED_FAILURE_THRESHOLD = 3
HIGH_RISK_CONFIDENCE_BOOST = 0.1


@dataclass(frozen=True)
class Rule:
    cause: str
    category: FailureCategory
    confidence: float
    actions: tuple[tuple[ActionType, str], ...]


RULES: dict[FailureCode, Rule] = {
    FailureCode.INSUFFICIENT_FUNDS: Rule(
        "The customer's account did not have enough funds.",
        FailureCategory.CUSTOMER,
        0.9,
        (
            (ActionType.NOTIFY_CUSTOMER, "Ask the customer to top up or use another method."),
            (ActionType.RETRY_PAYMENT, "Funds may be available on a later attempt."),
        ),
    ),
    FailureCode.CARD_EXPIRED: Rule(
        "The card used has expired.",
        FailureCategory.CUSTOMER,
        0.95,
        ((ActionType.NOTIFY_CUSTOMER, "Ask the customer to update their card details."),),
    ),
    FailureCode.INVALID_CVV: Rule(
        "The security code entered did not match the card.",
        FailureCategory.CUSTOMER,
        0.9,
        ((ActionType.NOTIFY_CUSTOMER, "Ask the customer to re-enter their card details."),),
    ),
    FailureCode.LIMIT_EXCEEDED: Rule(
        "The payment exceeded the card or account limit.",
        FailureCategory.CUSTOMER,
        0.85,
        ((ActionType.NOTIFY_CUSTOMER, "Suggest a smaller amount or contacting their bank."),),
    ),
    FailureCode.ISSUER_UNAVAILABLE: Rule(
        "The card issuer did not respond.",
        FailureCategory.ISSUER,
        0.8,
        ((ActionType.RETRY_PAYMENT, "Issuer outages are usually temporary."),),
    ),
    FailureCode.NETWORK_TIMEOUT: Rule(
        "The request to the payment network timed out.",
        FailureCategory.TECHNICAL,
        0.8,
        ((ActionType.RETRY_PAYMENT, "Timeouts are usually transient."),),
    ),
    FailureCode.FRAUD_SUSPECTED: Rule(
        "The payment was declined on suspicion of fraud.",
        FailureCategory.FRAUD,
        0.75,
        (
            (ActionType.BLOCK_CARD, "Prevent further use of a possibly compromised card."),
            (ActionType.ESCALATE_FRAUD, "Have the fraud team review the activity."),
        ),
    ),
    FailureCode.DUPLICATE_TRANSACTION: Rule(
        "The payment was rejected as a duplicate of an earlier charge.",
        FailureCategory.TECHNICAL,
        0.85,
        (),  # refund decided from history in diagnose()
    ),
    FailureCode.UNKNOWN: Rule(
        "The failure reason is not known.",
        FailureCategory.UNKNOWN,
        0.3,
        (),
    ),
}


def _matching_successful_charges(txn: Transaction, history: list[Transaction]) -> list[Transaction]:
    return [
        other
        for other in history
        if other.id != txn.id
        and other.customer_id == txn.customer_id
        and other.merchant_id == txn.merchant_id
        and other.amount == txn.amount
        and other.currency == txn.currency
        and other.status is PaymentStatus.SUCCEEDED
    ]


def _duplicate_findings(
    txn: Transaction, history: list[Transaction]
) -> tuple[list[str], list[Recommendation]]:
    """A declined duplicate means the customer was NOT charged again.

    - One matching successful charge: the original went through; tell the customer.
    - Two or more: the customer really was charged twice; a refund is warranted.
    - None: the original can't be found; leave it for manual review.
    """
    charges = _matching_successful_charges(txn, history)
    ids = ", ".join(c.id for c in charges)
    if len(charges) >= 2:
        return (
            [f"Customer was charged {len(charges)} times for the same payment: {ids}."],
            [
                Recommendation(
                    action=ActionType.ISSUE_REFUND,
                    rationale=f"Refund the extra charge(s) among {ids}.",
                )
            ],
        )
    if len(charges) == 1:
        return (
            [
                f"Original payment {ids} succeeded; this duplicate was declined, "
                "so the customer was charged only once."
            ],
            [
                Recommendation(
                    action=ActionType.NOTIFY_CUSTOMER,
                    rationale=f"Confirm to the customer that payment {ids} went through.",
                )
            ],
        )
    return (["No matching successful charge found; needs manual review."], [])


def diagnose(
    txn: Transaction,
    history: list[Transaction],
    customer: Customer | None = None,
) -> tuple[FailureDiagnosis, list[Recommendation]]:
    """Diagnose a failed transaction using its failure code and the customer's history."""
    if txn.status is not PaymentStatus.FAILED or txn.failure_code is None:
        raise ValueError(f"transaction {txn.id} is not a failed payment")

    rule = RULES[txn.failure_code]
    confidence = rule.confidence
    evidence = [f"Failure code reported: {txn.failure_code.value}."]
    recommendations = [Recommendation(action=a, rationale=r) for a, r in rule.actions]

    if txn.failure_code is FailureCode.UNKNOWN:
        evidence.append("No rule matches this failure; needs manual review.")

    if txn.failure_code is FailureCode.DUPLICATE_TRANSACTION:
        extra_evidence, extra_recs = _duplicate_findings(txn, history)
        evidence.extend(extra_evidence)
        recommendations.extend(extra_recs)

    if txn.attempt_count >= RETRY_LIMIT:
        evidence.append(f"Retry limit reached ({txn.attempt_count} attempts).")
        recommendations = [r for r in recommendations if r.action is not ActionType.RETRY_PAYMENT]

    failures = [
        t for t in history if t.customer_id == txn.customer_id and t.status is PaymentStatus.FAILED
    ]
    if len(failures) >= REPEATED_FAILURE_THRESHOLD:
        evidence.append(f"Customer has {len(failures)} failed payments in their history.")
        if customer is not None and customer.risk_tier is RiskTier.HIGH:
            evidence.append("Customer is in the high risk tier.")
            confidence = min(1.0, confidence + HIGH_RISK_CONFIDENCE_BOOST)

    diagnosis = FailureDiagnosis(
        code=txn.failure_code,
        cause=rule.cause,
        category=rule.category,
        confidence=round(confidence, 2),
        evidence=evidence,
    )
    return diagnosis, recommendations
