from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.adapters.db import Base


class Shop(Base):
    __tablename__ = "shops"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    persona: Mapped[str] = mapped_column(String(300))
    rating: Mapped[float] = mapped_column(Float)
    delivery_days: Mapped[int] = mapped_column(Integer)
    agent_app_id: Mapped[str] = mapped_column(String(64))  # Dapr app-id of its seller-agent


class Listing(Base):
    __tablename__ = "listings"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    shop_id: Mapped[str] = mapped_column(ForeignKey("shops.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(32), index=True)
    specs: Mapped[dict[str, Any]] = mapped_column(JSON)
    list_price: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    # SECRET: never returned by the public API, never put in events or logs.
    floor_price: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    stock: Mapped[int] = mapped_column(Integer)


class Reservation(Base):
    """One unit of a listing held for an escrow (idempotency key = escrow_id)."""

    __tablename__ = "reservations"
    escrow_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    listing_id: Mapped[str] = mapped_column(ForeignKey("listings.id"), index=True)
    state: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
