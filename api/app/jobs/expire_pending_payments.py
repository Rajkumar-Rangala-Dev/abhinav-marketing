"""Release stock held by online orders that were never paid for.

Run this every few minutes. A customer who opens Razorpay Checkout and walks
away leaves their items decremented from stock, which makes them invisible to
everyone else until the order is cancelled.

    python -m app.jobs.expire_pending_payments
    python -m app.jobs.expire_pending_payments --older-than-minutes 60 --dry-run

Exit code is 0 on success and 1 if the run failed, so a scheduler can alert on it.
"""

from __future__ import annotations

import argparse
import sys

from app.core.db import SessionLocal
from app.core.logging import configure_logging, get_logger
from app.services import payment_service
from app.services.payment_service import PENDING_PAYMENT_TTL_MINUTES

logger = get_logger(__name__)


def run(*, older_than_minutes: int, dry_run: bool = False) -> list[str]:
    """Cancel stale unpaid orders and return the order numbers affected."""
    with SessionLocal() as db:
        expired = payment_service.expire_pending_payments(
            db, older_than_minutes=older_than_minutes
        )

        if dry_run:
            # The service has already mutated the session, so roll back rather
            # than commit. The returned list still shows what would have gone.
            db.rollback()
        else:
            db.commit()

    return expired


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--older-than-minutes",
        type=int,
        default=PENDING_PAYMENT_TTL_MINUTES,
        help=f"how stale an unpaid order must be (default: {PENDING_PAYMENT_TTL_MINUTES})",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="report what would be cancelled without changing anything",
    )
    args = parser.parse_args()

    configure_logging(level="INFO", json_output=True)

    try:
        expired = run(older_than_minutes=args.older_than_minutes, dry_run=args.dry_run)
    except Exception:
        # Log the traceback, then fail loudly so the scheduler records a failure.
        logger.exception("expire_pending_payments_failed")
        return 1

    verb = "would cancel" if args.dry_run else "cancelled"
    if expired:
        print(f"{verb} {len(expired)} stale order(s): {', '.join(expired)}")
    else:
        print("No stale unpaid orders found.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
