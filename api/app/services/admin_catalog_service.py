"""Catalog management for the admin console.

Two rules shape this module:

* Nothing that an order references is ever hard deleted. A product or variant is
  deactivated instead, so order history keeps making sense years later.
* Every mutation writes an audit entry, because "who changed this price?" is a
  question that will be asked.
"""

from __future__ import annotations

from typing import Any

from slugify import slugify
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.errors import ConflictError, NotFoundError, ValidationError
from app.core.logging import get_logger
from app.models import Category, OrderItem, Product, ProductVariant, User
from app.schemas.admin import (
    BulkPriceChange,
    CategoryUpdate,
    CategoryWrite,
    ProductUpdate,
    ProductWrite,
    StockAdjustment,
    VariantUpdate,
    VariantWrite,
)
from app.services import audit_service

logger = get_logger(__name__)

PRODUCT_AUDIT_FIELDS = [
    "name", "slug", "category_id", "short_description", "description", "image_url",
    "brand", "origin", "is_active", "is_featured", "sort_order",
]
VARIANT_AUDIT_FIELDS = [
    "label", "sku", "unit", "unit_value", "price_paise", "mrp_paise", "stock_qty",
    "low_stock_threshold", "max_order_qty", "image_url", "is_active", "sort_order",
]
CATEGORY_AUDIT_FIELDS = ["name", "slug", "description", "image_url", "sort_order", "is_active"]


# --- Helpers ---------------------------------------------------------------


def _unique_slug(db: Session, model, base: str, *, exclude_id: int | None = None) -> str:
    """A URL-safe slug that no other row is using."""
    candidate = slugify(base)[:170] or "item"
    suffix = 1

    while True:
        stmt = select(model.id).where(model.slug == candidate)
        if exclude_id is not None:
            stmt = stmt.where(model.id != exclude_id)
        if db.scalar(stmt) is None:
            return candidate
        suffix += 1
        candidate = f"{slugify(base)[:170]}-{suffix}"


def _unique_sku(db: Session, base: str, *, exclude_id: int | None = None) -> str:
    candidate = slugify(base).upper()[:60] or "SKU"
    suffix = 1

    while True:
        stmt = select(ProductVariant.id).where(ProductVariant.sku == candidate)
        if exclude_id is not None:
            stmt = stmt.where(ProductVariant.id != exclude_id)
        if db.scalar(stmt) is None:
            return candidate
        suffix += 1
        candidate = f"{slugify(base).upper()[:56]}-{suffix}"


def _variant_is_referenced(db: Session, variant_id: int) -> bool:
    return (
        db.scalar(select(OrderItem.id).where(OrderItem.variant_id == variant_id).limit(1))
        is not None
    )


# --- Categories ------------------------------------------------------------


def list_categories(db: Session, *, include_inactive: bool = True) -> list[tuple[Category, int]]:
    counts = (
        select(Product.category_id, func.count(Product.id).label("product_count"))
        .group_by(Product.category_id)
        .subquery()
    )
    stmt = (
        select(Category, func.coalesce(counts.c.product_count, 0))
        .outerjoin(counts, counts.c.category_id == Category.id)
        .order_by(Category.sort_order, Category.name)
    )
    if not include_inactive:
        stmt = stmt.where(Category.is_active.is_(True))

    return [tuple(row) for row in db.execute(stmt).all()]  # (Category, product_count)


def get_category(db: Session, category_id: int) -> Category:
    category = db.get(Category, category_id)
    if category is None:
        raise NotFoundError("That category does not exist.", code="category_not_found")
    return category


def create_category(
    db: Session, actor: User, payload: CategoryWrite, *, ip: str | None = None
) -> Category:
    category = Category(
        name=payload.name.strip(),
        slug=_unique_slug(db, Category, payload.slug or payload.name),
        description=payload.description,
        image_url=payload.image_url,
        sort_order=payload.sort_order,
        is_active=payload.is_active,
    )
    db.add(category)
    db.flush()

    audit_service.record(
        db,
        actor,
        action="category.create",
        entity_type="category",
        entity_id=category.id,
        summary=f"Created category {category.name}",
        after=audit_service.snapshot(category, CATEGORY_AUDIT_FIELDS),
        ip_address=ip,
    )
    return category


def update_category(
    db: Session, actor: User, category_id: int, payload: CategoryUpdate, *, ip: str | None = None
) -> Category:
    category = get_category(db, category_id)
    before = audit_service.snapshot(category, CATEGORY_AUDIT_FIELDS)

    changes = payload.model_dump(exclude_unset=True)
    if "slug" in changes and changes["slug"]:
        changes["slug"] = _unique_slug(db, Category, changes["slug"], exclude_id=category.id)
    if "name" in changes and changes["name"]:
        changes["name"] = changes["name"].strip()

    for field, value in changes.items():
        setattr(category, field, value)
    db.flush()

    after = audit_service.snapshot(category, CATEGORY_AUDIT_FIELDS)
    audit_service.record(
        db,
        actor,
        action="category.update",
        entity_type="category",
        entity_id=category.id,
        summary=f"Updated category {category.name}",
        before=before,
        after=after,
        ip_address=ip,
    )
    return category


def category_product_count(db: Session, category_id: int) -> int:
    """How many products sit in a category, listed or not.

    Unlisted products count. They still reference the category, and the FK
    forbids removing a referenced row, so treating a hidden product as absent
    would offer the admin an action the database then refuses.
    """
    return (
        db.scalar(select(func.count(Product.id)).where(Product.category_id == category_id)) or 0
    )


def delete_category(db: Session, actor: User, category_id: int, *, ip: str | None = None) -> None:
    """Deactivate a category. Refuses while it still holds products."""
    category = get_category(db, category_id)

    product_count = category_product_count(db, category.id)
    if product_count:
        raise ConflictError(
            f"{category.name} still has {product_count} product(s). Move or remove them first.",
            code="category_not_empty",
        )

    before = audit_service.snapshot(category, CATEGORY_AUDIT_FIELDS)
    category.is_active = False
    db.flush()

    audit_service.record(
        db,
        actor,
        action="category.deactivate",
        entity_type="category",
        entity_id=category.id,
        summary=f"Deactivated category {category.name}",
        before=before,
        after=audit_service.snapshot(category, CATEGORY_AUDIT_FIELDS),
        ip_address=ip,
    )


# --- Products --------------------------------------------------------------


def list_products(
    db: Session,
    *,
    q: str | None = None,
    category_id: int | None = None,
    is_active: bool | None = None,
    low_stock_only: bool = False,
    page: int = 1,
    page_size: int = 25,
) -> tuple[list[Product], int]:
    """Products for the admin list, including inactive ones."""
    stmt = select(Product).join(Category, Category.id == Product.category_id)

    if q and q.strip():
        term = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Product.name.ilike(term),
                Product.slug.ilike(term),
                Product.brand.ilike(term),
                Product.variants.any(ProductVariant.sku.ilike(term)),
            )
        )
    if category_id is not None:
        stmt = stmt.where(Product.category_id == category_id)
    if is_active is not None:
        stmt = stmt.where(Product.is_active.is_(is_active))
    if low_stock_only:
        stmt = stmt.where(
            Product.variants.any(
                ProductVariant.is_active.is_(True)
                & (ProductVariant.stock_qty <= ProductVariant.low_stock_threshold)
            )
        )

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0

    products = db.scalars(
        stmt.options(selectinload(Product.variants), selectinload(Product.category))
        .order_by(Product.sort_order, Product.name)
        .offset((max(page, 1) - 1) * page_size)
        .limit(page_size)
    ).unique().all()

    return list(products), total


def get_product(db: Session, product_id: int) -> Product:
    # populate_existing is essential: without it SQLAlchemy hands back the
    # instance already in the identity map, keeping its stale `variants`
    # collection, so a pack size just added would be missing from the response.
    product = db.scalar(
        select(Product)
        .options(selectinload(Product.variants), selectinload(Product.category))
        .where(Product.id == product_id)
        .execution_options(populate_existing=True)
    )
    if product is None:
        raise NotFoundError("That product does not exist.", code="product_not_found")
    return product


def create_product(
    db: Session, actor: User, payload: ProductWrite, *, ip: str | None = None
) -> Product:
    if db.get(Category, payload.category_id) is None:
        raise ValidationError("Choose a valid category.", code="invalid_category")

    product = Product(
        name=payload.name.strip(),
        slug=_unique_slug(db, Product, payload.slug or payload.name),
        category_id=payload.category_id,
        short_description=payload.short_description,
        description=payload.description,
        image_url=payload.image_url,
        brand=payload.brand,
        origin=payload.origin,
        is_active=payload.is_active,
        is_featured=payload.is_featured,
        sort_order=payload.sort_order,
    )
    db.add(product)
    db.flush()

    for index, variant_payload in enumerate(payload.variants):
        _create_variant(db, product, variant_payload, default_sort=index * 10)

    db.flush()

    audit_service.record(
        db,
        actor,
        action="product.create",
        entity_type="product",
        entity_id=product.id,
        summary=f"Created {product.name} with {len(payload.variants)} pack size(s)",
        after=audit_service.snapshot(product, PRODUCT_AUDIT_FIELDS),
        ip_address=ip,
    )
    return get_product(db, product.id)


def _create_variant(
    db: Session, product: Product, payload: VariantWrite, *, default_sort: int = 0
) -> ProductVariant:
    variant = ProductVariant(
        product_id=product.id,
        label=payload.label.strip(),
        sku=_unique_sku(db, payload.sku or f"{product.name}-{payload.label}"),
        unit=payload.unit,
        unit_value=payload.unit_value,
        price_paise=payload.price_paise,
        mrp_paise=payload.mrp_paise,
        stock_qty=payload.stock_qty,
        low_stock_threshold=payload.low_stock_threshold,
        max_order_qty=payload.max_order_qty,
        image_url=payload.image_url or product.image_url,
        is_active=payload.is_active,
        sort_order=payload.sort_order or default_sort,
    )
    db.add(variant)
    db.flush()
    return variant


def update_product(
    db: Session, actor: User, product_id: int, payload: ProductUpdate, *, ip: str | None = None
) -> Product:
    """Update a product and upsert its variants.

    A variant carrying an `id` is updated; one without is created. Variants left
    out of the payload are untouched, so a partial save cannot wipe pack sizes.
    """
    product = get_product(db, product_id)
    before = audit_service.snapshot(product, PRODUCT_AUDIT_FIELDS)

    changes = payload.model_dump(exclude_unset=True, exclude={"variants"})
    if "category_id" in changes and db.get(Category, changes["category_id"]) is None:
        raise ValidationError("Choose a valid category.", code="invalid_category")
    if "slug" in changes and changes["slug"]:
        changes["slug"] = _unique_slug(db, Product, changes["slug"], exclude_id=product.id)
    if "name" in changes and changes["name"]:
        changes["name"] = changes["name"].strip()

    for field, value in changes.items():
        setattr(product, field, value)
    db.flush()

    variant_changes: list[dict[str, Any]] = []
    if payload.variants is not None:
        for variant_payload in payload.variants:
            variant_changes.append(_upsert_variant(db, product, variant_payload))

    db.flush()

    after = audit_service.snapshot(product, PRODUCT_AUDIT_FIELDS)
    audit_service.record(
        db,
        actor,
        action="product.update",
        entity_type="product",
        entity_id=product.id,
        summary=f"Updated {product.name}",
        before={"product": before, "variants": []},
        after={"product": after, "variants": variant_changes},
        ip_address=ip,
    )
    return get_product(db, product.id)


def _upsert_variant(db: Session, product: Product, payload: VariantUpdate) -> dict[str, Any]:
    if payload.id is None:
        required = ("label", "unit", "unit_value", "price_paise")
        missing = [field for field in required if getattr(payload, field) is None]
        if missing:
            raise ValidationError(
                "A new pack size needs a label, unit, size and price.",
                code="incomplete_variant",
                details={"missing": missing},
            )
        created = _create_variant(
            db,
            product,
            VariantWrite(
                label=payload.label,           # type: ignore[arg-type]
                sku=payload.sku,
                unit=payload.unit,             # type: ignore[arg-type]
                unit_value=payload.unit_value,  # type: ignore[arg-type]
                price_paise=payload.price_paise,  # type: ignore[arg-type]
                mrp_paise=payload.mrp_paise,
                stock_qty=payload.stock_qty or 0,
                low_stock_threshold=payload.low_stock_threshold or 5,
                max_order_qty=payload.max_order_qty or 20,
                image_url=payload.image_url,
                is_active=True if payload.is_active is None else payload.is_active,
                sort_order=payload.sort_order or 0,
            ),
        )
        return {"variant_id": created.id, "action": "created", "sku": created.sku}

    variant = db.get(ProductVariant, payload.id)
    if variant is None or variant.product_id != product.id:
        raise NotFoundError("That pack size does not exist.", code="variant_not_found")

    before = audit_service.snapshot(variant, VARIANT_AUDIT_FIELDS)
    changes = payload.model_dump(exclude_unset=True, exclude={"id"})

    if "sku" in changes and changes["sku"]:
        changes["sku"] = _unique_sku(db, changes["sku"], exclude_id=variant.id)
    if "label" in changes and changes["label"]:
        changes["label"] = changes["label"].strip()

    for field, value in changes.items():
        setattr(variant, field, value)

    # The database enforces this too; catching it here gives a better message.
    if variant.mrp_paise is not None and variant.mrp_paise < variant.price_paise:
        raise ValidationError(
            f"MRP for {variant.label} cannot be lower than its selling price.",
            code="mrp_below_price",
        )

    db.flush()
    after = audit_service.snapshot(variant, VARIANT_AUDIT_FIELDS)
    return {
        "variant_id": variant.id,
        "action": "updated",
        "sku": variant.sku,
        "changed": audit_service.diff(before, after),
    }


def set_product_active(
    db: Session, actor: User, product_id: int, *, active: bool, ip: str | None = None
) -> Product:
    """Show or hide a product. Never deletes, so order history stays intact."""
    product = get_product(db, product_id)
    before = audit_service.snapshot(product, PRODUCT_AUDIT_FIELDS)

    product.is_active = active
    db.flush()

    audit_service.record(
        db,
        actor,
        action="product.activate" if active else "product.deactivate",
        entity_type="product",
        entity_id=product.id,
        summary=f"{'Listed' if active else 'Unlisted'} {product.name}",
        before=before,
        after=audit_service.snapshot(product, PRODUCT_AUDIT_FIELDS),
        ip_address=ip,
    )
    return product


def delete_variant(
    db: Session, actor: User, product_id: int, variant_id: int, *, ip: str | None = None
) -> str:
    """Remove a pack size, or deactivate it when past orders reference it.

    Returns "deleted" or "deactivated" so the UI can word the confirmation.
    """
    product = get_product(db, product_id)
    variant = db.get(ProductVariant, variant_id)
    if variant is None or variant.product_id != product.id:
        raise NotFoundError("That pack size does not exist.", code="variant_not_found")

    active_siblings = [v for v in product.variants if v.is_active and v.id != variant.id]
    if variant.is_active and not active_siblings:
        raise ConflictError(
            "A product needs at least one active pack size. Unlist the product instead.",
            code="last_active_variant",
        )

    before = audit_service.snapshot(variant, VARIANT_AUDIT_FIELDS)

    if _variant_is_referenced(db, variant.id):
        variant.is_active = False
        outcome = "deactivated"
    else:
        db.delete(variant)
        outcome = "deleted"

    db.flush()
    audit_service.record(
        db,
        actor,
        action=f"variant.{outcome}",
        entity_type="variant",
        entity_id=variant_id,
        summary=f"{outcome.capitalize()} {product.name} ({before['label']})",
        before=before,
        ip_address=ip,
    )
    return outcome


# --- Stock and prices ------------------------------------------------------


def adjust_stock(
    db: Session, actor: User, adjustments: list[StockAdjustment], *, ip: str | None = None
) -> list[ProductVariant]:
    """Apply stock changes under a row lock, so a concurrent order cannot be lost."""
    ids = sorted({adjustment.variant_id for adjustment in adjustments})
    variants = {
        variant.id: variant
        for variant in db.scalars(
            select(ProductVariant)
            .where(ProductVariant.id.in_(ids))
            .order_by(ProductVariant.id)
            .with_for_update()
        ).all()
    }

    missing = [variant_id for variant_id in ids if variant_id not in variants]
    if missing:
        raise NotFoundError(
            "One of those pack sizes does not exist.",
            code="variant_not_found",
            details={"variant_ids": missing},
        )

    updated: list[ProductVariant] = []
    for adjustment in adjustments:
        variant = variants[adjustment.variant_id]
        before_qty = variant.stock_qty

        if adjustment.set_to is not None:
            variant.stock_qty = adjustment.set_to
        else:
            new_qty = before_qty + (adjustment.delta or 0)
            if new_qty < 0:
                raise ValidationError(
                    f"{variant.sku} only has {before_qty} in stock, so it cannot go down by "
                    f"{abs(adjustment.delta or 0)}.",
                    code="stock_would_go_negative",
                    details={"variant_id": variant.id, "stock_qty": before_qty},
                )
            variant.stock_qty = new_qty

        audit_service.record(
            db,
            actor,
            action="variant.stock",
            entity_type="variant",
            entity_id=variant.id,
            summary=f"{variant.sku} stock {before_qty} to {variant.stock_qty}",
            before={"stock_qty": before_qty},
            after={"stock_qty": variant.stock_qty, "note": adjustment.note},
            ip_address=ip,
        )
        updated.append(variant)

    db.flush()
    return updated


def bulk_update_prices(
    db: Session, actor: User, changes: list[BulkPriceChange], *, ip: str | None = None
) -> list[ProductVariant]:
    updated: list[ProductVariant] = []

    for change in changes:
        variant = db.get(ProductVariant, change.variant_id)
        if variant is None:
            raise NotFoundError(
                "One of those pack sizes does not exist.", code="variant_not_found"
            )

        mrp = change.mrp_paise if change.mrp_paise is not None else variant.mrp_paise
        if mrp is not None and mrp < change.price_paise:
            raise ValidationError(
                f"MRP for {variant.sku} cannot be lower than its selling price.",
                code="mrp_below_price",
                details={"variant_id": variant.id},
            )

        before = {"price_paise": variant.price_paise, "mrp_paise": variant.mrp_paise}
        variant.price_paise = change.price_paise
        variant.mrp_paise = mrp

        audit_service.record(
            db,
            actor,
            action="variant.price",
            entity_type="variant",
            entity_id=variant.id,
            summary=f"{variant.sku} price {before['price_paise']} to {variant.price_paise}",
            before=before,
            after={"price_paise": variant.price_paise, "mrp_paise": variant.mrp_paise},
            ip_address=ip,
        )
        updated.append(variant)

    db.flush()
    return updated


def low_stock_variants(db: Session, *, include_out_of_stock: bool = True) -> list[ProductVariant]:
    """Everything at or below its low-stock threshold, scarcest first."""
    stmt = (
        select(ProductVariant)
        .join(Product, Product.id == ProductVariant.product_id)
        .options(selectinload(ProductVariant.product))
        .where(
            ProductVariant.is_active.is_(True),
            Product.is_active.is_(True),
            ProductVariant.stock_qty <= ProductVariant.low_stock_threshold,
        )
        .order_by(ProductVariant.stock_qty, Product.name)
    )
    if not include_out_of_stock:
        stmt = stmt.where(ProductVariant.stock_qty > 0)

    return list(db.scalars(stmt).unique().all())
