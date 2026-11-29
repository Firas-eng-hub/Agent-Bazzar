"""The 3 fixed shops of ADR 0003 and their listings. Runs once on an empty DB."""

from decimal import Decimal as D
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.orm import Listing, Shop


def shops() -> list[Shop]:
    return [
        Shop(
            id="techzone",
            name="TechZone",
            rating=4.2,
            delivery_days=3,
            agent_app_id="seller-techzone",
            persona="Aggressive: answers fast, concedes small discounts quickly, then holds firm.",
        ),
        Shop(
            id="medina",
            name="Medina",
            rating=4.5,
            delivery_days=5,
            agent_app_id="seller-medina",
            persona="Enjoys haggling: starts high, concedes in steps, loves a bit of banter.",
        ),
        Shop(
            id="premium",
            name="Premium",
            rating=4.8,
            delivery_days=1,
            agent_app_id="seller-premium",
            persona="Gives few discounts; stresses next-day shipping and warranty.",
        ),
    ]


def _l(
    id: str,
    shop: str,
    title: str,
    cat: str,
    specs: dict[str, Any],
    price: str,
    floor: str,
    stock: int,
) -> Listing:
    return Listing(
        id=id,
        shop_id=shop,
        title=title,
        category=cat,
        specs=specs,
        list_price=D(price),
        floor_price=D(floor),
        stock=stock,
    )


def listings() -> list[Listing]:
    return [
        _l(
            "tz-t14",
            "techzone",
            "Lenovo ThinkPad T14 (used)",
            "laptops",
            {"ramGb": 16, "storageGb": 512, "condition": "used"},
            "1490",
            "1250",
            3,
        ),
        _l(
            "tz-lat5420",
            "techzone",
            "Dell Latitude 5420 (used)",
            "laptops",
            {"ramGb": 16, "storageGb": 256, "condition": "used"},
            "1390",
            "1180",
            2,
        ),
        _l(
            "tz-a55",
            "techzone",
            "Samsung Galaxy A55",
            "phones",
            {"ramGb": 8, "storageGb": 256, "condition": "new"},
            "1290",
            "1150",
            5,
        ),
        _l(
            "md-840g8",
            "medina",
            "HP EliteBook 840 G8 (used)",
            "laptops",
            {"ramGb": 16, "storageGb": 512, "condition": "used"},
            "1650",
            "1300",
            2,
        ),
        _l(
            "md-ideapad5",
            "medina",
            "Lenovo IdeaPad 5",
            "laptops",
            {"ramGb": 8, "storageGb": 512, "condition": "new"},
            "1100",
            "900",
            4,
        ),
        _l(
            "md-xm4",
            "medina",
            "Sony WH-1000XM4",
            "headphones",
            {"condition": "new", "wireless": True},
            "690",
            "520",
            6,
        ),
        _l(
            "pr-mba-m1",
            "premium",
            "Apple MacBook Air M1 (refurbished)",
            "laptops",
            {"ramGb": 16, "storageGb": 256, "condition": "refurbished"},
            "1890",
            "1700",
            2,
        ),
        _l(
            "pr-xps13",
            "premium",
            "Dell XPS 13 (refurbished)",
            "laptops",
            {"ramGb": 16, "storageGb": 512, "condition": "refurbished"},
            "1750",
            "1550",
            1,
        ),
        _l(
            "pr-qc45",
            "premium",
            "Bose QuietComfort 45",
            "headphones",
            {"condition": "new", "wireless": True},
            "790",
            "700",
            3,
        ),
    ]


async def seed(session: AsyncSession) -> None:
    if (await session.scalars(select(Shop).limit(1))).first() is not None:
        return
    session.add_all(shops())
    await session.flush()
    session.add_all(listings())
    await session.commit()
