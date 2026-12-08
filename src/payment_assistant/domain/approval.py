"""Approval state machine and actor rules (pure functions, no I/O)."""

from payment_assistant.domain.models import ApprovalStatus

HUMAN_PREFIX = "human:"

ALLOWED_TRANSITIONS: dict[ApprovalStatus, frozenset[ApprovalStatus]] = {
    ApprovalStatus.PENDING: frozenset({ApprovalStatus.APPROVED, ApprovalStatus.REJECTED}),
    ApprovalStatus.APPROVED: frozenset({ApprovalStatus.EXECUTED}),
    ApprovalStatus.REJECTED: frozenset(),
    ApprovalStatus.EXECUTED: frozenset(),
}


class InvalidTransition(Exception):
    """Raised when an action request is moved to a status it cannot reach."""


def check_transition(current: ApprovalStatus, target: ApprovalStatus) -> None:
    if target not in ALLOWED_TRANSITIONS[current]:
        raise InvalidTransition(f"cannot move from {current.value} to {target.value}")


def is_human(actor: str) -> bool:
    return actor.startswith(HUMAN_PREFIX) and len(actor) > len(HUMAN_PREFIX)


def check_can_decide(actor: str, requested_by: str) -> None:
    """Only a human, other than the proposer, may approve or reject."""
    if not is_human(actor):
        raise PermissionError(f"only a human may approve or reject actions, not {actor!r}")
    if actor == requested_by:
        raise PermissionError("the proposer cannot decide on their own request")
