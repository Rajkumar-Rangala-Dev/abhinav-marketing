"""Schema-level guarantees: constraints, defaults and derived properties."""

from __future__ import annotations

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import (
    Category,
    OrderStatus,
    Product,
    ProductVariant,
    StoreSettings,
    Unit,
    User,
    UserRole,
    can_transition,
)


class TestVariantConstraints:
    def test_price_must_be_positive(self, db: Session, product: Product) -> None:
        db.add(
            ProductVariant(
                product_id=product.id,
                label="bad",
                sku="BAD-PRICE",
                unit=Unit.GRAM,
                unit_value=100,
                price_paise=0,
            )
        )
        with pytest.raises(IntegrityError):
            db.flush()

    def test_stock_cannot_go_negative(self, db: Session, variant: ProductVariant) -> None:
        variant.stock_qty = -1
        with pytest.raises(IntegrityError):
            db.flush()

    def test_mrp_cannot_be_below_price(self, db: Session, product: Product) -> None:
        db.add(
            ProductVariant(
                product_id=product.id,
                label="bad mrp",
                sku="BAD-MRP",
                unit=Unit.GRAM,
                unit_value=100,
                price_paise=5000,
                mrp_paise=4000,
            )
        )
        with pytest.raises(IntegrityError):
            db.flush()

    def test_sku_is_unique(self, db: Session, product: ProductVariant) -> None:
        for _ in range(2):
            db.add(
                ProductVariant(
                    product_id=product.id,
                    label="dup",
                    sku="DUPLICATE-SKU",
                    unit=Unit.GRAM,
                    unit_value=100,
                    price_paise=1000,
                )
            )
        with pytest.raises(IntegrityError):
            db.flush()


class TestVariantDerivedFields:
    def test_discount_percent_uses_mrp(self, variant: ProductVariant) -> None:
        # Rs 45 against an MRP of Rs 55 is an 18% saving.
        assert variant.discount_percent == 18

    def test_discount_is_zero_without_mrp(self, variant: ProductVariant) -> None:
        variant.mrp_paise = None
        assert variant.discount_percent == 0

    def test_low_stock_flag(self, variant: ProductVariant) -> None:
        variant.stock_qty = 3
        variant.low_stock_threshold = 5
        assert variant.is_low_stock is True
        assert variant.in_stock is True

    def test_out_of_stock_is_not_low_stock(self, variant: ProductVariant) -> None:
        variant.stock_qty = 0
        assert variant.in_stock is False
        assert variant.is_low_stock is False


class TestCategoryAndUser:
    def test_category_slug_is_unique(self, db: Session, category: Category) -> None:
        db.add(Category(name="Mushrooms again", slug=category.slug))
        with pytest.raises(IntegrityError):
            db.flush()

    def test_email_is_unique(self, db: Session, customer: User) -> None:
        db.add(
            User(email=customer.email, name="Impostor", password_hash="x", role=UserRole.CUSTOMER)
        )
        with pytest.raises(IntegrityError):
            db.flush()

    def test_default_role_is_customer(self, db: Session) -> None:
        user = User(email="fresh@test.local", name="Fresh", password_hash="x")
        db.add(user)
        db.flush()
        assert user.role == UserRole.CUSTOMER
        assert user.is_admin is False


class TestStoreSettings:
    def test_defaults_match_agreed_business_rules(self, store_settings: StoreSettings) -> None:
        assert store_settings.min_order_paise == 20_000          # Rs 200
        assert store_settings.free_delivery_threshold_paise == 80_000  # Rs 800
        assert store_settings.service_radius_km == 20.0
        assert store_settings.is_store_open is True
        assert store_settings.cod_enabled is True

    @pytest.mark.parametrize(
        ("distance_km", "expected_paise"),
        [
            (0.5, 2000),
            (5.0, 2000),    # tier boundary is inclusive
            (5.1, 4000),
            (10.0, 4000),   # tier boundary is inclusive
            (10.01, 6000),
            (19.9, 6000),
            (20.0, 6000),
        ],
    )
    def test_fee_for_distance_tiers(
        self, store_settings: StoreSettings, distance_km: float, expected_paise: int
    ) -> None:
        assert store_settings.fee_for_distance(distance_km) == expected_paise

    def test_slot_lookup(self, store_settings: StoreSettings) -> None:
        assert store_settings.slot_by_key("morning")["label"].startswith("Morning")
        assert store_settings.slot_by_key("midnight") is None


class TestOrderStateMachine:
    @pytest.mark.parametrize(
        ("current", "target"),
        [
            (OrderStatus.PLACED, OrderStatus.ACCEPTED),
            (OrderStatus.PLACED, OrderStatus.REJECTED),
            (OrderStatus.ACCEPTED, OrderStatus.PACKED),
            (OrderStatus.PACKED, OrderStatus.OUT_FOR_DELIVERY),
            (OrderStatus.OUT_FOR_DELIVERY, OrderStatus.DELIVERED),
            (OrderStatus.PENDING_PAYMENT, OrderStatus.PLACED),
        ],
    )
    def test_allowed_transitions(self, current: OrderStatus, target: OrderStatus) -> None:
        assert can_transition(current, target) is True

    @pytest.mark.parametrize(
        ("current", "target"),
        [
            (OrderStatus.PLACED, OrderStatus.DELIVERED),      # cannot skip the queue
            (OrderStatus.DELIVERED, OrderStatus.CANCELLED),   # terminal
            (OrderStatus.REJECTED, OrderStatus.ACCEPTED),     # terminal
            (OrderStatus.CANCELLED, OrderStatus.PLACED),      # terminal
            (OrderStatus.ACCEPTED, OrderStatus.OUT_FOR_DELIVERY),  # must be packed first
        ],
    )
    def test_forbidden_transitions(self, current: OrderStatus, target: OrderStatus) -> None:
        assert can_transition(current, target) is False
