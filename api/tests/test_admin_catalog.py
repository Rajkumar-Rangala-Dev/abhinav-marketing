"""Admin catalog: categories, products, pack sizes, stock, prices, uploads."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import AdminAuditLog, Category, Product, ProductVariant, User
from tests.test_auth import auth_header

ADMIN = "/api/v1/admin"


def product_payload(category_id: int, **overrides) -> dict:
    body = {
        "name": "Oyster Mushrooms",
        "category_id": category_id,
        "short_description": "Delicate and velvety",
        "description": "Grey oyster mushrooms grown on paddy straw.",
        "brand": "Abhinav Farms",
        "origin": "Anakapalli",
        "variants": [
            {
                "label": "200 g",
                "unit": "g",
                "unit_value": 200,
                "price_paise": 6000,
                "mrp_paise": 7500,
                "stock_qty": 35,
            },
            {
                "label": "500 g",
                "unit": "g",
                "unit_value": 500,
                "price_paise": 13500,
                "mrp_paise": 16000,
                "stock_qty": 18,
            },
        ],
    }
    body.update(overrides)
    return body


class TestAuthorisation:
    ENDPOINTS = [
        ("get", "/categories"),
        ("get", "/products"),
        ("get", "/products/low-stock"),
        ("get", "/dashboard"),
        ("get", "/orders"),
        ("get", "/orders/counts"),
        ("get", "/settings"),
        ("get", "/reports/sales"),
        ("get", "/audit-log"),
    ]

    @pytest.mark.parametrize(("method", "path"), ENDPOINTS)
    def test_customers_are_refused(
        self, client: TestClient, customer: User, method: str, path: str
    ) -> None:
        response = getattr(client, method)(f"{ADMIN}{path}", headers=auth_header(customer))

        assert response.status_code == 403
        assert response.json()["error"]["code"] == "admin_required"

    @pytest.mark.parametrize(("method", "path"), ENDPOINTS)
    def test_anonymous_visitors_are_refused(
        self, client: TestClient, method: str, path: str
    ) -> None:
        response = getattr(client, method)(f"{ADMIN}{path}")

        assert response.status_code == 401

    @pytest.mark.parametrize(("method", "path"), ENDPOINTS)
    def test_admins_are_allowed(
        self, client: TestClient, admin_user: User, method: str, path: str
    ) -> None:
        response = getattr(client, method)(f"{ADMIN}{path}", headers=auth_header(admin_user))

        assert response.status_code == 200

    def test_writes_are_refused_for_customers(
        self, client: TestClient, customer: User, category: Category
    ) -> None:
        response = client.post(
            f"{ADMIN}/products",
            json=product_payload(category.id),
            headers=auth_header(customer),
        )

        assert response.status_code == 403


class TestCategories:
    def test_creates_a_category_with_a_generated_slug(
        self, client: TestClient, admin_user: User
    ) -> None:
        response = client.post(
            f"{ADMIN}/categories",
            json={"name": "Ghee & Butter", "sort_order": 40},
            headers=auth_header(admin_user),
        )

        assert response.status_code == 201
        assert response.json()["slug"] == "ghee-butter"

    def test_duplicate_names_get_distinct_slugs(
        self, client: TestClient, admin_user: User
    ) -> None:
        headers = auth_header(admin_user)
        first = client.post(
            f"{ADMIN}/categories", json={"name": "Greens"}, headers=headers
        ).json()
        second = client.post(
            f"{ADMIN}/categories", json={"name": "Greens"}, headers=headers
        ).json()

        assert first["slug"] == "greens"
        assert second["slug"] == "greens-2"

    def test_lists_inactive_categories_too(
        self, client: TestClient, admin_user: User, db: Session
    ) -> None:
        db.add(Category(name="Retired", slug="retired", is_active=False))
        db.flush()

        listed = client.get(f"{ADMIN}/categories", headers=auth_header(admin_user)).json()

        assert "retired" in [category["slug"] for category in listed]

    def test_updates_a_category(
        self, client: TestClient, admin_user: User, category: Category
    ) -> None:
        response = client.patch(
            f"{ADMIN}/categories/{category.id}",
            json={"name": "Fresh Mushrooms", "sort_order": 5},
            headers=auth_header(admin_user),
        )

        assert response.status_code == 200
        assert response.json()["name"] == "Fresh Mushrooms"
        assert response.json()["sort_order"] == 5

    def test_refuses_to_hide_a_category_with_products(
        self, client: TestClient, admin_user: User, category: Category, product: Product
    ) -> None:
        response = client.delete(
            f"{ADMIN}/categories/{category.id}", headers=auth_header(admin_user)
        )

        assert response.status_code == 409
        assert response.json()["error"]["code"] == "category_not_empty"

    def test_hides_an_empty_category(self, client: TestClient, admin_user: User) -> None:
        headers = auth_header(admin_user)
        created = client.post(
            f"{ADMIN}/categories", json={"name": "Empty"}, headers=headers
        ).json()

        response = client.delete(f"{ADMIN}/categories/{created['id']}", headers=headers)
        assert response.status_code == 200

    def test_unknown_category_is_404(self, client: TestClient, admin_user: User) -> None:
        response = client.patch(
            f"{ADMIN}/categories/999999", json={"name": "Nope"}, headers=auth_header(admin_user)
        )

        assert response.status_code == 404


class TestProducts:
    def test_creates_a_product_with_pack_sizes(
        self, client: TestClient, admin_user: User, category: Category
    ) -> None:
        response = client.post(
            f"{ADMIN}/products",
            json=product_payload(category.id),
            headers=auth_header(admin_user),
        )

        assert response.status_code == 201
        body = response.json()
        assert body["slug"] == "oyster-mushrooms"
        assert body["category_name"] == "Mushrooms"
        assert len(body["variants"]) == 2
        assert body["total_stock"] == 53
        assert body["min_price_paise"] == 6000
        assert body["max_price_paise"] == 13500

    def test_generates_skus(
        self, client: TestClient, admin_user: User, category: Category
    ) -> None:
        body = client.post(
            f"{ADMIN}/products",
            json=product_payload(category.id),
            headers=auth_header(admin_user),
        ).json()

        assert [v["sku"] for v in body["variants"]] == [
            "OYSTER-MUSHROOMS-200-G",
            "OYSTER-MUSHROOMS-500-G",
        ]

    def test_computes_the_discount_per_pack(
        self, client: TestClient, admin_user: User, category: Category
    ) -> None:
        body = client.post(
            f"{ADMIN}/products",
            json=product_payload(category.id),
            headers=auth_header(admin_user),
        ).json()

        assert body["variants"][0]["discount_percent"] == 20   # 60 against 75

    def test_new_product_appears_in_the_shop(
        self, client: TestClient, admin_user: User, category: Category
    ) -> None:
        client.post(
            f"{ADMIN}/products",
            json=product_payload(category.id),
            headers=auth_header(admin_user),
        )

        shop = client.get("/api/v1/products/oyster-mushrooms")
        assert shop.status_code == 200
        assert len(shop.json()["variants"]) == 2

    def test_rejects_a_bad_category(self, client: TestClient, admin_user: User) -> None:
        response = client.post(
            f"{ADMIN}/products",
            json=product_payload(999999),
            headers=auth_header(admin_user),
        )

        assert response.status_code == 422
        assert response.json()["error"]["code"] == "invalid_category"

    def test_requires_at_least_one_pack_size(
        self, client: TestClient, admin_user: User, category: Category
    ) -> None:
        response = client.post(
            f"{ADMIN}/products",
            json=product_payload(category.id, variants=[]),
            headers=auth_header(admin_user),
        )

        assert response.status_code == 422

    def test_rejects_duplicate_pack_labels(
        self, client: TestClient, admin_user: User, category: Category
    ) -> None:
        variants = [
            {"label": "200 g", "unit": "g", "unit_value": 200, "price_paise": 6000},
            {"label": "200 g", "unit": "g", "unit_value": 200, "price_paise": 7000},
        ]
        response = client.post(
            f"{ADMIN}/products",
            json=product_payload(category.id, variants=variants),
            headers=auth_header(admin_user),
        )

        assert response.status_code == 422
        assert "different label" in response.text

    def test_rejects_mrp_below_price(
        self, client: TestClient, admin_user: User, category: Category
    ) -> None:
        variants = [
            {
                "label": "200 g",
                "unit": "g",
                "unit_value": 200,
                "price_paise": 6000,
                "mrp_paise": 5000,
            }
        ]
        response = client.post(
            f"{ADMIN}/products",
            json=product_payload(category.id, variants=variants),
            headers=auth_header(admin_user),
        )

        assert response.status_code == 422

    def test_updates_product_fields(
        self, client: TestClient, admin_user: User, product: Product
    ) -> None:
        response = client.patch(
            f"{ADMIN}/products/{product.id}",
            json={"name": "Button Mushrooms (Premium)", "is_featured": True},
            headers=auth_header(admin_user),
        )

        assert response.status_code == 200
        assert response.json()["name"] == "Button Mushrooms (Premium)"
        assert response.json()["is_featured"] is True

    def test_updates_an_existing_pack_size(
        self, client: TestClient, admin_user: User, product: Product, variant: ProductVariant
    ) -> None:
        response = client.patch(
            f"{ADMIN}/products/{product.id}",
            json={"variants": [{"id": variant.id, "price_paise": 5000, "mrp_paise": 6000}]},
            headers=auth_header(admin_user),
        )

        assert response.status_code == 200
        assert response.json()["variants"][0]["price_paise"] == 5000

    def test_adds_a_pack_size_to_an_existing_product(
        self, client: TestClient, admin_user: User, product: Product, variant: ProductVariant
    ) -> None:
        response = client.patch(
            f"{ADMIN}/products/{product.id}",
            json={
                "variants": [
                    {
                        "label": "1 kg",
                        "unit": "kg",
                        "unit_value": 1,
                        "price_paise": 18000,
                        "stock_qty": 12,
                    }
                ]
            },
            headers=auth_header(admin_user),
        )

        assert response.status_code == 200
        assert len(response.json()["variants"]) == 2

    def test_omitted_pack_sizes_are_left_alone(
        self, client: TestClient, admin_user: User, product: Product, variant: ProductVariant
    ) -> None:
        """A partial save must never silently wipe pack sizes."""
        client.patch(
            f"{ADMIN}/products/{product.id}",
            json={"name": "Renamed"},
            headers=auth_header(admin_user),
        )

        body = client.get(f"{ADMIN}/products/{product.id}", headers=auth_header(admin_user)).json()
        assert len(body["variants"]) == 1

    def test_incomplete_new_pack_size_is_rejected(
        self, client: TestClient, admin_user: User, product: Product
    ) -> None:
        response = client.patch(
            f"{ADMIN}/products/{product.id}",
            json={"variants": [{"label": "1 kg"}]},
            headers=auth_header(admin_user),
        )

        assert response.status_code == 422
        assert response.json()["error"]["code"] == "incomplete_variant"

    def test_deactivating_hides_it_from_the_shop(
        self, client: TestClient, admin_user: User, product: Product, variant: ProductVariant
    ) -> None:
        headers = auth_header(admin_user)
        assert client.get(f"/api/v1/products/{product.slug}").status_code == 200

        client.post(f"{ADMIN}/products/{product.id}/deactivate", headers=headers)

        assert client.get(f"/api/v1/products/{product.slug}").status_code == 404
        # ...but the admin can still see it
        assert client.get(f"{ADMIN}/products/{product.id}", headers=headers).status_code == 200

    def test_reactivating_puts_it_back(
        self, client: TestClient, admin_user: User, product: Product, variant: ProductVariant
    ) -> None:
        headers = auth_header(admin_user)
        client.post(f"{ADMIN}/products/{product.id}/deactivate", headers=headers)

        client.post(f"{ADMIN}/products/{product.id}/activate", headers=headers)

        assert client.get(f"/api/v1/products/{product.slug}").status_code == 200

    def test_search_by_sku(
        self, client: TestClient, admin_user: User, product: Product, variant: ProductVariant
    ) -> None:
        response = client.get(
            f"{ADMIN}/products", params={"q": variant.sku}, headers=auth_header(admin_user)
        )

        assert [p["id"] for p in response.json()["items"]] == [product.id]

    def test_filter_to_inactive_products(
        self, client: TestClient, admin_user: User, product: Product, variant: ProductVariant
    ) -> None:
        headers = auth_header(admin_user)
        client.post(f"{ADMIN}/products/{product.id}/deactivate", headers=headers)

        response = client.get(f"{ADMIN}/products", params={"is_active": False}, headers=headers)

        assert [p["id"] for p in response.json()["items"]] == [product.id]


class TestPackSizeRemoval:
    def test_deletes_an_unused_pack_size(
        self,
        client: TestClient,
        admin_user: User,
        product: Product,
        variant: ProductVariant,
        variant_factory,
    ) -> None:
        spare = variant_factory(label="spare", sku="SPARE-1")

        response = client.delete(
            f"{ADMIN}/products/{product.id}/variants/{spare.id}",
            headers=auth_header(admin_user),
        )

        assert response.status_code == 200
        assert "deleted" in response.json()["message"]

    def test_refuses_to_remove_the_last_active_pack_size(
        self, client: TestClient, admin_user: User, product: Product, variant: ProductVariant
    ) -> None:
        response = client.delete(
            f"{ADMIN}/products/{product.id}/variants/{variant.id}",
            headers=auth_header(admin_user),
        )

        assert response.status_code == 409
        assert response.json()["error"]["code"] == "last_active_variant"

    def test_deactivates_instead_of_deleting_when_orders_reference_it(
        self,
        client: TestClient,
        admin_user: User,
        customer: User,
        product: Product,
        variant: ProductVariant,
        variant_factory,
        address,
        db: Session,
        store_settings,
    ) -> None:
        from app.services.pricing import available_slots

        ordered = variant_factory(label="ordered", sku="ORDERED-1", price_paise=25000, stock_qty=5)
        customer_headers = auth_header(customer)
        client.post(
            "/api/v1/cart/items",
            json={"variant_id": ordered.id, "qty": 1},
            headers=customer_headers,
        )
        placed = client.post(
            "/api/v1/orders",
            json={
                "address_id": address.id,
                "delivery_slot": available_slots(store_settings)[0].value,
                "payment_method": "cod",
            },
            headers=customer_headers,
        )
        assert placed.status_code == 201

        response = client.delete(
            f"{ADMIN}/products/{product.id}/variants/{ordered.id}",
            headers=auth_header(admin_user),
        )

        assert response.status_code == 200
        assert "deactivated" in response.json()["message"]
        db.refresh(ordered)
        assert ordered.is_active is False


class TestStock:
    def test_adds_stock(
        self, client: TestClient, admin_user: User, variant: ProductVariant, db: Session
    ) -> None:
        response = client.post(
            f"{ADMIN}/stock",
            json={"adjustments": [{"variant_id": variant.id, "delta": 25}]},
            headers=auth_header(admin_user),
        )

        assert response.status_code == 200
        assert response.json()[0]["stock_qty"] == 75

    def test_removes_stock(
        self, client: TestClient, admin_user: User, variant: ProductVariant
    ) -> None:
        response = client.post(
            f"{ADMIN}/stock",
            json={"adjustments": [{"variant_id": variant.id, "delta": -10}]},
            headers=auth_header(admin_user),
        )

        assert response.json()[0]["stock_qty"] == 40

    def test_sets_an_absolute_count(
        self, client: TestClient, admin_user: User, variant: ProductVariant
    ) -> None:
        response = client.post(
            f"{ADMIN}/stock",
            json={"adjustments": [{"variant_id": variant.id, "set_to": 7}]},
            headers=auth_header(admin_user),
        )

        assert response.json()[0]["stock_qty"] == 7

    def test_refuses_to_go_negative(
        self, client: TestClient, admin_user: User, variant: ProductVariant
    ) -> None:
        response = client.post(
            f"{ADMIN}/stock",
            json={"adjustments": [{"variant_id": variant.id, "delta": -999}]},
            headers=auth_header(admin_user),
        )

        assert response.status_code == 422
        assert response.json()["error"]["code"] == "stock_would_go_negative"

    def test_requires_exactly_one_of_delta_or_set_to(
        self, client: TestClient, admin_user: User, variant: ProductVariant
    ) -> None:
        headers = auth_header(admin_user)

        both = client.post(
            f"{ADMIN}/stock",
            json={"adjustments": [{"variant_id": variant.id, "delta": 1, "set_to": 5}]},
            headers=headers,
        )
        neither = client.post(
            f"{ADMIN}/stock",
            json={"adjustments": [{"variant_id": variant.id}]},
            headers=headers,
        )

        assert both.status_code == 422
        assert neither.status_code == 422

    def test_adjusts_several_at_once(
        self,
        client: TestClient,
        admin_user: User,
        variant: ProductVariant,
        variant_factory,
    ) -> None:
        other = variant_factory(label="other", sku="OTHER-1", stock_qty=10)

        response = client.post(
            f"{ADMIN}/stock",
            json={
                "adjustments": [
                    {"variant_id": variant.id, "set_to": 5},
                    {"variant_id": other.id, "delta": 15},
                ]
            },
            headers=auth_header(admin_user),
        )

        assert [v["stock_qty"] for v in response.json()] == [5, 25]

    def test_unknown_variant_is_404(self, client: TestClient, admin_user: User) -> None:
        response = client.post(
            f"{ADMIN}/stock",
            json={"adjustments": [{"variant_id": 999999, "delta": 1}]},
            headers=auth_header(admin_user),
        )

        assert response.status_code == 404

    def test_stock_change_shows_up_in_the_shop(
        self, client: TestClient, admin_user: User, product: Product, variant: ProductVariant
    ) -> None:
        client.post(
            f"{ADMIN}/stock",
            json={"adjustments": [{"variant_id": variant.id, "set_to": 0}]},
            headers=auth_header(admin_user),
        )

        shop = client.get(f"/api/v1/products/{product.slug}").json()
        assert shop["variants"][0]["stock_status"] == "out_of_stock"


class TestPrices:
    def test_updates_a_price(
        self, client: TestClient, admin_user: User, variant: ProductVariant
    ) -> None:
        response = client.post(
            f"{ADMIN}/prices",
            json={"changes": [{"variant_id": variant.id, "price_paise": 5500, "mrp_paise": 6500}]},
            headers=auth_header(admin_user),
        )

        assert response.status_code == 200
        assert response.json()[0]["price_paise"] == 5500

    def test_refuses_mrp_below_price(
        self, client: TestClient, admin_user: User, variant: ProductVariant
    ) -> None:
        response = client.post(
            f"{ADMIN}/prices",
            json={"changes": [{"variant_id": variant.id, "price_paise": 9000}]},
            headers=auth_header(admin_user),
        )

        # The existing MRP of Rs 55 is below the new price of Rs 90.
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "mrp_below_price"

    def test_price_change_shows_up_in_the_shop(
        self, client: TestClient, admin_user: User, product: Product, variant: ProductVariant
    ) -> None:
        client.post(
            f"{ADMIN}/prices",
            json={"changes": [{"variant_id": variant.id, "price_paise": 5500, "mrp_paise": 6500}]},
            headers=auth_header(admin_user),
        )

        shop = client.get(f"/api/v1/products/{product.slug}").json()
        assert shop["variants"][0]["price_paise"] == 5500


class TestLowStock:
    def test_lists_variants_at_or_below_the_threshold(
        self,
        client: TestClient,
        admin_user: User,
        variant: ProductVariant,
        variant_factory,
        db: Session,
    ) -> None:
        variant.stock_qty = 3          # threshold is 5
        low = variant_factory(label="low", sku="LOW-1", stock_qty=0)
        variant_factory(label="plenty", sku="PLENTY-1", stock_qty=99)
        db.flush()

        response = client.get(f"{ADMIN}/products/low-stock", headers=auth_header(admin_user))

        skus = [item["sku"] for item in response.json()]
        assert set(skus) == {variant.sku, low.sku}

    def test_scarcest_first(
        self,
        client: TestClient,
        admin_user: User,
        variant: ProductVariant,
        variant_factory,
        db: Session,
    ) -> None:
        variant.stock_qty = 4
        variant_factory(label="none", sku="NONE-1", stock_qty=0)
        db.flush()

        response = client.get(f"{ADMIN}/products/low-stock", headers=auth_header(admin_user))

        assert [item["stock_qty"] for item in response.json()] == [0, 4]

    def test_can_exclude_sold_out_items(
        self,
        client: TestClient,
        admin_user: User,
        variant: ProductVariant,
        variant_factory,
        db: Session,
    ) -> None:
        variant.stock_qty = 2
        variant_factory(label="none", sku="NONE-2", stock_qty=0)
        db.flush()

        response = client.get(
            f"{ADMIN}/products/low-stock",
            params={"include_out_of_stock": False},
            headers=auth_header(admin_user),
        )

        assert all(item["stock_qty"] > 0 for item in response.json())


class TestUploadSignature:
    def test_reports_clearly_when_cloudinary_is_not_configured(
        self, client: TestClient, admin_user: User
    ) -> None:
        response = client.post(
            f"{ADMIN}/uploads/signature",
            json={"folder": "products"},
            headers=auth_header(admin_user),
        )

        assert response.status_code == 502
        assert response.json()["error"]["code"] == "uploads_not_configured"

    def test_builds_a_signature_when_keys_are_present(self, monkeypatch) -> None:
        from app.core.config import settings
        from app.services import storage_service

        monkeypatch.setattr(settings, "cloudinary_cloud_name", "demo-cloud")
        monkeypatch.setattr(settings, "cloudinary_api_key", "123")
        monkeypatch.setattr(settings, "cloudinary_api_secret", "secret")

        result = storage_service.build_upload_signature("products")

        assert result["cloud_name"] == "demo-cloud"
        assert len(str(result["signature"])) == 40      # sha1 hex
        assert result["folder"] == "abhinav-marketing/products"
        assert "jpg" in result["allowed_formats"]

    def test_rejects_a_dodgy_folder_name(
        self, client: TestClient, admin_user: User
    ) -> None:
        response = client.post(
            f"{ADMIN}/uploads/signature",
            json={"folder": "../../etc"},
            headers=auth_header(admin_user),
        )

        assert response.status_code == 422

    def test_only_our_own_and_cloudinary_urls_are_accepted(self) -> None:
        from app.services.storage_service import is_allowed_image_url

        assert is_allowed_image_url("/placeholders/mushroom.svg") is True
        assert is_allowed_image_url("https://res.cloudinary.com/x/image/upload/y.jpg") is True
        assert is_allowed_image_url("https://evil.example.com/x.jpg") is False


class TestAuditTrail:
    def test_records_a_product_creation(
        self, client: TestClient, admin_user: User, category: Category, db: Session
    ) -> None:
        client.post(
            f"{ADMIN}/products",
            json=product_payload(category.id),
            headers=auth_header(admin_user),
        )

        entry = db.query(AdminAuditLog).filter_by(action="product.create").one()
        assert entry.actor_email == admin_user.email
        assert entry.after["name"] == "Oyster Mushrooms"

    def test_records_who_changed_a_price(
        self, client: TestClient, admin_user: User, variant: ProductVariant, db: Session
    ) -> None:
        client.post(
            f"{ADMIN}/prices",
            json={"changes": [{"variant_id": variant.id, "price_paise": 5500, "mrp_paise": 6500}]},
            headers=auth_header(admin_user),
        )

        entry = db.query(AdminAuditLog).filter_by(action="variant.price").one()
        assert entry.before["price_paise"] == 4500
        assert entry.after["price_paise"] == 5500
        assert entry.actor_email == admin_user.email

    def test_records_stock_adjustments_with_a_note(
        self, client: TestClient, admin_user: User, variant: ProductVariant, db: Session
    ) -> None:
        client.post(
            f"{ADMIN}/stock",
            json={
                "adjustments": [
                    {"variant_id": variant.id, "set_to": 12, "note": "Morning delivery from farm"}
                ]
            },
            headers=auth_header(admin_user),
        )

        entry = db.query(AdminAuditLog).filter_by(action="variant.stock").one()
        assert entry.after["note"] == "Morning delivery from farm"

    def test_audit_log_endpoint_filters_by_entity(
        self, client: TestClient, admin_user: User, variant: ProductVariant
    ) -> None:
        headers = auth_header(admin_user)
        client.post(
            f"{ADMIN}/stock",
            json={"adjustments": [{"variant_id": variant.id, "delta": 1}]},
            headers=headers,
        )

        response = client.get(
            f"{ADMIN}/audit-log",
            params={"entity_type": "variant", "entity_id": str(variant.id)},
            headers=headers,
        )

        assert response.status_code == 200
        assert len(response.json()) == 1
        assert response.json()[0]["action"] == "variant.stock"
