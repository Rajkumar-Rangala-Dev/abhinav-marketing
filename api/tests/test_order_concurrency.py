"""Two customers, one pack left.

This is the test the row locking in `place_order` exists for, so it uses real
concurrent transactions rather than the rolled-back session the rest of the
suite shares. Everything it creates is committed and then cleaned up.
"""

from __future__ import annotations

import threading

import pytest
from sqlalchemy import delete, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from app.core.security import hash_password
from app.models import (
    Address,
    Cart,
    CartItem,
    Category,
    Order,
    OrderItem,
    OrderStatusEvent,
    Product,
    ProductVariant,
    Unit,
    User,
    UserRole,
)
from app.schemas.order import PlaceOrderRequest
from app.services import order_service
from app.services.pricing import available_slots
from app.services.settings_service import get_store_settings

SKU = "CONCURRENCY-LAST-PACK"
EMAILS = ("race-one@example.com", "race-two@example.com")


@pytest.fixture
def committed_world(engine: Engine):
    """One variant with a single pack in stock, and two customers ready to buy it."""
    Factory = sessionmaker(bind=engine, expire_on_commit=False)

    with Factory() as setup:
        get_store_settings(setup)

        category = Category(name="Race Category", slug="race-category")
        setup.add(category)
        setup.flush()

        product = Product(
            name="Last Pack Mushrooms", slug="last-pack-mushrooms", category_id=category.id
        )
        setup.add(product)
        setup.flush()

        variant = ProductVariant(
            product_id=product.id,
            label="1 kg",
            sku=SKU,
            unit=Unit.KILOGRAM,
            unit_value=1,
            price_paise=25000,
            stock_qty=1,          # the whole point
        )
        setup.add(variant)
        setup.flush()

        users: list[User] = []
        addresses: list[Address] = []
        for email in EMAILS:
            user = User(
                email=email,
                name="Race Customer",
                password_hash=hash_password("Customer@123"),
                role=UserRole.CUSTOMER,
            )
            setup.add(user)
            setup.flush()

            cart = Cart(user_id=user.id)
            setup.add(cart)
            setup.flush()
            setup.add(CartItem(cart_id=cart.id, variant_id=variant.id, qty=1))

            address = Address(
                user_id=user.id,
                label="Home",
                contact_name="Race Customer",
                contact_phone="+919876543210",
                line1="Flat 1, MVP Colony",
                city="Visakhapatnam",
                state="Andhra Pradesh",
                pincode="530017",
                latitude=17.74,
                longitude=83.335,
                distance_km=4.2,
                is_serviceable=True,
                is_default=True,
            )
            setup.add(address)
            setup.flush()

            users.append(user)
            addresses.append(address)

        slot = available_slots(get_store_settings(setup))[0].value
        setup.commit()

        world = {
            "variant_id": variant.id,
            "product_id": product.id,
            "category_id": category.id,
            "user_ids": [user.id for user in users],
            "address_ids": [address.id for address in addresses],
            "slot": slot,
        }

    yield world

    # --- Cleanup: this test commits, so it must leave the database as it was.
    with Factory() as teardown:
        order_ids = list(
            teardown.scalars(
                select(Order.id).where(Order.user_id.in_(world["user_ids"]))
            ).all()
        )
        if order_ids:
            teardown.execute(delete(OrderStatusEvent).where(OrderStatusEvent.order_id.in_(order_ids)))
            teardown.execute(delete(OrderItem).where(OrderItem.order_id.in_(order_ids)))
            teardown.execute(delete(Order).where(Order.id.in_(order_ids)))

        cart_ids = list(
            teardown.scalars(select(Cart.id).where(Cart.user_id.in_(world["user_ids"]))).all()
        )
        if cart_ids:
            teardown.execute(delete(CartItem).where(CartItem.cart_id.in_(cart_ids)))
            teardown.execute(delete(Cart).where(Cart.id.in_(cart_ids)))

        teardown.execute(delete(Address).where(Address.user_id.in_(world["user_ids"])))
        teardown.execute(delete(User).where(User.id.in_(world["user_ids"])))
        teardown.execute(delete(ProductVariant).where(ProductVariant.id == world["variant_id"]))
        teardown.execute(delete(Product).where(Product.id == world["product_id"]))
        teardown.execute(delete(Category).where(Category.id == world["category_id"]))
        teardown.commit()


def _attempt(engine: Engine, user_id: int, address_id: int, slot: str, barrier, results: list):
    """Place an order in its own transaction, starting at the same moment."""
    Factory = sessionmaker(bind=engine, expire_on_commit=False)
    with Factory() as session:
        user = session.get(User, user_id)
        assert user is not None
        payload = PlaceOrderRequest(
            address_id=address_id, delivery_slot=slot, payment_method="cod"
        )
        barrier.wait(timeout=10)
        try:
            order = order_service.place_order(session, user, payload)
            session.commit()
            results.append(("ok", order.order_number))
        except Exception as exc:  # noqa: BLE001 - the point is to record the failure
            session.rollback()
            results.append(("failed", type(exc).__name__))


def test_two_simultaneous_checkouts_cannot_oversell(
    engine: Engine, committed_world: dict
) -> None:
    results: list[tuple[str, str]] = []
    barrier = threading.Barrier(2)

    threads = [
        threading.Thread(
            target=_attempt,
            args=(
                engine,
                committed_world["user_ids"][index],
                committed_world["address_ids"][index],
                committed_world["slot"],
                barrier,
                results,
            ),
        )
        for index in range(2)
    ]

    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    outcomes = [outcome for outcome, _detail in results]
    assert len(results) == 2, f"both attempts should finish, got {results}"
    assert outcomes.count("ok") == 1, f"exactly one order should succeed, got {results}"
    assert outcomes.count("failed") == 1, f"the loser must be refused, got {results}"

    Factory = sessionmaker(bind=engine, expire_on_commit=False)
    with Factory() as check:
        variant = check.get(ProductVariant, committed_world["variant_id"])
        assert variant is not None
        assert variant.stock_qty == 0, "stock must not go negative"

        orders = check.scalars(
            select(Order).where(Order.user_id.in_(committed_world["user_ids"]))
        ).all()
        assert len(orders) == 1, "only one order may exist for the single pack"


def test_the_loser_gets_a_clear_out_of_stock_error(
    engine: Engine, committed_world: dict
) -> None:
    """The refused customer must be told why, not handed a 500."""
    from app.core.errors import ConflictError

    Factory = sessionmaker(bind=engine, expire_on_commit=False)

    # First customer takes the last pack.
    with Factory() as first:
        user = first.get(User, committed_world["user_ids"][0])
        assert user is not None
        order_service.place_order(
            first,
            user,
            PlaceOrderRequest(
                address_id=committed_world["address_ids"][0],
                delivery_slot=committed_world["slot"],
                payment_method="cod",
            ),
        )
        first.commit()

    # Second customer arrives a moment later.
    with Factory() as second:
        user = second.get(User, committed_world["user_ids"][1])
        assert user is not None
        with pytest.raises(ConflictError) as excinfo:
            order_service.place_order(
                second,
                user,
                PlaceOrderRequest(
                    address_id=committed_world["address_ids"][1],
                    delivery_slot=committed_world["slot"],
                    payment_method="cod",
                ),
            )
        second.rollback()

    assert excinfo.value.code == "item_unavailable"
    assert "sold out" in excinfo.value.message.lower()


def test_a_failed_attempt_leaves_no_partial_order(
    engine: Engine, committed_world: dict
) -> None:
    from app.core.errors import ConflictError

    Factory = sessionmaker(bind=engine, expire_on_commit=False)

    with Factory() as first:
        user = first.get(User, committed_world["user_ids"][0])
        assert user is not None
        order_service.place_order(
            first,
            user,
            PlaceOrderRequest(
                address_id=committed_world["address_ids"][0],
                delivery_slot=committed_world["slot"],
                payment_method="cod",
            ),
        )
        first.commit()

    with Factory() as second:
        user = second.get(User, committed_world["user_ids"][1])
        assert user is not None
        with pytest.raises(ConflictError):
            order_service.place_order(
                second,
                user,
                PlaceOrderRequest(
                    address_id=committed_world["address_ids"][1],
                    delivery_slot=committed_world["slot"],
                    payment_method="cod",
                ),
            )
        second.rollback()

    with Factory() as check:
        loser_orders = check.scalars(
            select(Order).where(Order.user_id == committed_world["user_ids"][1])
        ).all()
        assert loser_orders == []

        # The loser's cart is untouched, so they can try something else.
        cart = check.scalar(select(Cart).where(Cart.user_id == committed_world["user_ids"][1]))
        assert cart is not None
        items = check.scalars(select(CartItem).where(CartItem.cart_id == cart.id)).all()
        assert len(items) == 1


def test_sequential_orders_draw_stock_down_correctly(
    engine: Engine, committed_world: dict
) -> None:
    """Sanity check on the non-contended path: stock tracks the orders placed."""
    Factory = sessionmaker(bind=engine, expire_on_commit=False)

    with Factory() as session:
        variant = session.get(ProductVariant, committed_world["variant_id"])
        assert variant is not None
        variant.stock_qty = 5
        session.commit()

    for index in range(2):
        with Factory() as session:
            user = session.get(User, committed_world["user_ids"][index])
            assert user is not None
            order_service.place_order(
                session,
                user,
                PlaceOrderRequest(
                    address_id=committed_world["address_ids"][index],
                    delivery_slot=committed_world["slot"],
                    payment_method="cod",
                ),
            )
            session.commit()

    with Factory() as check:
        variant = check.get(ProductVariant, committed_world["variant_id"])
        assert variant is not None
        assert variant.stock_qty == 3
