"""Action workflow: propose -> human approve/reject -> execute. Every step is audited.

Every action changes state, so every action goes through approval. Execution is
mocked: it only records the outcome. Nothing reaches a real payment provider.
"""

from collections.abc import Callable
from datetime import UTC, datetime

from payment_assistant.domain.approval import check_can_decide, check_transition
from payment_assistant.domain.models import (
    ActionRequest,
    ActionType,
    ApprovalStatus,
    AuditEvent,
    AuditEventType,
)
from payment_assistant.repository import PaymentRepository

Clock = Callable[[], datetime]


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _audit(
    repo: PaymentRepository,
    request: ActionRequest,
    actor: str,
    event: AuditEventType,
    at: datetime,
    detail: str = "",
) -> None:
    repo.append_audit(
        AuditEvent(
            timestamp=at,
            actor=actor,
            event=event,
            action_request_id=request.id,
            detail=detail,
        )
    )


def propose_action(
    repo: PaymentRepository,
    txn_id: str,
    action: ActionType,
    reason: str,
    actor: str,
    clock: Clock = _utc_now,
) -> ActionRequest:
    """Create a PENDING request. Anyone, including an agent, may propose."""
    repo.get_transaction(txn_id)  # raises NotFoundError for unknown transactions
    now = clock()
    request = ActionRequest(
        id=repo.next_action_request_id(),
        transaction_id=txn_id,
        action=action,
        reason=reason,
        requested_by=actor,
        created_at=now,
    )
    repo.save_action_request(request)
    _audit(repo, request, actor, AuditEventType.PROPOSED, now, f"{action.value}: {reason}")
    return request


def _decide(
    repo: PaymentRepository,
    request_id: str,
    actor: str,
    target: ApprovalStatus,
    event: AuditEventType,
    note: str,
    clock: Clock,
) -> ActionRequest:
    request = repo.get_action_request(request_id)
    check_can_decide(actor, request.requested_by)
    check_transition(request.status, target)
    now = clock()
    updated = request.model_copy(update={"status": target, "decided_by": actor, "decided_at": now})
    repo.save_action_request(updated)
    _audit(repo, updated, actor, event, now, note)
    return updated


def approve(
    repo: PaymentRepository,
    request_id: str,
    actor: str,
    note: str = "",
    clock: Clock = _utc_now,
) -> ActionRequest:
    return _decide(
        repo, request_id, actor, ApprovalStatus.APPROVED, AuditEventType.APPROVED, note, clock
    )


def reject(
    repo: PaymentRepository,
    request_id: str,
    actor: str,
    note: str = "",
    clock: Clock = _utc_now,
) -> ActionRequest:
    return _decide(
        repo, request_id, actor, ApprovalStatus.REJECTED, AuditEventType.REJECTED, note, clock
    )


def execute(
    repo: PaymentRepository,
    request_id: str,
    actor: str,
    clock: Clock = _utc_now,
) -> ActionRequest:
    """Run an APPROVED action (mocked). Idempotent: an EXECUTED request is returned unchanged."""
    request = repo.get_action_request(request_id)
    if request.status is ApprovalStatus.EXECUTED:
        return request
    check_transition(request.status, ApprovalStatus.EXECUTED)
    now = clock()
    updated = request.model_copy(update={"status": ApprovalStatus.EXECUTED, "executed_at": now})
    repo.save_action_request(updated)
    _audit(repo, updated, actor, AuditEventType.EXECUTED, now, "mock execution")
    return updated
