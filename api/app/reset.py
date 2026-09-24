"""Clear transactional data, leaving the catalogue and settings intact.

Use this to hand a clean shop to someone: it removes every order, customer,
cart, address, session and log written while testing, but keeps the products,
pack sizes, categories, store settings and admin accounts you want to keep.

    python -m app.reset                 # report what would go, change nothing
    python -m app.reset --yes           # actually delete
    python -m app.reset --yes --reset-stock   # also restore seeded stock levels

Refuses to run against ENVIRONMENT=production unless you also pass
--i-understand-this-is-production, because there is no undo.
"""

from __future__ import annotations

import argparse
import sys

from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import SessionLocal
from app.models import (
    Address,
    AdminAuditLog,
    Cart,
    CartItem,
    Category,
    EmailLog,
    Order,
    OrderItem,
    OrderStatusEvent,
    PasswordResetToken,
    Payment,
    Product,
    ProductVariant,
    RefreshToken,
    User,
    UserRole,
    WebhookEvent,
)

#: Deleted in this order so a row never outlives something that points at it.
#: Most of these cascade anyway; being explicit keeps the intent readable and
#: survives someone changing a cascade rule later.
WIPE_ORDER = [
    OrderStatusEvent,
    Payment,
    OrderItem,
    Order,
    CartItem,
    Cart,
    Address,
    RefreshToken,
    PasswordResetToken,
    EmailLog,
    WebhookEvent,
    AdminAuditLog,
]

#: Never touched. The catalogue and store configuration are the point of the
#: handover, not test litter.
PRESERVED = [Category, Product, ProductVariant]


def counts(db: Session) -> dict[str, int]:
    report: dict[str, int] = {}
    for model in WIPE_ORDER:
        report[model.__name__] = db.scalar(select(func.count()).select_from(model)) or 0
    report["User (customers)"] = (
        db.scalar(
            select(func.count()).select_from(User).where(User.role != UserRole.ADMIN)
        )
        or 0
    )
    report["User (admins, kept)"] = (
        db.scalar(
            select(func.count()).select_from(User).where(User.role == UserRole.ADMIN)
        )
        or 0
    )
    for model in PRESERVED:
        report[f"{model.__name__} (kept)"] = (
            db.scalar(select(func.count()).select_from(model)) or 0
        )
    return report


def wipe(db: Session, *, reset_stock: bool) -> None:
    for model in WIPE_ORDER:
        db.execute(delete(model))

    # Customers go; admins stay so whoever takes over can still sign in.
    db.execute(delete(User).where(User.role != UserRole.ADMIN))

    # Order numbers are derived from the primary key, so without this the first
    # real order would carry on from wherever testing left off — a shop's first
    # ever order reading AM-2026-000007 invites awkward questions.
    #
    # Only the fully emptied tables are reset. `users` keeps its admins, so
    # restarting its sequence would collide with an existing id.
    restarted = []
    for model in WIPE_ORDER:
        table = model.__tablename__
        sequence = db.scalar(
            text("SELECT pg_get_serial_sequence(:table, 'id')").bindparams(table=table)
        )
        if sequence:
            db.execute(text(f"ALTER SEQUENCE {sequence} RESTART WITH 1"))
            restarted.append(table)
    if restarted:
        print(f"  id sequences restarted: {', '.join(restarted)}")

    if reset_stock:
        # Orders held stock while they existed. With them gone, restore the
        # seeded figures so the shop starts from a known position rather than
        # whatever testing left behind.
        #
        # Matched on product name plus pack label, because SKUs are derived at
        # seed time rather than written down in the seed data.
        from app.seed import PRODUCTS  # imported here to keep the CLI import light

        restored = 0
        for product_row in PRODUCTS:
            for variant_row in product_row.get("variants", []):
                qty = variant_row.get("stock")
                if qty is None:
                    continue
                variant = db.scalar(
                    select(ProductVariant)
                    .join(Product)
                    .where(
                        Product.name == product_row["name"],
                        ProductVariant.label == variant_row["label"],
                    )
                )
                if variant is not None:
                    variant.stock_qty = qty
                    restored += 1
        print(f"  stock restored on {restored} variant(s)")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--yes", action="store_true", help="perform the deletion")
    parser.add_argument(
        "--reset-stock",
        action="store_true",
        help="also restore stock quantities to their seeded values",
    )
    parser.add_argument(
        "--i-understand-this-is-production",
        action="store_true",
        help="required to run when ENVIRONMENT=production",
    )
    args = parser.parse_args()

    if settings.environment == "production" and not args.i_understand_this_is_production:
        print(
            "Refusing to run: ENVIRONMENT=production.\n"
            "This deletes every order and customer with no undo. If that is genuinely\n"
            "what you want, re-run with --i-understand-this-is-production."
        )
        return 1

    with SessionLocal() as db:
        before = counts(db)
        print(f"environment: {settings.environment}\n")
        print("current rows:")
        for name, value in before.items():
            print(f"  {name:28} {value}")

        removable = sum(
            value
            for name, value in before.items()
            if "kept" not in name
        )

        if not args.yes:
            print(
                f"\nDry run. {removable} row(s) would be deleted."
                "\nRe-run with --yes to delete them."
            )
            return 0

        if removable == 0 and not args.reset_stock:
            print("\nNothing to delete; already clean.")
            return 0

        print("\ndeleting...")
        wipe(db, reset_stock=args.reset_stock)
        db.commit()

        after = counts(db)
        print("\nremaining rows:")
        for name, value in after.items():
            print(f"  {name:28} {value}")

        leftover = sum(v for k, v in after.items() if "kept" not in k)
        if leftover:
            print(f"\nWARNING: {leftover} transactional row(s) still present.")
            return 1

        print("\nDone. Catalogue, settings and admin accounts untouched.")
        return 0


if __name__ == "__main__":
    sys.exit(main())
