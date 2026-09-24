"""Public catalog endpoints. No authentication required."""

from __future__ import annotations

from fastapi import APIRouter, Query, Response

from app.core.deps import DbSession
from app.schemas.catalog import (
    CategoryPublic,
    ProductDetail,
    ProductFilters,
    ProductListResponse,
    ProductSort,
    ProductSummary,
)
from app.schemas.common import Page
from app.services import catalog_service

router = APIRouter(tags=["catalog"])

# Catalog data changes rarely and is identical for every visitor, so let shared
# caches hold it briefly while still serving stale content during a refresh.
CACHE_CONTROL = "public, max-age=60, stale-while-revalidate=300"


@router.get(
    "/categories",
    response_model=list[CategoryPublic],
    summary="List product categories",
)
def list_categories(
    db: DbSession,
    response: Response,
    include_empty: bool = Query(
        False, description="Include categories that currently have no sellable products"
    ),
) -> list[CategoryPublic]:
    response.headers["Cache-Control"] = CACHE_CONTROL
    return catalog_service.list_categories(db, include_empty=include_empty)


@router.get(
    "/products",
    response_model=ProductListResponse,
    summary="Search and browse products",
    description=(
        "Returns only active products that have at least one active variant. "
        "Prices are integer paise."
    ),
)
def list_products(
    db: DbSession,
    response: Response,
    q: str | None = Query(None, max_length=100, description="Free-text search"),
    category: str | None = Query(None, max_length=100, description="Category slug"),
    featured: bool | None = Query(None, description="Only featured products"),
    in_stock_only: bool = Query(False, description="Hide sold-out products"),
    min_price_paise: int | None = Query(None, ge=0),
    max_price_paise: int | None = Query(None, ge=0),
    sort: ProductSort = Query(ProductSort.RELEVANCE),
    page: int = Query(1, ge=1),
    page_size: int = Query(
        catalog_service.DEFAULT_PAGE_SIZE, ge=1, le=catalog_service.MAX_PAGE_SIZE
    ),
) -> ProductListResponse:
    items, total = catalog_service.list_products(
        db,
        q=q,
        category_slug=category,
        featured=featured,
        in_stock_only=in_stock_only,
        min_price_paise=min_price_paise,
        max_price_paise=max_price_paise,
        sort=sort,
        page=page,
        page_size=page_size,
    )

    page_model = Page.build(items, page=page, page_size=page_size, total=total)
    response.headers["Cache-Control"] = CACHE_CONTROL
    return ProductListResponse(
        items=items,
        meta=page_model.meta.model_dump(),
        filters=ProductFilters(
            q=q,
            category=category,
            featured=featured,
            in_stock_only=in_stock_only,
            min_price_paise=min_price_paise,
            max_price_paise=max_price_paise,
            sort=sort,
        ),
    )


@router.get(
    "/products/featured",
    response_model=list[ProductSummary],
    summary="Featured products for the home page",
)
def featured_products(
    db: DbSession, response: Response, limit: int = Query(8, ge=1, le=24)
) -> list[ProductSummary]:
    response.headers["Cache-Control"] = CACHE_CONTROL
    return catalog_service.get_featured_products(db, limit=limit)


@router.get(
    "/products/{slug}",
    response_model=ProductDetail,
    summary="Product detail with every purchasable pack size",
    responses={404: {"description": "Product not found or not currently sellable"}},
)
def product_detail(slug: str, db: DbSession, response: Response) -> ProductDetail:
    detail = catalog_service.get_product_detail(db, slug)
    response.headers["Cache-Control"] = CACHE_CONTROL
    return detail
