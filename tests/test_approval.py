import pytest

from payment_assistant.domain.approval import InvalidTransition, check_transition
from payment_assistant.domain.models import ActionType, ApprovalStatus, AuditEventType
from payment_assistant.repository import InMemoryRepository, NotFoundError
from payment_assistant.services.actions import approve, execute, propose_action, reject

AGENT = "agent:investigator"
ALICE = "human:alice"
BOB = "human:bob"


def _propose(repo: InMemoryRepository, action: ActionType = ActionType.RETRY_PAYMENT):
    return propose_action(repo, "TXN-0001", action, "test reason", AGENT)


@pytest.mark.parametrize("action", list(ActionType))
def test_every_action_starts_pending(repo: InMemoryRepository, action: ActionType) -> None:
    request = _propose(repo, action)
    assert request.status is ApprovalStatus.PENDING
    assert request.id == "ACT-0001"


def test_propose_unknown_transaction_raises(repo: InMemoryRepository) -> None:
    with pytest.raises(NotFoundError):
        propose_action(repo, "TXN-9999", ActionType.RETRY_PAYMENT, "x", AGENT)


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (ApprovalStatus.PENDING, ApprovalStatus.EXECUTED),
        (ApprovalStatus.REJECTED, ApprovalStatus.APPROVED),
        (ApprovalStatus.REJECTED, ApprovalStatus.EXECUTED),
        (ApprovalStatus.EXECUTED, ApprovalStatus.PENDING),
        (ApprovalStatus.APPROVED, ApprovalStatus.REJECTED),
    ],
)
def test_disallowed_transitions(current: ApprovalStatus, target: ApprovalStatus) -> None:
    with pytest.raises(InvalidTransition):
        check_transition(current, target)


@pytest.mark.parametrize("actor", [AGENT, "system", "human:", "alice"])
def test_non_human_cannot_approve(repo: InMemoryRepository, actor: str) -> None:
    request = _propose(repo)
    with pytest.raises(PermissionError):
        approve(repo, request.id, actor)
    assert repo.get_action_request(request.id).status is ApprovalStatus.PENDING


def test_proposer_cannot_approve_own_request(repo: InMemoryRepository) -> None:
    request = propose_action(repo, "TXN-0001", ActionType.ISSUE_REFUND, "x", ALICE)
    with pytest.raises(PermissionError, match="own request"):
        approve(repo, request.id, ALICE)
    assert approve(repo, request.id, BOB).status is ApprovalStatus.APPROVED


def test_execute_requires_approval(repo: InMemoryRepository) -> None:
    request = _propose(repo)
    with pytest.raises(InvalidTransition):
        execute(repo, request.id, AGENT)


def test_rejected_request_cannot_execute(repo: InMemoryRepository) -> None:
    request = _propose(repo)
    reject(repo, request.id, ALICE, "not needed")
    with pytest.raises(InvalidTransition):
        execute(repo, request.id, ALICE)


def test_full_flow_is_audited_and_execute_is_idempotent(repo: InMemoryRepository) -> None:
    request = _propose(repo)
    approved = approve(repo, request.id, ALICE, "looks right")
    assert approved.decided_by == ALICE

    executed = execute(repo, request.id, "system:executor")
    again = execute(repo, request.id, "system:executor")
    assert executed.status is ApprovalStatus.EXECUTED
    assert again == executed

    events = [e.event for e in repo.list_audit()]
    assert events == [AuditEventType.PROPOSED, AuditEventType.APPROVED, AuditEventType.EXECUTED]
    assert [e.actor for e in repo.list_audit()] == [AGENT, ALICE, "system:executor"]


def test_audit_log_is_a_copy(repo: InMemoryRepository) -> None:
    _propose(repo)
    repo.list_audit().clear()
    assert len(repo.list_audit()) == 1
