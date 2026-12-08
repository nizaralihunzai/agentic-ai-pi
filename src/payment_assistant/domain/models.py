"""Core domain models. All models are immutable; update with ``model_copy(update=...)``."""

import re
from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

MASKED_CARD_PATTERN = re.compile(r"^\*{4} \d{4}$")
SYNTHETIC_EMAIL_DOMAIN = "@example.com"


class PaymentStatus(StrEnum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    PENDING = "pending"
    REVERSED = "reversed"


class FailureCode(StrEnum):
    INSUFFICIENT_FUNDS = "insufficient_funds"
    CARD_EXPIRED = "card_expired"
    INVALID_CVV = "invalid_cvv"
    FRAUD_SUSPECTED = "fraud_suspected"
    LIMIT_EXCEEDED = "limit_exceeded"
    ISSUER_UNAVAILABLE = "issuer_unavailable"
    NETWORK_TIMEOUT = "network_timeout"
    DUPLICATE_TRANSACTION = "duplicate_transaction"
    UNKNOWN = "unknown"


class PaymentMethod(StrEnum):
    CARD = "card"
    BANK_TRANSFER = "bank_transfer"
    WALLET = "wallet"


class FailureCategory(StrEnum):
    CUSTOMER = "customer"
    ISSUER = "issuer"
    TECHNICAL = "technical"
    FRAUD = "fraud"
    UNKNOWN = "unknown"


class RiskTier(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class ActionType(StrEnum):
    """Every action changes state, so every action requires human approval."""

    RETRY_PAYMENT = "retry_payment"
    ISSUE_REFUND = "issue_refund"
    BLOCK_CARD = "block_card"
    NOTIFY_CUSTOMER = "notify_customer"
    ESCALATE_FRAUD = "escalate_fraud"


class ApprovalStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXECUTED = "executed"


class AuditEventType(StrEnum):
    PROPOSED = "proposed"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXECUTED = "executed"


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Customer(_Frozen):
    id: str
    name: str
    email: str
    country: str = Field(min_length=2, max_length=2)
    risk_tier: RiskTier

    @field_validator("email")
    @classmethod
    def _synthetic_email_only(cls, value: str) -> str:
        if not value.endswith(SYNTHETIC_EMAIL_DOMAIN):
            raise ValueError(f"email must use the synthetic domain {SYNTHETIC_EMAIL_DOMAIN}")
        return value


class Transaction(_Frozen):
    id: str
    customer_id: str
    amount: Decimal = Field(gt=0, decimal_places=2)
    currency: str = Field(min_length=3, max_length=3)
    method: PaymentMethod
    status: PaymentStatus
    failure_code: FailureCode | None = None
    merchant_id: str
    created_at: datetime
    attempt_count: int = Field(default=1, ge=1)
    masked_card: str | None = None

    @field_validator("masked_card")
    @classmethod
    def _masked_card_only(cls, value: str | None) -> str | None:
        if value is not None and not MASKED_CARD_PATTERN.match(value):
            raise ValueError(
                "masked_card must look like '**** 1234'; full card numbers are forbidden"
            )
        return value

    @model_validator(mode="after")
    def _failure_code_matches_status(self) -> "Transaction":
        if self.status is PaymentStatus.FAILED and self.failure_code is None:
            raise ValueError("a failed transaction must have a failure_code")
        if self.status is not PaymentStatus.FAILED and self.failure_code is not None:
            raise ValueError("only failed transactions may have a failure_code")
        return self


class FailureDiagnosis(_Frozen):
    code: FailureCode
    cause: str
    category: FailureCategory
    confidence: float = Field(ge=0, le=1)
    evidence: list[str]


class Recommendation(_Frozen):
    action: ActionType
    rationale: str


class InvestigationReport(_Frozen):
    transaction: Transaction
    diagnosis: FailureDiagnosis
    recommendations: list[Recommendation]
    related_transactions: list[Transaction]
    source: str = "rules"


class ActionRequest(_Frozen):
    id: str
    transaction_id: str
    action: ActionType
    reason: str
    status: ApprovalStatus = ApprovalStatus.PENDING
    requested_by: str
    created_at: datetime
    decided_by: str | None = None
    decided_at: datetime | None = None
    executed_at: datetime | None = None


class AuditEvent(_Frozen):
    timestamp: datetime
    actor: str
    event: AuditEventType
    action_request_id: str
    detail: str = ""
