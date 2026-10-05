"""Admin catalog management: categories, products, pack sizes, stock and prices."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status

from app.core.deps import AdminUser, ClientIp, DbSession
from app.core.rate_limit import WRITE_RATE_LIMIT
from app.models import Category, Product, ProductVariant
from app.schemas.admin import (
    BulkPriceRequest,
    BulkStockRequest,
    CategoryAdmin,
    CategoryUpdate,
    CategoryWrite,
    LowStockItem,
    ProductAdmin,
    ProductUpdate,
    ProductWrite,
    UploadSignatureRequest,
    UploadSignatureResponse,
    VariantAdmin,
)
from app.schemas.common import MessageResponse, Page
from app.services import admin_catalog_service, storage_service

router = APIRouter(prefix="/admin", tags=["admin/catalog"])


def _variant_admin(variant: ProductVariant) -> VariantAdmin:
    return VariantAdmin(
        id=variant.id,
        label=variant.label,
        sku=variant.sku,
        unit=variant.unit,
        unit_value=float(variant.unit_value),
        price_paise=variant.price_paise,
        mrp_paise=variant.mrp_paise,
        stock_qty=variant.stock_qty,
        low_stock_threshold=variant.low_stock_threshold,
        max_order_qty=variant.max_order_qty,
        image_url=variant.image_url,
        is_active=variant.is_active,
        sort_order=variant.sort_order,
        is_low_stock=variant.is_low_stock,
        discount_percent=variant.discount_percent,
    )


def _product_admin(product: Product) -> ProductAdmin:
    variants = sorted(product.variants, key=lambda v: (v.sort_order, v.price_paise))
    active = [v for v in variants if v.is_active]
    prices = [v.price_paise for v in active] or [0]

    return ProductAdmin(
        id=product.id,
        name=product.name,
        slug=product.slug,
        category_id=product.category_id,
        category_name=product.category.name,
        short_description=product.short_description,
        description=product.description,
        image_url=product.image_url,
        brand=product.brand,
        origin=product.origin,
        is_active=product.is_active,
        is_featured=product.is_featured,
        sort_order=product.sort_order,
        created_at=product.created_at,
        updated_at=product.updated_at,
        variants=[_variant_admin(variant) for variant in variants],
        total_stock=sum(v.stock_qty for v in active),
        min_price_paise=min(prices),
        max_price_paise=max(prices),
        has_low_stock=any(v.is_low_stock or v.stock_qty == 0 for v in active),
    )


# --- Categories ------------------------------------------------------------


def _category_admin(category: Category, product_count: int) -> CategoryAdmin:
    """Shape a category for the admin console.

    The count is passed in rather than read from `category.products`: the list
    endpoint gets it from one grouped query, and touching the relationship here
    would issue a query per row instead.
    """
    return CategoryAdmin(
        id=category.id,
        name=category.name,
        slug=category.slug,
        description=category.description,
        image_url=category.image_url,
        sort_order=category.sort_order,
        is_active=category.is_active,
        product_count=product_count,
        created_at=category.created_at,
    )


@router.get(
    "/categories",
    response_model=list[CategoryAdmin],
    summary="All categories, including hidden ones",
)
def list_categories(db: DbSession, admin: AdminUser) -> list[CategoryAdmin]:
    return [
        _category_admin(category, count)
        for category, count in admin_catalog_service.list_categories(db)
    ]


@router.post(
    "/categories",
    response_model=CategoryAdmin,
    status_code=status.HTTP_201_CREATED,
    summary="Create a category",
    dependencies=[Depends(WRITE_RATE_LIMIT)],
)
def create_category(
    payload: CategoryWrite, db: DbSession, admin: AdminUser, ip: ClientIp
) -> CategoryAdmin:
    category = admin_catalog_service.create_category(db, admin, payload, ip=ip)
    db.commit()
    # A brand new category holds nothing.
    return _category_admin(category, 0)


@router.patch(
    "/categories/{category_id}",
    response_model=CategoryAdmin,
    summary="Update a category",
    dependencies=[Depends(WRITE_RATE_LIMIT)],
)
def update_category(
    category_id: int, payload: CategoryUpdate, db: DbSession, admin: AdminUser, ip: ClientIp
) -> CategoryAdmin:
    category = admin_catalog_service.update_category(db, admin, category_id, payload, ip=ip)
    db.commit()
    # Read the real count: an edited category usually holds products, and
    # returning zero made the console show "0 products" right after a rename.
    return _category_admin(
        category, admin_catalog_service.category_product_count(db, category.id)
    )


@router.delete(
    "/categories/{category_id}",
    response_model=MessageResponse,
    summary="Hide a category (refused while it holds products)",
)
def delete_category(
    category_id: int, db: DbSession, admin: AdminUser, ip: ClientIp
) -> MessageResponse:
    admin_catalog_service.delete_category(db, admin, category_id, ip=ip)
    db.commit()
    return MessageResponse(message="Category hidden from the shop.")


# --- Products --------------------------------------------------------------


@router.get(
    "/products",
    response_model=Page[ProductAdmin],
    summary="Product list for the admin console",
    description="Includes unlisted products, and can filter to items running low.",
)
def list_products(
    db: DbSession,
    admin: AdminUser,
    q: str | None = Query(None, max_length=100),
    category_id: int | None = Query(None, gt=0),
    is_active: bool | None = Query(None),
    low_stock_only: bool = Query(False),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
) -> Page[ProductAdmin]:
    products, total = admin_catalog_service.list_products(
        db,
        q=q,
        category_id=category_id,
        is_active=is_active,
        low_stock_only=low_stock_only,
        page=page,
        page_size=page_size,
    )
    return Page.build(
        [_product_admin(product) for product in products],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get(
    "/products/low-stock",
    response_model=list[LowStockItem],
    summary="Pack sizes at or below their low-stock threshold",
)
def low_stock(
    db: DbSession,
    admin: AdminUser,
    include_out_of_stock: bool = Query(True),
) -> list[LowStockItem]:
    return [
        LowStockItem(
            variant_id=variant.id,
            product_id=variant.product_id,
            product_name=variant.product.name,
            variant_label=variant.label,
            sku=variant.sku,
            stock_qty=variant.stock_qty,
            low_stock_threshold=variant.low_stock_threshold,
            is_active=variant.is_active,
        )
        for variant in admin_catalog_service.low_stock_variants(
            db, include_out_of_stock=include_out_of_stock
        )
    ]


@router.post(
    "/products",
    response_model=ProductAdmin,
    status_code=status.HTTP_201_CREATED,
    summary="Create a product with its pack sizes",
    dependencies=[Depends(WRITE_RATE_LIMIT)],
)
def create_product(
    payload: ProductWrite, db: DbSession, admin: AdminUser, ip: ClientIp
) -> ProductAdmin:
    product = admin_catalog_service.create_product(db, admin, payload, ip=ip)
    db.commit()
    return _product_admin(admin_catalog_service.get_product(db, product.id))


@router.get("/products/{product_id}", response_model=ProductAdmin, summary="One product")
def get_product(product_id: int, db: DbSession, admin: AdminUser) -> ProductAdmin:
    return _product_admin(admin_catalog_service.get_product(db, product_id))


@router.patch(
    "/products/{product_id}",
    response_model=ProductAdmin,
    summary="Update a product and upsert its pack sizes",
    description=(
        "Pack sizes with an id are updated, those without are created, and any "
        "left out of the request are untouched."
    ),
    dependencies=[Depends(WRITE_RATE_LIMIT)],
)
def update_product(
    product_id: int, payload: ProductUpdate, db: DbSession, admin: AdminUser, ip: ClientIp
) -> ProductAdmin:
    product = admin_catalog_service.update_product(db, admin, product_id, payload, ip=ip)
    db.commit()
    return _product_admin(admin_catalog_service.get_product(db, product.id))


@router.post(
    "/products/{product_id}/activate",
    response_model=ProductAdmin,
    summary="List a product in the shop",
)
def activate_product(
    product_id: int, db: DbSession, admin: AdminUser, ip: ClientIp
) -> ProductAdmin:
    product = admin_catalog_service.set_product_active(
        db, admin, product_id, active=True, ip=ip
    )
    db.commit()
    return _product_admin(admin_catalog_service.get_product(db, product.id))


@router.post(
    "/products/{product_id}/deactivate",
    response_model=ProductAdmin,
    summary="Hide a product from the shop",
    description="Never deletes: past orders keep referencing it.",
)
def deactivate_product(
    product_id: int, db: DbSession, admin: AdminUser, ip: ClientIp
) -> ProductAdmin:
    product = admin_catalog_service.set_product_active(
        db, admin, product_id, active=False, ip=ip
    )
    db.commit()
    return _product_admin(admin_catalog_service.get_product(db, product.id))


@router.delete(
    "/products/{product_id}/variants/{variant_id}",
    response_model=MessageResponse,
    summary="Remove a pack size",
    description=(
        "Deleted outright when no order references it, otherwise deactivated so "
        "order history is preserved."
    ),
)
def delete_variant(
    product_id: int, variant_id: int, db: DbSession, admin: AdminUser, ip: ClientIp
) -> MessageResponse:
    outcome = admin_catalog_service.delete_variant(db, admin, product_id, variant_id, ip=ip)
    db.commit()
    return MessageResponse(
        message=f"Pack size {outcome}.",
        detail=(
            "It was kept on past orders and hidden from the shop."
            if outcome == "deactivated"
            else None
        ),
    )


# --- Stock and prices -----------------------------------------------------


@router.post(
    "/stock",
    response_model=list[VariantAdmin],
    summary="Adjust stock for one or more pack sizes",
    description="Send `delta` to add or subtract, or `set_to` for an absolute count.",
    dependencies=[Depends(WRITE_RATE_LIMIT)],
)
def adjust_stock(
    payload: BulkStockRequest, db: DbSession, admin: AdminUser, ip: ClientIp
) -> list[VariantAdmin]:
    variants = admin_catalog_service.adjust_stock(db, admin, payload.adjustments, ip=ip)
    db.commit()
    return [_variant_admin(variant) for variant in variants]


@router.post(
    "/prices",
    response_model=list[VariantAdmin],
    summary="Update prices for one or more pack sizes",
    dependencies=[Depends(WRITE_RATE_LIMIT)],
)
def update_prices(
    payload: BulkPriceRequest, db: DbSession, admin: AdminUser, ip: ClientIp
) -> list[VariantAdmin]:
    variants = admin_catalog_service.bulk_update_prices(db, admin, payload.changes, ip=ip)
    db.commit()
    return [_variant_admin(variant) for variant in variants]


# --- Uploads --------------------------------------------------------------


@router.post(
    "/uploads/signature",
    response_model=UploadSignatureResponse,
    summary="Signature for a direct browser upload to Cloudinary",
    description=(
        "Image bytes go straight from the browser to Cloudinary, so a large photo "
        "on a slow connection never ties up this API."
    ),
    responses={502: {"description": "Cloudinary keys are not configured"}},
)
def upload_signature(
    payload: UploadSignatureRequest, admin: AdminUser
) -> UploadSignatureResponse:
    return UploadSignatureResponse(**storage_service.build_upload_signature(payload.folder))
