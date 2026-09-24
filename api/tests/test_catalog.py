"""Public catalog: categories, browsing, search, filters, sorting, detail."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Category, Product, ProductVariant, Unit

CATEGORIES = "/api/v1/categories"
PRODUCTS = "/api/v1/products"


@pytest.fixture
def catalog(db: Session) -> dict[str, object]:
    """A small but realistic catalog:

    Mushrooms   - Button Mushrooms (200 g Rs 45 / 500 g Rs 99), in stock, featured
                - Oyster Mushrooms (200 g Rs 60), sold out
    Milk        - Full Cream Milk  (1 L Rs 66), in stock
    Hidden      - an inactive category holding one product
    """
    mushrooms = Category(name="Mushrooms", slug="mushrooms", sort_order=10)
    milk = Category(name="Milk & Dairy", slug="milk-dairy", sort_order=20)
    hidden_category = Category(name="Retired", slug="retired", sort_order=99, is_active=False)
    db.add_all([mushrooms, milk, hidden_category])
    db.flush()

    button = Product(
        name="Button Mushrooms",
        slug="button-mushrooms",
        category_id=mushrooms.id,
        short_description="Fresh white button mushrooms",
        description="Mild flavour, good in curries and pizza.",
        brand="Abhinav Farms",
        is_featured=True,
        sort_order=10,
    )
    oyster = Product(
        name="Oyster Mushrooms",
        slug="oyster-mushrooms",
        category_id=mushrooms.id,
        short_description="Delicate and velvety",
        sort_order=20,
    )
    full_cream = Product(
        name="Full Cream Milk",
        slug="full-cream-milk",
        category_id=milk.id,
        short_description="Rich 6% fat milk",
        sort_order=30,
    )
    inactive_product = Product(
        name="Discontinued Pickle",
        slug="discontinued-pickle",
        category_id=mushrooms.id,
        is_active=False,
    )
    hidden_product = Product(
        name="Retired Item", slug="retired-item", category_id=hidden_category.id
    )
    no_variant_product = Product(
        name="Coming Soon Cheese", slug="coming-soon-cheese", category_id=milk.id
    )
    db.add_all(
        [button, oyster, full_cream, inactive_product, hidden_product, no_variant_product]
    )
    db.flush()

    db.add_all(
        [
            ProductVariant(
                product_id=button.id, label="200 g", sku="BTN-200", unit=Unit.GRAM,
                unit_value=200, price_paise=4500, mrp_paise=5500, stock_qty=60, sort_order=10,
            ),
            ProductVariant(
                product_id=button.id, label="500 g", sku="BTN-500", unit=Unit.GRAM,
                unit_value=500, price_paise=9900, mrp_paise=12000, stock_qty=40, sort_order=20,
            ),
            # Inactive variant: must never be listed or priced against.
            ProductVariant(
                product_id=button.id, label="5 kg catering", sku="BTN-5KG", unit=Unit.KILOGRAM,
                unit_value=5, price_paise=80000, stock_qty=5, is_active=False, sort_order=30,
            ),
            ProductVariant(
                product_id=oyster.id, label="200 g", sku="OYS-200", unit=Unit.GRAM,
                unit_value=200, price_paise=6000, stock_qty=0,
            ),
            ProductVariant(
                product_id=full_cream.id, label="1 litre", sku="MILK-1L", unit=Unit.LITRE,
                unit_value=1, price_paise=6600, stock_qty=90,
            ),
            ProductVariant(
                product_id=inactive_product.id, label="500 g", sku="PICKLE-500",
                unit=Unit.GRAM, unit_value=500, price_paise=15000, stock_qty=10,
            ),
            ProductVariant(
                product_id=hidden_product.id, label="1 kg", sku="RETIRED-1KG",
                unit=Unit.KILOGRAM, unit_value=1, price_paise=10000, stock_qty=10,
            ),
        ]
    )
    db.flush()

    return {
        "mushrooms": mushrooms,
        "milk": milk,
        "button": button,
        "oyster": oyster,
        "full_cream": full_cream,
    }


def slugs(response) -> list[str]:
    return [item["slug"] for item in response.json()["items"]]


class TestCategories:
    def test_lists_active_categories_with_product_counts(
        self, client: TestClient, catalog: dict
    ) -> None:
        response = client.get(CATEGORIES)

        assert response.status_code == 200
        body = response.json()
        by_slug = {c["slug"]: c for c in body}
        assert by_slug["mushrooms"]["product_count"] == 2
        assert by_slug["milk-dairy"]["product_count"] == 1   # cheese has no variant

    def test_hides_inactive_categories(self, client: TestClient, catalog: dict) -> None:
        assert "retired" not in [c["slug"] for c in client.get(CATEGORIES).json()]

    def test_hides_categories_with_nothing_to_sell_by_default(
        self, client: TestClient, db: Session
    ) -> None:
        db.add(Category(name="Empty Shelf", slug="empty-shelf"))
        db.flush()

        assert "empty-shelf" not in [c["slug"] for c in client.get(CATEGORIES).json()]

    def test_can_include_empty_categories(self, client: TestClient, db: Session) -> None:
        db.add(Category(name="Empty Shelf", slug="empty-shelf"))
        db.flush()

        response = client.get(CATEGORIES, params={"include_empty": True})

        assert "empty-shelf" in [c["slug"] for c in response.json()]

    def test_ordered_by_sort_order(self, client: TestClient, catalog: dict) -> None:
        returned = [c["slug"] for c in client.get(CATEGORIES).json()]

        assert returned.index("mushrooms") < returned.index("milk-dairy")

    def test_response_is_cacheable(self, client: TestClient, catalog: dict) -> None:
        response = client.get(CATEGORIES)

        assert "max-age" in response.headers["Cache-Control"]


class TestProductListing:
    def test_lists_sellable_products(self, client: TestClient, catalog: dict) -> None:
        response = client.get(PRODUCTS)

        assert response.status_code == 200
        assert set(slugs(response)) == {
            "button-mushrooms",
            "oyster-mushrooms",
            "full-cream-milk",
        }

    def test_hides_inactive_products(self, client: TestClient, catalog: dict) -> None:
        assert "discontinued-pickle" not in slugs(client.get(PRODUCTS))

    def test_hides_products_in_inactive_categories(
        self, client: TestClient, catalog: dict
    ) -> None:
        assert "retired-item" not in slugs(client.get(PRODUCTS))

    def test_hides_products_without_an_active_variant(
        self, client: TestClient, catalog: dict
    ) -> None:
        assert "coming-soon-cheese" not in slugs(client.get(PRODUCTS))

    def test_summary_carries_price_range_and_discount(
        self, client: TestClient, catalog: dict
    ) -> None:
        items = {item["slug"]: item for item in client.get(PRODUCTS).json()["items"]}
        button = items["button-mushrooms"]

        # Rs 45 to Rs 99; the inactive Rs 800 catering pack is excluded.
        assert button["min_price_paise"] == 4500
        assert button["max_price_paise"] == 9900
        assert button["has_price_range"] is True
        assert button["variant_count"] == 2
        assert button["min_price_mrp_paise"] == 5500
        assert button["discount_percent"] == 18

    def test_single_variant_product_has_no_price_range(
        self, client: TestClient, catalog: dict
    ) -> None:
        items = {item["slug"]: item for item in client.get(PRODUCTS).json()["items"]}

        assert items["full-cream-milk"]["has_price_range"] is False

    def test_reports_stock_status(self, client: TestClient, catalog: dict) -> None:
        items = {item["slug"]: item for item in client.get(PRODUCTS).json()["items"]}

        assert items["button-mushrooms"]["stock_status"] == "in_stock"
        assert items["oyster-mushrooms"]["stock_status"] == "out_of_stock"

    def test_includes_category_reference(self, client: TestClient, catalog: dict) -> None:
        items = {item["slug"]: item for item in client.get(PRODUCTS).json()["items"]}

        assert items["button-mushrooms"]["category"]["slug"] == "mushrooms"

    def test_echoes_the_applied_filters(self, client: TestClient, catalog: dict) -> None:
        response = client.get(PRODUCTS, params={"q": "mushroom", "sort": "price_asc"})

        assert response.json()["filters"] == {
            "q": "mushroom",
            "category": None,
            "featured": None,
            "in_stock_only": False,
            "min_price_paise": None,
            "max_price_paise": None,
            "sort": "price_asc",
        }


class TestSearch:
    def test_matches_product_name_case_insensitively(
        self, client: TestClient, catalog: dict
    ) -> None:
        assert set(slugs(client.get(PRODUCTS, params={"q": "MUSHROOM"}))) == {
            "button-mushrooms",
            "oyster-mushrooms",
        }

    def test_matches_short_description(self, client: TestClient, catalog: dict) -> None:
        assert slugs(client.get(PRODUCTS, params={"q": "velvety"})) == ["oyster-mushrooms"]

    def test_matches_description(self, client: TestClient, catalog: dict) -> None:
        assert slugs(client.get(PRODUCTS, params={"q": "pizza"})) == ["button-mushrooms"]

    def test_matches_brand(self, client: TestClient, catalog: dict) -> None:
        assert slugs(client.get(PRODUCTS, params={"q": "Abhinav Farms"})) == [
            "button-mushrooms"
        ]

    def test_matches_category_name(self, client: TestClient, catalog: dict) -> None:
        assert slugs(client.get(PRODUCTS, params={"q": "Dairy"})) == ["full-cream-milk"]

    def test_no_matches_returns_an_empty_page(self, client: TestClient, catalog: dict) -> None:
        response = client.get(PRODUCTS, params={"q": "helicopter"})

        assert response.status_code == 200
        assert response.json()["items"] == []
        assert response.json()["meta"]["total_items"] == 0

    def test_ignores_surrounding_whitespace(self, client: TestClient, catalog: dict) -> None:
        assert slugs(client.get(PRODUCTS, params={"q": "  milk  "})) == ["full-cream-milk"]

    def test_percent_sign_is_treated_literally(self, client: TestClient, catalog: dict) -> None:
        """A bare % must not act as a wildcard that returns the whole catalog.

        Only Full Cream Milk genuinely contains one, in "Rich 6% fat milk".
        """
        assert slugs(client.get(PRODUCTS, params={"q": "%"})) == ["full-cream-milk"]

    def test_underscore_is_treated_literally(self, client: TestClient, catalog: dict) -> None:
        """`_` is a single-character LIKE wildcard, so "m_lk" must not match milk."""
        assert client.get(PRODUCTS, params={"q": "m_lk"}).json()["items"] == []


class TestFilters:
    def test_by_category(self, client: TestClient, catalog: dict) -> None:
        assert set(slugs(client.get(PRODUCTS, params={"category": "mushrooms"}))) == {
            "button-mushrooms",
            "oyster-mushrooms",
        }

    def test_unknown_category_returns_empty(self, client: TestClient, catalog: dict) -> None:
        assert client.get(PRODUCTS, params={"category": "nope"}).json()["items"] == []

    def test_featured_only(self, client: TestClient, catalog: dict) -> None:
        assert slugs(client.get(PRODUCTS, params={"featured": True})) == ["button-mushrooms"]

    def test_in_stock_only_hides_sold_out(self, client: TestClient, catalog: dict) -> None:
        assert "oyster-mushrooms" not in slugs(
            client.get(PRODUCTS, params={"in_stock_only": True})
        )

    def test_min_price_keeps_products_with_any_variant_above_it(
        self, client: TestClient, catalog: dict
    ) -> None:
        # Rs 70 excludes the Rs 45/Rs 60 packs but Button still has a Rs 99 pack.
        result = set(slugs(client.get(PRODUCTS, params={"min_price_paise": 7000})))

        assert result == {"button-mushrooms"}

    def test_max_price_keeps_products_with_any_variant_below_it(
        self, client: TestClient, catalog: dict
    ) -> None:
        result = set(slugs(client.get(PRODUCTS, params={"max_price_paise": 5000})))

        assert result == {"button-mushrooms"}

    def test_price_window_can_exclude_everything(
        self, client: TestClient, catalog: dict
    ) -> None:
        response = client.get(
            PRODUCTS, params={"min_price_paise": 200000, "max_price_paise": 300000}
        )

        assert response.json()["items"] == []

    def test_filters_combine(self, client: TestClient, catalog: dict) -> None:
        response = client.get(
            PRODUCTS, params={"category": "mushrooms", "in_stock_only": True, "q": "mushroom"}
        )

        assert slugs(response) == ["button-mushrooms"]

    def test_rejects_negative_price(self, client: TestClient, catalog: dict) -> None:
        assert client.get(PRODUCTS, params={"min_price_paise": -1}).status_code == 422


class TestSorting:
    def test_price_low_to_high(self, client: TestClient, catalog: dict) -> None:
        result = slugs(client.get(PRODUCTS, params={"sort": "price_asc"}))

        # cheapest variant: Button Rs 45, Oyster Rs 60, Milk Rs 66
        assert result == ["button-mushrooms", "oyster-mushrooms", "full-cream-milk"]

    def test_price_high_to_low(self, client: TestClient, catalog: dict) -> None:
        result = slugs(client.get(PRODUCTS, params={"sort": "price_desc"}))

        assert result == ["full-cream-milk", "oyster-mushrooms", "button-mushrooms"]

    def test_by_name(self, client: TestClient, catalog: dict) -> None:
        assert slugs(client.get(PRODUCTS, params={"sort": "name"})) == [
            "button-mushrooms",
            "full-cream-milk",
            "oyster-mushrooms",
        ]

    def test_relevance_puts_in_stock_products_first(
        self, client: TestClient, catalog: dict
    ) -> None:
        result = slugs(client.get(PRODUCTS))

        assert result[-1] == "oyster-mushrooms"   # the only sold-out product

    def test_relevance_favours_featured_products(
        self, client: TestClient, catalog: dict
    ) -> None:
        assert slugs(client.get(PRODUCTS))[0] == "button-mushrooms"

    def test_rejects_unknown_sort(self, client: TestClient, catalog: dict) -> None:
        assert client.get(PRODUCTS, params={"sort": "cheapest-ever"}).status_code == 422


class TestPagination:
    def test_first_page_metadata(self, client: TestClient, catalog: dict) -> None:
        response = client.get(PRODUCTS, params={"page": 1, "page_size": 2, "sort": "name"})

        meta = response.json()["meta"]
        assert len(response.json()["items"]) == 2
        assert meta == {
            "page": 1,
            "page_size": 2,
            "total_items": 3,
            "total_pages": 2,
            "has_next": True,
            "has_previous": False,
        }

    def test_last_page(self, client: TestClient, catalog: dict) -> None:
        response = client.get(PRODUCTS, params={"page": 2, "page_size": 2, "sort": "name"})

        assert slugs(response) == ["oyster-mushrooms"]
        assert response.json()["meta"]["has_next"] is False
        assert response.json()["meta"]["has_previous"] is True

    def test_page_beyond_the_end_is_empty_not_an_error(
        self, client: TestClient, catalog: dict
    ) -> None:
        response = client.get(PRODUCTS, params={"page": 99, "page_size": 2})

        assert response.status_code == 200
        assert response.json()["items"] == []

    def test_pages_do_not_overlap(self, client: TestClient, catalog: dict) -> None:
        first = slugs(client.get(PRODUCTS, params={"page": 1, "page_size": 2, "sort": "name"}))
        second = slugs(client.get(PRODUCTS, params={"page": 2, "page_size": 2, "sort": "name"}))

        assert set(first).isdisjoint(second)

    def test_rejects_page_zero(self, client: TestClient, catalog: dict) -> None:
        assert client.get(PRODUCTS, params={"page": 0}).status_code == 422

    def test_rejects_oversized_page(self, client: TestClient, catalog: dict) -> None:
        assert client.get(PRODUCTS, params={"page_size": 1000}).status_code == 422


class TestFeaturedEndpoint:
    def test_returns_featured_in_stock_products(
        self, client: TestClient, catalog: dict
    ) -> None:
        response = client.get(f"{PRODUCTS}/featured")

        assert response.status_code == 200
        assert [item["slug"] for item in response.json()] == ["button-mushrooms"]

    def test_respects_the_limit(self, client: TestClient, catalog: dict) -> None:
        response = client.get(f"{PRODUCTS}/featured", params={"limit": 1})

        assert len(response.json()) <= 1


class TestProductDetail:
    def test_returns_full_detail(self, client: TestClient, catalog: dict) -> None:
        response = client.get(f"{PRODUCTS}/button-mushrooms")

        assert response.status_code == 200
        body = response.json()
        assert body["name"] == "Button Mushrooms"
        assert body["description"].startswith("Mild flavour")
        assert body["brand"] == "Abhinav Farms"
        assert body["category"]["slug"] == "mushrooms"

    def test_lists_only_active_variants_cheapest_first(
        self, client: TestClient, catalog: dict
    ) -> None:
        variants = client.get(f"{PRODUCTS}/button-mushrooms").json()["variants"]

        assert [v["sku"] for v in variants] == ["BTN-200", "BTN-500"]
        assert "BTN-5KG" not in [v["sku"] for v in variants]

    def test_variant_exposes_availability_not_raw_stock(
        self, client: TestClient, catalog: dict
    ) -> None:
        variant = client.get(f"{PRODUCTS}/button-mushrooms").json()["variants"][0]

        assert "stock_qty" not in variant
        # 60 in stock but capped by the 20-per-order maximum.
        assert variant["available_qty"] == 20
        assert variant["max_order_qty"] == 20
        assert variant["stock_status"] == "in_stock"
        assert variant["is_available"] is True

    def test_variant_discount_is_computed(self, client: TestClient, catalog: dict) -> None:
        variant = client.get(f"{PRODUCTS}/button-mushrooms").json()["variants"][0]

        assert variant["discount_percent"] == 18

    def test_sold_out_variant_is_marked_unavailable(
        self, client: TestClient, catalog: dict
    ) -> None:
        variant = client.get(f"{PRODUCTS}/oyster-mushrooms").json()["variants"][0]

        assert variant["available_qty"] == 0
        assert variant["is_available"] is False
        assert variant["stock_status"] == "out_of_stock"

    def test_unknown_slug_is_404(self, client: TestClient, catalog: dict) -> None:
        response = client.get(f"{PRODUCTS}/no-such-product")

        assert response.status_code == 404
        assert response.json()["error"]["code"] == "product_not_found"

    def test_inactive_product_is_404(self, client: TestClient, catalog: dict) -> None:
        assert client.get(f"{PRODUCTS}/discontinued-pickle").status_code == 404

    def test_product_in_inactive_category_is_404(
        self, client: TestClient, catalog: dict
    ) -> None:
        assert client.get(f"{PRODUCTS}/retired-item").status_code == 404

    def test_product_without_sellable_variants_is_404(
        self, client: TestClient, catalog: dict
    ) -> None:
        response = client.get(f"{PRODUCTS}/coming-soon-cheese")

        assert response.status_code == 404
        assert response.json()["error"]["code"] == "product_unavailable"

    def test_detail_does_not_require_authentication(
        self, client: TestClient, catalog: dict
    ) -> None:
        assert client.get(f"{PRODUCTS}/full-cream-milk").status_code == 200
