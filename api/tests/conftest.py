"""Shared pytest fixtures.

Tests run against a real PostgreSQL database (`<db>_test`), created on demand,
because the schema uses JSONB and Postgres-specific constraints. Each test runs
inside a transaction that is rolled back afterwards, so tests stay isolated
without re-creating tables every time.
"""

from __future__ import annotations

import os
from collections.abc import Generator
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session, sessionmaker

os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("EMAIL_BACKEND", "memory")
os.environ.setdefault("WEB_BASE_URL", "http://localhost:3000")

from app.core.config import settings  # noqa: E402
from app.core.db import Base, get_db  # noqa: E402
from app.core.deps import (  # noqa: E402
    email_deliverer_provider,
    gateway_provider,
    geocoder_provider,
)
from app.core.security import hash_password  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import (  # noqa: E402
    Address,
    Cart,
    Category,
    Product,
    ProductVariant,
    StoreSettings,
    Unit,
    User,
    UserRole,
)
from app.services import email_service  # noqa: E402
from app.services.email_service import MemoryBackend  # noqa: E402
from app.services.geocoding import StaticGeocoder  # noqa: E402
from app.services.razorpay_gateway import FakeGateway  # noqa: E402


def _test_database_url() -> str:
    # render_as_string(hide_password=False) is required: str(URL) masks the password.
    url = make_url(settings.database_url)
    return url.set(database=f"{url.database}_test").render_as_string(hide_password=False)


def _ensure_test_database() -> None:
    """Create the test database if it does not exist yet."""
    url = make_url(_test_database_url())
    admin_url = url.set(database="postgres").render_as_string(hide_password=False)
    admin_engine = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with admin_engine.connect() as conn:
        exists = conn.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": url.database}
        ).scalar()
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{url.database}"'))
    admin_engine.dispose()


@pytest.fixture(scope="session")
def engine() -> Generator[Engine, None, None]:
    _ensure_test_database()
    test_engine = create_engine(_test_database_url(), pool_pre_ping=True)
    Base.metadata.drop_all(test_engine)
    Base.metadata.create_all(test_engine)
    yield test_engine
    test_engine.dispose()


@pytest.fixture
def db(engine: Engine) -> Generator[Session, None, None]:
    """A session wrapped in a transaction that is always rolled back.

    Savepoints are restarted after each inner commit so service code is free to
    call `db.commit()` without ending the outer test transaction.
    """
    connection = engine.connect()
    transaction = connection.begin()
    session_factory = sessionmaker(
        bind=connection,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    session = session_factory()

    @event.listens_for(session, "after_transaction_end")
    def _restart_savepoint(sess: Session, trans) -> None:  # pragma: no cover - plumbing
        if trans.nested and not trans._parent.nested:
            sess.begin_nested()

    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


#: Real Visakhapatnam localities with their approximate coordinates, chosen to
#: land in each delivery fee tier and on both sides of the 20 km radius.
#: Distances from the store at (17.7231, 83.3012):
#:   530020 Dwaraka Nagar  ~0.6 km   tier 1 (Rs 20)
#:   530017 MVP Colony     ~4.1 km   tier 1 (Rs 20)
#:   530046 Sagar Nagar    ~8.3 km   tier 2 (Rs 40)
#:   530026 Madhurawada   ~11.5 km   tier 3 (Rs 60)
#:   530040 Anandapuram   ~23.7 km   outside the radius
#:   531001 Anakapalle    ~32.0 km   outside the radius
VIZAG_POINTS: dict[str, tuple[float, float]] = {
    "530020": (17.7250, 83.3060),
    "530017": (17.7400, 83.3350),
    "530046": (17.7700, 83.3620),
    "530026": (17.8100, 83.3600),
    "530040": (17.9100, 83.4100),
    "531001": (17.6900, 83.0000),
}


@pytest.fixture
def static_geocoder() -> StaticGeocoder:
    """Deterministic geocoder: no network, no API key, known distances."""
    return StaticGeocoder(dict(VIZAG_POINTS))


@pytest.fixture(autouse=True)
def outbox() -> Generator[MemoryBackend, None, None]:
    """Collect emails instead of sending them, and reset between tests."""
    backend = MemoryBackend()
    email_service.set_backend(backend)
    yield backend
    email_service.set_backend(None)


@pytest.fixture
def email_deliverer(db: Session):
    """Deliver background emails against the test session.

    In production the deliverer opens its own session, because FastAPI closes the
    request session before background tasks run. Under test the rows only exist
    inside this transaction, so delivery has to use it.
    """

    def deliver(email_log_id: int) -> None:
        email_service.deliver(email_log_id, session=db)

    return deliver


@pytest.fixture
def fake_gateway() -> FakeGateway:
    """Payment gateway that never touches the network.

    Accepts `FakeGateway.VALID_SIGNATURE` and rejects everything else, so both
    branches of signature verification are exercised.
    """
    return FakeGateway()


@pytest.fixture
def client(
    db: Session,
    static_geocoder: StaticGeocoder,
    fake_gateway: FakeGateway,
    email_deliverer,
) -> Generator[TestClient, None, None]:
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[geocoder_provider] = lambda: static_geocoder
    app.dependency_overrides[gateway_provider] = lambda: fake_gateway
    app.dependency_overrides[email_deliverer_provider] = lambda: email_deliverer
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
    app.dependency_overrides.clear()


# --- Domain fixtures -------------------------------------------------------


@pytest.fixture
def store_settings(db: Session) -> StoreSettings:
    store = db.get(StoreSettings, 1)
    if store is None:
        store = StoreSettings(id=1)
        db.add(store)
        db.flush()
    return store


@pytest.fixture
def admin_user(db: Session) -> User:
    user = User(
        email="admin@example.com",
        name="Test Admin",
        password_hash=hash_password("Admin@12345"),
        role=UserRole.ADMIN,
    )
    db.add(user)
    db.flush()
    return user


@pytest.fixture
def customer(db: Session) -> User:
    user = User(
        email="shopper@example.com",
        name="Test Customer",
        phone="+919876543210",
        password_hash=hash_password("Customer@123"),
        role=UserRole.CUSTOMER,
    )
    db.add(user)
    db.flush()
    db.add(Cart(user_id=user.id))
    db.flush()
    return user


@pytest.fixture
def other_customer(db: Session) -> User:
    user = User(
        email="other@example.com",
        name="Other Customer",
        password_hash=hash_password("Customer@123"),
        role=UserRole.CUSTOMER,
    )
    db.add(user)
    db.flush()
    db.add(Cart(user_id=user.id))
    db.flush()
    return user


@pytest.fixture
def category(db: Session) -> Category:
    cat = Category(name="Mushrooms", slug="mushrooms", sort_order=10)
    db.add(cat)
    db.flush()
    return cat


@pytest.fixture
def product(db: Session, category: Category) -> Product:
    item = Product(
        name="Button Mushrooms",
        slug="button-mushrooms",
        category_id=category.id,
        short_description="Fresh white button mushrooms",
        is_active=True,
    )
    db.add(item)
    db.flush()
    return item


@pytest.fixture
def variant(db: Session, product: Product) -> ProductVariant:
    """200 g pack at Rs 45.00 with 50 in stock."""
    item = ProductVariant(
        product_id=product.id,
        label="200 g",
        sku="BUTTON-MUSHROOMS-200-G",
        unit=Unit.GRAM,
        unit_value=200,
        price_paise=4500,
        mrp_paise=5500,
        stock_qty=50,
    )
    db.add(item)
    db.flush()
    return item


@pytest.fixture
def variant_factory(db: Session, product: Product):
    """Build extra variants inline: variant_factory(price_paise=9900, stock_qty=3)."""
    counter = {"n": 0}

    def _make(**overrides) -> ProductVariant:
        counter["n"] += 1
        defaults = {
            "product_id": product.id,
            "label": f"pack {counter['n']}",
            "sku": f"TEST-SKU-{counter['n']}",
            "unit": Unit.GRAM,
            "unit_value": 500,
            "price_paise": 9900,
            "stock_qty": 20,
        }
        defaults.update(overrides)
        item = ProductVariant(**defaults)
        db.add(item)
        db.flush()
        return item

    return _make


@pytest.fixture
def address(db: Session, customer: User) -> Address:
    """A serviceable MVP Colony address, 4.2 km from the store."""
    item = Address(
        user_id=customer.id,
        label="Home",
        contact_name="Test Customer",
        contact_phone="+919876543210",
        line1="Flat 302, Sai Residency",
        area="MVP Colony",
        city="Visakhapatnam",
        state="Andhra Pradesh",
        pincode="530017",
        latitude=17.7400,
        longitude=83.3350,
        distance_km=4.2,
        is_serviceable=True,
        geocode_source="test",
        is_default=True,
    )
    db.add(item)
    db.flush()
    return item


@pytest.fixture
def tomorrow() -> date:
    return date.today() + timedelta(days=1)
