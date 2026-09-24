"""Seed the database with store settings, an admin account and a starter catalog.

Idempotent: safe to run repeatedly. Existing rows are matched by slug / sku /
email and updated in place rather than duplicated.

    python -m app.seed                  # settings + admin + catalog
    python -m app.seed --demo           # also creates a demo customer + address
    python -m app.seed --only-if-empty  # first boot only; see below

`--only-if-empty` does nothing once a catalog exists. It is there for platforms
that give no shell access, where seeding has to happen from the start command.
Running the plain seed on every boot would be wrong: it re-applies the prices,
names and descriptions in this file, silently undoing anything the shop owner
edited in the admin console, and re-activates products they had hidden.
"""

from __future__ import annotations

import argparse
from typing import Any

from slugify import slugify
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings as app_settings
from app.core.db import SessionLocal
from app.core.security import hash_password
from app.models import (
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

PLACEHOLDER = {
    "mushrooms": "/placeholders/mushroom.svg",
    "corn": "/placeholders/corn.svg",
    "milk-dairy": "/placeholders/dairy.svg",
    "ghee-butter": "/placeholders/ghee.svg",
    "combos": "/placeholders/combo.svg",
}

CATEGORIES: list[dict[str, Any]] = [
    {
        "name": "Mushrooms",
        "slug": "mushrooms",
        "description": "Farm-fresh mushrooms, picked and packed the same morning.",
        "sort_order": 10,
    },
    {
        "name": "Corn",
        "slug": "corn",
        "description": "Sweet corn cobs, kernels and tender baby corn.",
        "sort_order": 20,
    },
    {
        "name": "Milk & Dairy",
        "slug": "milk-dairy",
        "description": "Daily fresh milk, curd, paneer and buttermilk.",
        "sort_order": 30,
    },
    {
        "name": "Ghee & Butter",
        "slug": "ghee-butter",
        "description": "Traditionally prepared cow ghee and fresh white butter.",
        "sort_order": 40,
    },
    {
        "name": "Combos",
        "slug": "combos",
        "description": "Value packs that cover the week's essentials.",
        "sort_order": 50,
    },
]

# price/mrp are in rupees here for readability and converted to paise on insert.
PRODUCTS: list[dict[str, Any]] = [
    # ---- Mushrooms --------------------------------------------------------
    {
        "name": "Button Mushrooms",
        "category": "mushrooms",
        "short_description": "Fresh white button mushrooms, firm and clean.",
        "description": (
            "Our best-selling mushroom. Mild flavour that works in curries, fried rice, "
            "pizza and soups. Harvested locally and delivered within hours of packing, "
            "so the caps stay closed and white. Keep refrigerated and use within 3 days."
        ),
        "origin": "Local farms, Visakhapatnam district",
        "is_featured": True,
        "variants": [
            {"label": "200 g", "unit": Unit.GRAM, "unit_value": 200, "price": 45, "mrp": 55, "stock": 60},
            {"label": "500 g", "unit": Unit.GRAM, "unit_value": 500, "price": 99, "mrp": 120, "stock": 40},
            {"label": "1 kg", "unit": Unit.KILOGRAM, "unit_value": 1, "price": 180, "mrp": 220, "stock": 20},
        ],
    },
    {
        "name": "Oyster Mushrooms",
        "category": "mushrooms",
        "short_description": "Delicate, velvety mushrooms with a subtle seafood note.",
        "description": (
            "Grey oyster mushrooms grown on paddy straw. Tender texture, cooks in minutes, "
            "excellent in stir-fries, pepper fry and biryani. High in protein and fibre."
        ),
        "origin": "Local farms, Anakapalli",
        "is_featured": True,
        "variants": [
            {"label": "200 g", "unit": Unit.GRAM, "unit_value": 200, "price": 60, "mrp": 75, "stock": 35},
            {"label": "500 g", "unit": Unit.GRAM, "unit_value": 500, "price": 135, "mrp": 160, "stock": 18},
        ],
    },
    {
        "name": "Milky Mushrooms",
        "category": "mushrooms",
        "short_description": "Thick, meaty milky-white mushrooms that hold their shape.",
        "description": (
            "Calocybe indica, grown in the coastal climate this variety loves. Stays firm "
            "when cooked, so it is the right pick for gravies and tandoori preparations."
        ),
        "origin": "Local farms, Visakhapatnam district",
        "variants": [
            {"label": "200 g", "unit": Unit.GRAM, "unit_value": 200, "price": 55, "mrp": 70, "stock": 30},
            {"label": "500 g", "unit": Unit.GRAM, "unit_value": 500, "price": 125, "mrp": 150, "stock": 15},
        ],
    },
    {
        "name": "Shiitake Mushrooms",
        "category": "mushrooms",
        "short_description": "Deep umami flavour, prized in Asian cooking.",
        "description": (
            "Cultivated shiitake with a rich, smoky depth. A small quantity transforms "
            "broths, noodles and rice. Stems can be simmered for stock."
        ),
        "origin": "Contract farm, Araku Valley",
        "variants": [
            {"label": "100 g", "unit": Unit.GRAM, "unit_value": 100, "price": 150, "mrp": 180, "stock": 12},
            {"label": "250 g", "unit": Unit.GRAM, "unit_value": 250, "price": 340, "mrp": 400, "stock": 6},
        ],
    },
    {
        "name": "Ready-to-Cook Mushroom Slices",
        "category": "mushrooms",
        "short_description": "Washed, sliced button mushrooms. Straight into the pan.",
        "description": (
            "Cleaned and evenly sliced the same morning, sealed in a food-grade tray. "
            "Saves you the prep on a weekday. Use the day of delivery for best texture."
        ),
        "variants": [
            {"label": "200 g", "unit": Unit.GRAM, "unit_value": 200, "price": 65, "mrp": 80, "stock": 25},
        ],
    },
    # ---- Corn -------------------------------------------------------------
    {
        "name": "Sweet Corn Cobs",
        "category": "corn",
        "short_description": "Tender, milky-sweet cobs with the husk on.",
        "description": (
            "Picked young so the kernels stay juicy. Boil, steam or roast over a flame. "
            "The husk is left on to keep the cob from drying out in transit."
        ),
        "origin": "Local farms, Visakhapatnam district",
        "is_featured": True,
        "variants": [
            {"label": "2 pieces", "unit": Unit.PIECE, "unit_value": 2, "price": 40, "mrp": 50, "stock": 50},
            {"label": "4 pieces", "unit": Unit.PIECE, "unit_value": 4, "price": 75, "mrp": 95, "stock": 30},
        ],
    },
    {
        "name": "Sweet Corn Kernels",
        "category": "corn",
        "short_description": "De-cobbed sweet corn, ready for salads and soups.",
        "description": (
            "Kernels stripped from fresh cobs and packed the same day. No preservatives, "
            "no added sugar. Refrigerate and use within two days, or freeze."
        ),
        "variants": [
            {"label": "250 g", "unit": Unit.GRAM, "unit_value": 250, "price": 45, "mrp": 55, "stock": 40},
            {"label": "500 g", "unit": Unit.GRAM, "unit_value": 500, "price": 85, "mrp": 105, "stock": 25},
        ],
    },
    {
        "name": "Baby Corn",
        "category": "corn",
        "short_description": "Crisp, tender baby corn, peeled and trimmed.",
        "description": (
            "Harvested before pollination, so the whole cob is edible and sweet. "
            "Perfect for manchurian, pepper salt and stir-fries."
        ),
        "variants": [
            {"label": "200 g", "unit": Unit.GRAM, "unit_value": 200, "price": 50, "mrp": 65, "stock": 30},
            {"label": "400 g", "unit": Unit.GRAM, "unit_value": 400, "price": 95, "mrp": 120, "stock": 18},
        ],
    },
    # ---- Milk & Dairy -----------------------------------------------------
    {
        "name": "Full Cream Milk",
        "category": "milk-dairy",
        "short_description": "Rich 6% fat milk, pasteurised and chilled.",
        "description": (
            "Collected from local dairy farmers every morning and evening, pasteurised "
            "and pouched the same day. Ideal for coffee, sweets and curd setting."
        ),
        "is_featured": True,
        "variants": [
            {"label": "500 ml", "unit": Unit.MILLILITRE, "unit_value": 500, "price": 34, "stock": 120},
            {"label": "1 litre", "unit": Unit.LITRE, "unit_value": 1, "price": 66, "stock": 90},
        ],
    },
    {
        "name": "Toned Milk",
        "category": "milk-dairy",
        "short_description": "Everyday 3% fat milk for tea and cooking.",
        "description": (
            "Lighter than full cream, same freshness. The default choice for daily tea, "
            "coffee and porridge."
        ),
        "variants": [
            {"label": "500 ml", "unit": Unit.MILLILITRE, "unit_value": 500, "price": 28, "stock": 120},
            {"label": "1 litre", "unit": Unit.LITRE, "unit_value": 1, "price": 54, "stock": 90},
        ],
    },
    {
        "name": "Fresh Curd",
        "category": "milk-dairy",
        "short_description": "Thick, mildly set curd in a food-grade tub.",
        "description": (
            "Set fresh each morning from full cream milk. Thick enough to spoon, not sour. "
            "Great for perugu annam, raita and lassi."
        ),
        "is_featured": True,
        "variants": [
            {"label": "400 g", "unit": Unit.GRAM, "unit_value": 400, "price": 35, "stock": 80},
            {"label": "1 kg", "unit": Unit.KILOGRAM, "unit_value": 1, "price": 80, "stock": 45},
        ],
    },
    {
        "name": "Fresh Paneer",
        "category": "milk-dairy",
        "short_description": "Soft, unsalted paneer made this morning.",
        "description": (
            "Pressed from full cream milk with no starch or binders, which is why it stays "
            "soft after cooking. Keep chilled and use within two days."
        ),
        "is_featured": True,
        "variants": [
            {"label": "200 g", "unit": Unit.GRAM, "unit_value": 200, "price": 95, "mrp": 110, "stock": 40},
            {"label": "500 g", "unit": Unit.GRAM, "unit_value": 500, "price": 225, "mrp": 260, "stock": 20},
        ],
    },
    {
        "name": "Spiced Buttermilk",
        "category": "milk-dairy",
        "short_description": "Light majjiga with curry leaf, ginger and green chilli.",
        "description": (
            "Churned thin from fresh curd and seasoned lightly. Chilled, ready to drink, "
            "and exactly what a Vizag afternoon calls for."
        ),
        "variants": [
            {"label": "500 ml", "unit": Unit.MILLILITRE, "unit_value": 500, "price": 20, "stock": 60},
            {"label": "1 litre", "unit": Unit.LITRE, "unit_value": 1, "price": 35, "stock": 40},
        ],
    },
    {
        "name": "Fresh Cream",
        "category": "milk-dairy",
        "short_description": "25% fat dairy cream for gravies and desserts.",
        "description": (
            "Separated from fresh full cream milk. Whips reasonably and enriches curries "
            "without splitting."
        ),
        "variants": [
            {"label": "200 ml", "unit": Unit.MILLILITRE, "unit_value": 200, "price": 65, "mrp": 75, "stock": 25},
        ],
    },
    {
        "name": "Sweet Lassi",
        "category": "milk-dairy",
        "short_description": "Chilled sweet lassi, blended fresh daily.",
        "description": "Fresh curd, a little sugar, nothing else. Served chilled in a sealed bottle.",
        "variants": [
            {"label": "200 ml", "unit": Unit.MILLILITRE, "unit_value": 200, "price": 25, "stock": 50},
            {"label": "500 ml", "unit": Unit.MILLILITRE, "unit_value": 500, "price": 55, "stock": 30},
        ],
    },
    # ---- Ghee & Butter ----------------------------------------------------
    {
        "name": "Pure Cow Ghee",
        "category": "ghee-butter",
        "short_description": "Bilona-style ghee with a deep, nutty aroma.",
        "description": (
            "Made the slow way: curd is churned to butter, then simmered to ghee in small "
            "batches. Grainy texture and a strong aroma are the signs of the real thing."
        ),
        "is_featured": True,
        "variants": [
            {"label": "200 ml", "unit": Unit.MILLILITRE, "unit_value": 200, "price": 190, "mrp": 230, "stock": 30},
            {"label": "500 ml", "unit": Unit.MILLILITRE, "unit_value": 500, "price": 460, "mrp": 550, "stock": 20},
            {"label": "1 litre", "unit": Unit.LITRE, "unit_value": 1, "price": 890, "mrp": 1050, "stock": 10},
        ],
    },
    {
        "name": "Fresh White Butter",
        "category": "ghee-butter",
        "short_description": "Unsalted makhan churned from cream.",
        "description": (
            "Soft, unsalted white butter. Spread it on hot rotis or use it to make your "
            "own ghee at home."
        ),
        "variants": [
            {"label": "200 g", "unit": Unit.GRAM, "unit_value": 200, "price": 120, "stock": 25},
            {"label": "500 g", "unit": Unit.GRAM, "unit_value": 500, "price": 280, "mrp": 320, "stock": 12},
        ],
    },
    # ---- Combos -----------------------------------------------------------
    {
        "name": "Breakfast Essentials Combo",
        "category": "combos",
        "short_description": "1 L toned milk, 400 g curd and 200 g paneer.",
        "description": (
            "The three things most kitchens run out of first, bundled at a better price "
            "than buying them separately."
        ),
        "is_featured": True,
        "variants": [
            {"label": "1 pack", "unit": Unit.PACKET, "unit_value": 1, "price": 155, "mrp": 184, "stock": 25},
        ],
    },
    {
        "name": "Mushroom & Corn Combo",
        "category": "combos",
        "short_description": "500 g button mushrooms with 500 g sweet corn kernels.",
        "description": "Our two most popular items together, enough for a family dinner and then some.",
        "variants": [
            {"label": "1 pack", "unit": Unit.PACKET, "unit_value": 1, "price": 165, "mrp": 184, "stock": 20},
        ],
    },
]


def _sku(product_name: str, label: str) -> str:
    return slugify(f"{product_name}-{label}").upper()[:60]


def seed_settings(db: Session) -> StoreSettings:
    store = db.get(StoreSettings, 1)
    if store is None:
        store = StoreSettings(id=1)
        db.add(store)
        db.flush()
        print("  settings   created default store settings")
    else:
        print("  settings   already present, left untouched")

    # Keep identity fields aligned with the environment on every run.
    store.store_name = app_settings.store_name
    store.store_email = app_settings.store_email
    store.store_phone = app_settings.store_phone
    return store


#: The password baked into the defaults for local development. It is published in
#: the docs and in this file, so it must never reach a live shop.
INSECURE_DEFAULT_PASSWORD = "Admin@12345"


def _check_admin_password() -> None:
    """Stop a production seed from creating an admin anyone could sign in as.

    Without this, running `python -m app.seed` on a fresh production database
    quietly creates a full-access account with a password published in the
    repository.
    """
    if app_settings.environment != "production":
        return

    password = app_settings.seed_admin_password
    if password == INSECURE_DEFAULT_PASSWORD:
        raise SystemExit(
            "Refusing to seed: SEED_ADMIN_PASSWORD is still the development default.\n"
            "Set a strong SEED_ADMIN_PASSWORD before seeding a production database.\n"
            '  python -c "import secrets; print(secrets.token_urlsafe(18))"'
        )
    if len(password) < 12:
        raise SystemExit(
            "Refusing to seed: SEED_ADMIN_PASSWORD is shorter than 12 characters.\n"
            "This account can see every order and change every price. Use a long one."
        )


def seed_admin(db: Session) -> User:
    _check_admin_password()

    email = app_settings.seed_admin_email.lower()
    admin = db.scalar(select(User).where(User.email == email))
    if admin is None:
        admin = User(
            email=email,
            name=app_settings.seed_admin_name,
            password_hash=hash_password(app_settings.seed_admin_password),
            role=UserRole.ADMIN,
            is_active=True,
        )
        db.add(admin)
        db.flush()
        print(f"  admin      created {email}")
    else:
        admin.role = UserRole.ADMIN
        admin.is_active = True
        print(f"  admin      {email} already exists, role confirmed")
    return admin


def seed_catalog(db: Session) -> tuple[int, int]:
    category_by_slug: dict[str, Category] = {}
    for payload in CATEGORIES:
        category = db.scalar(select(Category).where(Category.slug == payload["slug"]))
        if category is None:
            category = Category(**payload, image_url=PLACEHOLDER.get(payload["slug"]))
            db.add(category)
            db.flush()
        else:
            category.name = payload["name"]
            category.description = payload["description"]
            category.sort_order = payload["sort_order"]
            category.is_active = True
        category_by_slug[payload["slug"]] = category

    products_touched = 0
    variants_touched = 0

    for index, payload in enumerate(PRODUCTS):
        category = category_by_slug[payload["category"]]
        slug = slugify(payload["name"])
        product = db.scalar(select(Product).where(Product.slug == slug))
        if product is None:
            product = Product(slug=slug)
            db.add(product)

        product.name = payload["name"]
        product.category_id = category.id
        product.short_description = payload.get("short_description")
        product.description = payload.get("description")
        product.origin = payload.get("origin")
        product.image_url = product.image_url or PLACEHOLDER.get(payload["category"])
        product.is_active = True
        product.is_featured = bool(payload.get("is_featured"))
        product.sort_order = index * 10
        db.flush()
        products_touched += 1

        for v_index, variant_payload in enumerate(payload["variants"]):
            sku = _sku(payload["name"], variant_payload["label"])
            variant = db.scalar(select(ProductVariant).where(ProductVariant.sku == sku))
            if variant is None:
                variant = ProductVariant(sku=sku, product_id=product.id)
                db.add(variant)
                variant.stock_qty = int(variant_payload["stock"])

            variant.product_id = product.id
            variant.label = variant_payload["label"]
            variant.unit = variant_payload["unit"]
            variant.unit_value = variant_payload["unit_value"]
            variant.price_paise = int(round(variant_payload["price"] * 100))
            variant.mrp_paise = (
                int(round(variant_payload["mrp"] * 100)) if variant_payload.get("mrp") else None
            )
            variant.image_url = variant.image_url or product.image_url
            variant.is_active = True
            variant.sort_order = v_index * 10
            variants_touched += 1

    db.flush()
    return products_touched, variants_touched


def seed_demo_customer(db: Session) -> User:
    email = "customer@example.com"
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        user = User(
            email=email,
            name="Demo Customer",
            phone="+919876543210",
            password_hash=hash_password("Customer@123"),
            role=UserRole.CUSTOMER,
        )
        db.add(user)
        db.flush()
        db.add(Cart(user_id=user.id))
        print(f"  demo       created {email} / Customer@123")
    else:
        print(f"  demo       {email} already exists")

    existing = db.scalar(select(Address).where(Address.user_id == user.id))
    if existing is None:
        db.add(
            Address(
                user_id=user.id,
                label="Home",
                contact_name="Demo Customer",
                contact_phone="+919876543210",
                line1="Flat 302, Sai Residency",
                line2="Beach Road",
                area="MVP Colony",
                city="Visakhapatnam",
                state="Andhra Pradesh",
                pincode="530017",
                latitude=17.7400,
                longitude=83.3350,
                distance_km=4.2,
                is_serviceable=True,
                geocode_source="seed",
                is_default=True,
            )
        )
        print("  demo       added a serviceable MVP Colony address")
    return user


def catalog_is_empty(db: Session) -> bool:
    """True when no products exist, i.e. this database has never been seeded."""
    return not db.scalar(select(func.count()).select_from(Product))


def run(*, include_demo: bool = False, only_if_empty: bool = False) -> None:
    if only_if_empty:
        with SessionLocal() as db:
            if not catalog_is_empty(db):
                print("Catalog already present; leaving it alone (--only-if-empty).")
                return

    print("Seeding Abhinav Marketing database")
    with SessionLocal() as db:
        seed_settings(db)
        seed_admin(db)
        products, variants = seed_catalog(db)
        print(f"  catalog    {len(CATEGORIES)} categories, {products} products, {variants} variants")
        if include_demo:
            seed_demo_customer(db)
        db.commit()

    print("\nDone.")
    # Never echo the password outside development: seed output ends up in deploy
    # logs, which are far more widely readable than the environment itself.
    if app_settings.environment == "production":
        print(f"  Admin login: {app_settings.seed_admin_email} (password as configured)")
        print("  Sign in and change it now if this is a fresh install.")
    else:
        print(
            f"  Admin login: {app_settings.seed_admin_email} "
            f"/ {app_settings.seed_admin_password}"
        )
    if include_demo:
        print("  Customer login: customer@example.com / Customer@123")
    print("  Product images are branded placeholders; replace them from the admin console.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed the Abhinav Marketing database")
    parser.add_argument(
        "--demo",
        action="store_true",
        help="also create a demo customer with a serviceable Visakhapatnam address",
    )
    parser.add_argument(
        "--only-if-empty",
        action="store_true",
        help=(
            "do nothing if any product already exists. For first-boot seeding on "
            "hosts with no shell, where this runs on every restart."
        ),
    )
    args = parser.parse_args()
    run(include_demo=args.demo, only_if_empty=args.only_if_empty)


if __name__ == "__main__":
    main()
