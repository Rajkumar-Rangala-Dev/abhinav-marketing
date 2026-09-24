"""Read-side catalog queries for the storefront.

Only active products with at least one active variant are ever returned. Price
aggregates come from a single grouped subquery rather than loading every
variant, so a product grid is one round trip regardless of page size.
"""

from __future__ import annotations

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.errors import NotFoundError
from app.models import Category, Product, ProductVariant
from app.schemas.catalog import (
    CategoryPublic,
    CategoryRef,
    ProductDetail,
    ProductSort,
    ProductSummary,
    StockStatus,
    VariantPublic,
)

MAX_PAGE_SIZE = 60
DEFAULT_PAGE_SIZE = 24


def _like_term(query: str) -> str:
    """Build a safe ILIKE pattern from user input.

    `%` and `_` are LIKE wildcards: left as-is, a search for "%" would match the
    entire catalog. They are escaped with a backslash, which callers must pass to
    ILIKE via `escape="\\"`.
    """
    escaped = query.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _variant_aggregate():
    """Per-product price range and stock totals over *active* variants only."""
    return (
        select(
            ProductVariant.product_id.label("product_id"),
            func.min(ProductVariant.price_paise).label("min_price"),
            func.max(ProductVariant.price_paise).label("max_price"),
            func.count(ProductVariant.id).label("variant_count"),
            func.sum(ProductVariant.stock_qty).label("total_stock"),
        )
        .where(ProductVariant.is_active.is_(True))
        .group_by(ProductVariant.product_id)
        .subquery()
    )


def _stock_status(*, stock_qty: int, low_threshold: int) -> StockStatus:
    if stock_qty <= 0:
        return StockStatus.OUT_OF_STOCK
    if stock_qty <= low_threshold:
        return StockStatus.LOW_STOCK
    return StockStatus.IN_STOCK


def _cheapest_active_variant(product: Product) -> ProductVariant | None:
    active = [v for v in product.variants if v.is_active]
    if not active:
        return None
    return min(active, key=lambda v: v.price_paise)


def variant_to_public(variant: ProductVariant) -> VariantPublic:
    available = min(variant.stock_qty, variant.max_order_qty)
    return VariantPublic(
        id=variant.id,
        label=variant.label,
        sku=variant.sku,
        unit=variant.unit,
        unit_value=float(variant.unit_value),
        price_paise=variant.price_paise,
        mrp_paise=variant.mrp_paise,
        image_url=variant.image_url,
        stock_status=_stock_status(
            stock_qty=variant.stock_qty, low_threshold=variant.low_stock_threshold
        ),
        available_qty=max(available, 0),
        max_order_qty=variant.max_order_qty,
    )


def product_to_summary(product: Product) -> ProductSummary:
    """Build a card from an already-loaded product with its variants."""
    active = [v for v in product.variants if v.is_active]
    prices = [v.price_paise for v in active] or [0]
    cheapest = _cheapest_active_variant(product)
    total_stock = sum(v.stock_qty for v in active)
    low_threshold = max((v.low_stock_threshold for v in active), default=5)

    return ProductSummary(
        id=product.id,
        name=product.name,
        slug=product.slug,
        short_description=product.short_description,
        image_url=product.image_url,
        is_featured=product.is_featured,
        category=CategoryRef(
            id=product.category.id, name=product.category.name, slug=product.category.slug
        ),
        min_price_paise=min(prices),
        max_price_paise=max(prices),
        min_price_mrp_paise=cheapest.mrp_paise if cheapest else None,
        variant_count=len(active),
        stock_status=_stock_status(stock_qty=total_stock, low_threshold=low_threshold),
    )


# --- Categories ------------------------------------------------------------


def list_categories(db: Session, *, include_empty: bool = False) -> list[CategoryPublic]:
    """Active categories with a count of their sellable products."""
    product_counts = (
        select(Product.category_id, func.count(func.distinct(Product.id)).label("product_count"))
        .join(ProductVariant, ProductVariant.product_id == Product.id)
        .where(Product.is_active.is_(True), ProductVariant.is_active.is_(True))
        .group_by(Product.category_id)
        .subquery()
    )

    stmt = (
        select(Category, func.coalesce(product_counts.c.product_count, 0))
        .outerjoin(product_counts, product_counts.c.category_id == Category.id)
        .where(Category.is_active.is_(True))
        .order_by(Category.sort_order, Category.name)
    )

    rows = db.execute(stmt).all()
    return [
        CategoryPublic(
            id=category.id,
            name=category.name,
            slug=category.slug,
            description=category.description,
            image_url=category.image_url,
            sort_order=category.sort_order,
            product_count=count,
        )
        for category, count in rows
        if include_empty or count > 0
    ]


# --- Products --------------------------------------------------------------


def _apply_sort(stmt: Select, aggregate, sort: ProductSort, *, has_query: bool) -> Select:
    if sort == ProductSort.PRICE_LOW_TO_HIGH:
        return stmt.order_by(aggregate.c.min_price.asc(), Product.name.asc())
    if sort == ProductSort.PRICE_HIGH_TO_LOW:
        return stmt.order_by(aggregate.c.min_price.desc(), Product.name.asc())
    if sort == ProductSort.NAME:
        return stmt.order_by(Product.name.asc())
    if sort == ProductSort.NEWEST:
        return stmt.order_by(Product.created_at.desc(), Product.id.desc())

    # Relevance: exact-ish name matches first when searching, otherwise the
    # merchandised order, with in-stock products ahead of sold-out ones.
    in_stock_first = (aggregate.c.total_stock > 0).desc()
    if has_query:
        return stmt.order_by(in_stock_first, Product.name.asc())
    return stmt.order_by(
        in_stock_first, Product.is_featured.desc(), Product.sort_order.asc(), Product.name.asc()
    )


def list_products(
    db: Session,
    *,
    q: str | None = None,
    category_slug: str | None = None,
    featured: bool | None = None,
    in_stock_only: bool = False,
    min_price_paise: int | None = None,
    max_price_paise: int | None = None,
    sort: ProductSort = ProductSort.RELEVANCE,
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
) -> tuple[list[ProductSummary], int]:
    """Return (products, total_count) for the given filters."""
    aggregate = _variant_aggregate()

    base = (
        select(Product)
        .join(Category, Category.id == Product.category_id)
        # Inner join: a product with no active variant cannot be bought, so it
        # never appears in the storefront.
        .join(aggregate, aggregate.c.product_id == Product.id)
        .where(Product.is_active.is_(True), Category.is_active.is_(True))
    )

    if q and q.strip():
        term = _like_term(q)
        base = base.where(
            or_(
                Product.name.ilike(term, escape="\\"),
                Product.short_description.ilike(term, escape="\\"),
                Product.description.ilike(term, escape="\\"),
                Product.brand.ilike(term, escape="\\"),
                Category.name.ilike(term, escape="\\"),
            )
        )

    if category_slug:
        base = base.where(Category.slug == category_slug)

    if featured is not None:
        base = base.where(Product.is_featured.is_(featured))

    if in_stock_only:
        base = base.where(aggregate.c.total_stock > 0)

    if min_price_paise is not None:
        base = base.where(aggregate.c.max_price >= min_price_paise)

    if max_price_paise is not None:
        base = base.where(aggregate.c.min_price <= max_price_paise)

    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0

    page_size = max(1, min(page_size, MAX_PAGE_SIZE))
    stmt = _apply_sort(base, aggregate, sort, has_query=bool(q))
    stmt = (
        stmt.options(selectinload(Product.variants), selectinload(Product.category))
        .offset((max(page, 1) - 1) * page_size)
        .limit(page_size)
    )

    products = db.scalars(stmt).unique().all()
    return [product_to_summary(product) for product in products], total


def get_product_detail(db: Session, slug: str) -> ProductDetail:
    """Full product page data. Raises NotFoundError when it cannot be bought."""
    product = db.scalar(
        select(Product)
        .join(Category, Category.id == Product.category_id)
        .where(
            Product.slug == slug,
            Product.is_active.is_(True),
            Category.is_active.is_(True),
        )
        .options(selectinload(Product.variants), selectinload(Product.category))
    )

    if product is None:
        raise NotFoundError(
            "We could not find that product. It may have been removed.",
            code="product_not_found",
        )

    active_variants = sorted(
        (v for v in product.variants if v.is_active),
        key=lambda v: (v.sort_order, v.price_paise),
    )
    if not active_variants:
        raise NotFoundError(
            "This product is not available right now.", code="product_unavailable"
        )

    summary = product_to_summary(product)
    return ProductDetail(
        **summary.model_dump(exclude={"discount_percent", "has_price_range"}),
        description=product.description,
        brand=product.brand,
        origin=product.origin,
        created_at=product.created_at,
        variants=[variant_to_public(v) for v in active_variants],
    )


def get_featured_products(db: Session, *, limit: int = 8) -> list[ProductSummary]:
    products, _ = list_products(
        db, featured=True, in_stock_only=True, page=1, page_size=limit
    )
    return products
