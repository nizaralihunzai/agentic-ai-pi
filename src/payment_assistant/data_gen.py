"""Deterministic synthetic payment data. Never contains real people, emails or card numbers.

Run ``python -m payment_assistant.data_gen`` to (re)write ``data/synthetic_payments.json``.
"""

import argparse
import json
import random
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from payment_assistant.domain.models import (
    Customer,
    FailureCode,
    PaymentMethod,
    PaymentStatus,
    RiskTier,
    Transaction,
)

DEFAULT_SEED = 42
DEFAULT_DATA_PATH = Path(__file__).resolve().parents[2] / "data" / "synthetic_payments.json"

_FIRST_NAMES = ["Ava", "Ben", "Chen", "Dana", "Eli", "Fatima", "Gus", "Hana", "Ivan", "Jade"]
_LAST_NAMES = ["Archer", "Brook", "Cole", "Dune", "Ellis", "Frost", "Grove", "Hale"]
_COUNTRIES = ["GB", "US", "DE", "FR", "PK", "AE", "IN", "NL"]
_CURRENCIES = {"GB": "GBP", "US": "USD", "PK": "PKR", "AE": "AED", "IN": "INR"}
_MERCHANTS = [f"MRC-{i:03d}" for i in range(1, 11)]
_BASE_TIME = datetime(2026, 11, 1, tzinfo=UTC)
_N_CUSTOMERS = 8
_N_RANDOM_TRANSACTIONS = 26


def _customers(rng: random.Random) -> list[Customer]:
    customers = []
    for i in range(1, _N_CUSTOMERS + 1):
        first, last = rng.choice(_FIRST_NAMES), rng.choice(_LAST_NAMES)
        customers.append(
            Customer(
                id=f"CUS-{i:03d}",
                name=f"{first} {last}",
                email=f"{first.lower()}.{last.lower()}{i}@example.com",
                country=rng.choice(_COUNTRIES),
                # CUS-001 is always high risk so the repeated-failure scenario is guaranteed.
                risk_tier=RiskTier.HIGH if i == 1 else rng.choice([RiskTier.LOW, RiskTier.MEDIUM]),
            )
        )
    return customers


def generate(seed: int = DEFAULT_SEED) -> dict[str, Any]:
    """Return customers and transactions as JSON-ready dicts. Same seed, same output."""
    rng = random.Random(seed)
    customers = _customers(rng)
    card_last4 = {c.id: f"{rng.randint(0, 9999):04d}" for c in customers}
    drafts: list[dict[str, Any]] = []

    def add(
        customer: Customer,
        status: PaymentStatus,
        code: FailureCode | None = None,
        *,
        amount: Decimal | None = None,
        merchant: str | None = None,
        attempts: int = 1,
        at: datetime | None = None,
    ) -> dict[str, Any]:
        method = rng.choices(list(PaymentMethod), weights=[8, 1, 1])[0]
        draft = {
            "customer_id": customer.id,
            "amount": amount or Decimal(rng.randint(500, 50_000)).scaleb(-2),
            "currency": _CURRENCIES.get(customer.country, "EUR"),
            "method": method,
            "status": status,
            "failure_code": code,
            "merchant_id": merchant or rng.choice(_MERCHANTS),
            "created_at": at or _BASE_TIME + timedelta(minutes=rng.randint(0, 30 * 24 * 60)),
            "attempt_count": attempts,
            "masked_card": f"**** {card_last4[customer.id]}"
            if method is PaymentMethod.CARD
            else None,
        }
        drafts.append(draft)
        return draft

    # Scenario 1: every failure code appears at least once.
    for code in FailureCode:
        add(rng.choice(customers[1:]), PaymentStatus.FAILED, code)

    # Scenario 2: a duplicate that follows a matching successful charge (refund candidate).
    original = add(customers[1], PaymentStatus.SUCCEEDED)
    add(
        customers[1],
        PaymentStatus.FAILED,
        FailureCode.DUPLICATE_TRANSACTION,
        amount=original["amount"],
        merchant=original["merchant_id"],
        at=original["created_at"] + timedelta(minutes=2),
    )

    # Scenario 3: a retryable failure that has already hit the retry limit.
    add(customers[2], PaymentStatus.FAILED, FailureCode.INSUFFICIENT_FUNDS, attempts=3)

    # Scenario 4: a high-risk customer with repeated failures.
    for code in (
        FailureCode.FRAUD_SUSPECTED,
        FailureCode.FRAUD_SUSPECTED,
        FailureCode.LIMIT_EXCEEDED,
    ):
        add(customers[0], PaymentStatus.FAILED, code)

    # Background traffic: mostly successful payments.
    for _ in range(_N_RANDOM_TRANSACTIONS):
        status = rng.choices(list(PaymentStatus), weights=[70, 20, 5, 5])[0]
        code = rng.choice(list(FailureCode)) if status is PaymentStatus.FAILED else None
        add(rng.choice(customers), status, code)

    drafts.sort(key=lambda d: d["created_at"])
    transactions = [Transaction(id=f"TXN-{i:04d}", **d) for i, d in enumerate(drafts, start=1)]
    return {
        "seed": seed,
        "customers": [c.model_dump(mode="json") for c in customers],
        "transactions": [t.model_dump(mode="json") for t in transactions],
    }


def to_json(data: dict[str, Any]) -> str:
    return json.dumps(data, indent=2) + "\n"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Write synthetic payment data to JSON.")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--out", type=Path, default=DEFAULT_DATA_PATH)
    args = parser.parse_args(argv)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(to_json(generate(args.seed)), encoding="utf-8", newline="\n")
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
