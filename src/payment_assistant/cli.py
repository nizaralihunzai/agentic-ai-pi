"""Command-line demo: list failed payments and investigate one (read-only).

python -m payment_assistant.cli list-failed
python -m payment_assistant.cli investigate TXN-0007
"""

import argparse
import sys
from pathlib import Path

from payment_assistant.data_gen import DEFAULT_DATA_PATH
from payment_assistant.domain.models import InvestigationReport, PaymentStatus
from payment_assistant.repository import InMemoryRepository, NotFoundError
from payment_assistant.services.investigation import NotAFailedPaymentError, investigate


def _list_failed(repo: InMemoryRepository) -> None:
    print(f"{'ID':<10} {'CUSTOMER':<9} {'AMOUNT':>10} {'CUR':<4} {'CODE':<22} ATTEMPTS")
    for t in sorted(repo.list_transactions(status=PaymentStatus.FAILED), key=lambda t: t.id):
        code = t.failure_code.value if t.failure_code else "-"
        print(
            f"{t.id:<10} {t.customer_id:<9} {t.amount:>10} {t.currency:<4} {code:<22} "
            f"{t.attempt_count}"
        )


def _print_report(report: InvestigationReport) -> None:
    t, d = report.transaction, report.diagnosis
    print(f"Transaction {t.id}  ({t.amount} {t.currency}, customer {t.customer_id})")
    print(f"Cause:      {d.cause}")
    print(f"Category:   {d.category.value}   Confidence: {d.confidence:.0%}")
    print("Evidence:")
    for line in d.evidence:
        print(f"  - {line}")
    print("Recommended actions (each requires human approval before it runs):")
    if not report.recommendations:
        print("  - none; refer for manual review")
    for r in report.recommendations:
        print(f"  - {r.action.value}: {r.rationale}")
    print(f"Related transactions for this customer: {len(report.related_transactions)}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Payment investigation assistant (synthetic data)."
    )
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA_PATH)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list-failed", help="List failed transactions")
    inv = sub.add_parser("investigate", help="Investigate a failed transaction")
    inv.add_argument("txn_id")
    args = parser.parse_args(argv)

    repo = InMemoryRepository.from_json(args.data)
    if args.command == "list-failed":
        _list_failed(repo)
        return 0
    try:
        _print_report(investigate(repo, args.txn_id))
    except (NotFoundError, NotAFailedPaymentError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
