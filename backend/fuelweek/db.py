"""Database models. SQLite by default; set DATABASE_URL for Postgres."""
from __future__ import annotations

import os
from datetime import date, datetime

from sqlalchemy import (JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer,
                        String, UniqueConstraint, create_engine)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_DB = f"sqlite:///{os.path.join(ROOT, 'data', 'fuelweek.db')}"


class Base(DeclarativeBase):
    pass


NUTRIENTS = ["energy_kj", "protein_g", "fat_g", "sat_fat_g", "carb_g", "sugars_g",
             "fibre_g", "sodium_mg"]


class Food(Base):
    """One AFCD food, values per 100 g (or per 100 mL for liquids)."""
    __tablename__ = "foods"
    key: Mapped[str] = mapped_column(String(32), primary_key=True)  # AFCD Public Food Key
    name: Mapped[str] = mapped_column(String(300), index=True)
    classification: Mapped[str | None] = mapped_column(String(64))
    source: Mapped[str] = mapped_column(String(64), default="AFCD")
    per: Mapped[str] = mapped_column(String(16), default="100 g")
    energy_kj: Mapped[float | None] = mapped_column(Float)
    protein_g: Mapped[float | None] = mapped_column(Float)
    fat_g: Mapped[float | None] = mapped_column(Float)
    sat_fat_g: Mapped[float | None] = mapped_column(Float)
    carb_g: Mapped[float | None] = mapped_column(Float)
    sugars_g: Mapped[float | None] = mapped_column(Float)
    fibre_g: Mapped[float | None] = mapped_column(Float)
    sodium_mg: Mapped[float | None] = mapped_column(Float)


class Measure(Base):
    """AUSNUT 2023 food measures (serving weights)."""
    __tablename__ = "measures"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ausnut_code: Mapped[str] = mapped_column(String(32), index=True)
    food_key: Mapped[str] = mapped_column(String(32), index=True)  # Public Food Key, shared with AFCD
    food_name: Mapped[str] = mapped_column(String(300), index=True)
    description: Mapped[str] = mapped_column(String(300))
    grams: Mapped[float] = mapped_column(Float)


class IngredientMap(Base):
    """Which AFCD food each planner ingredient resolved to at import time."""
    __tablename__ = "ingredient_map"
    ingredient: Mapped[str] = mapped_column(String(64), primary_key=True)
    food_key: Mapped[str] = mapped_column(ForeignKey("foods.key"))


class Product(Base):
    """Packaged product looked up by barcode."""
    __tablename__ = "products"
    barcode: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(300))
    brand: Mapped[str | None] = mapped_column(String(200))
    source: Mapped[str] = mapped_column(String(64))  # "label" or "Open Food Facts"
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    serving_g: Mapped[float | None] = mapped_column(Float)
    energy_kj: Mapped[float | None] = mapped_column(Float)
    protein_g: Mapped[float | None] = mapped_column(Float)
    fat_g: Mapped[float | None] = mapped_column(Float)
    sat_fat_g: Mapped[float | None] = mapped_column(Float)
    carb_g: Mapped[float | None] = mapped_column(Float)
    sugars_g: Mapped[float | None] = mapped_column(Float)
    fibre_g: Mapped[float | None] = mapped_column(Float)
    sodium_mg: Mapped[float | None] = mapped_column(Float)
    fetched_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    token: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    profile: Mapped[dict] = mapped_column(JSON)
    plus: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class LogEntry(Base):
    __tablename__ = "log_entries"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    day: Mapped[date] = mapped_column(Date, index=True)
    meal: Mapped[str] = mapped_column(String(16))
    food_key: Mapped[str | None] = mapped_column(String(32))
    barcode: Mapped[str | None] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(300))
    grams: Mapped[float] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String(120))
    nutrients: Mapped[dict] = mapped_column(JSON)


class Plan(Base):
    __tablename__ = "plans"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    start: Mapped[date] = mapped_column(Date, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    body: Mapped[dict] = mapped_column(JSON)


class WeatherCache(Base):
    __tablename__ = "weather_cache"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    fetched_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    body: Mapped[dict] = mapped_column(JSON)


# ------------------------------------------------------------------ shopping (lists, pantry, household)
class Household(Base):
    """People who shop together. Every user gets one of their own on first use; others join it
    with the invite code. New tables only, so existing databases need no migration."""
    __tablename__ = "households"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    invite_code: Mapped[str] = mapped_column(String(16), unique=True, index=True)
    store: Mapped[str] = mapped_column(String(32), default="woolworths")
    aisle_orders: Mapped[dict] = mapped_column(JSON, default=dict)  # store -> [aisle, ...]
    pantry_version: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class HouseholdMember(Base):
    __tablename__ = "household_members"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    household_id: Mapped[int] = mapped_column(ForeignKey("households.id"), index=True)
    name: Mapped[str | None] = mapped_column(String(60))


class ShoppingList(Base):
    """One household's list for one week (Monday start). Rebuilt from members' plans and the
    pantry whenever either changes; ticks, edits and own items survive a rebuild."""
    __tablename__ = "shopping_lists"
    __table_args__ = (UniqueConstraint("household_id", "week_start"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    household_id: Mapped[int] = mapped_column(ForeignKey("households.id"), index=True)
    week_start: Mapped[date] = mapped_column(Date)
    version: Mapped[int] = mapped_column(Integer, default=1)
    share_token: Mapped[str | None] = mapped_column(String(48), unique=True, index=True)
    built_from: Mapped[dict] = mapped_column(JSON, default=dict)  # {"plans": {user_id: plan_id}, "pantry": n}
    meta: Mapped[dict] = mapped_column(JSON, default=dict)  # shop_date, notes, staples, from_pantry
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ListItem(Base):
    __tablename__ = "list_items"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    list_id: Mapped[int] = mapped_column(ForeignKey("shopping_lists.id"), index=True)
    key: Mapped[str] = mapped_column(String(120))  # plan: "<ingredient>@<trip>", own: "own:<name>"
    kind: Mapped[str] = mapped_column(String(8))  # plan | own
    ingredient: Mapped[str | None] = mapped_column(String(64))
    trip: Mapped[str] = mapped_column(String(10))  # date of the shop it belongs to
    label: Mapped[str] = mapped_column(String(200))
    aisle: Mapped[str] = mapped_column(String(40))
    user_aisle: Mapped[str | None] = mapped_column(String(40))
    search: Mapped[str] = mapped_column(String(120), default="")
    unit: Mapped[str] = mapped_column(String(8), default="g")  # g | mL | item
    need: Mapped[float] = mapped_column(Float, default=0)  # as bought, from the plan (after pantry)
    extra: Mapped[float] = mapped_column(Float, default=0)  # added by hand, same unit
    extra_texts: Mapped[list] = mapped_column(JSON, default=list)  # hand-added amounts that don't convert
    packs: Mapped[int | None] = mapped_column(Integer)
    pack_name: Mapped[str | None] = mapped_column(String(40))
    pack_g: Mapped[float | None] = mapped_column(Float)
    buy_as: Mapped[str | None] = mapped_column(String(40))  # "raw", "dry", "with peel"
    approx: Mapped[bool] = mapped_column(Boolean, default=False)  # as-bought weight is an estimate
    text: Mapped[str] = mapped_column(String(160), default="")
    qty_override: Mapped[str | None] = mapped_column(String(80))
    meals: Mapped[list] = mapped_column(JSON, default=list)
    note: Mapped[str | None] = mapped_column(String(300))
    user_note: Mapped[str | None] = mapped_column(String(300))
    keeps_days: Mapped[int | None] = mapped_column(Integer)
    last_used: Mapped[str | None] = mapped_column(String(10))
    checked: Mapped[bool] = mapped_column(Boolean, default=False)
    checked_by: Mapped[int | None] = mapped_column(Integer)
    checked_at: Mapped[datetime | None] = mapped_column(DateTime)
    bought_need: Mapped[float | None] = mapped_column(Float)  # need at the time it was ticked
    removed: Mapped[bool] = mapped_column(Boolean, default=False)
    stale: Mapped[bool] = mapped_column(Boolean, default=False)  # bought, then the plan stopped needing it
    added_by: Mapped[int | None] = mapped_column(Integer)
    position: Mapped[int] = mapped_column(Integer, default=0)


class PantryItem(Base):
    """Food the household has. staple = always in the house (never listed).
    amount is as bought (g, mL or items); None = "some", which is never counted against a plan."""
    __tablename__ = "pantry_items"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    household_id: Mapped[int] = mapped_column(ForeignKey("households.id"), index=True)
    ingredient: Mapped[str | None] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(120))
    amount: Mapped[float | None] = mapped_column(Float)
    unit: Mapped[str] = mapped_column(String(8), default="g")
    staple: Mapped[bool] = mapped_column(Boolean, default=False)
    available_from: Mapped[date | None] = mapped_column(Date)
    expires_on: Mapped[date | None] = mapped_column(Date)
    source: Mapped[str] = mapped_column(String(16), default="manual")  # manual | leftover
    from_item_id: Mapped[int | None] = mapped_column(Integer)  # the ticked list line a leftover came from
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class PantryUse(Base):
    """How much of a pantry item a week's list counts on. Finalised (taken off the pantry)
    once that week is over."""
    __tablename__ = "pantry_uses"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    list_id: Mapped[int] = mapped_column(ForeignKey("shopping_lists.id"), index=True)
    pantry_id: Mapped[int] = mapped_column(ForeignKey("pantry_items.id"), index=True)
    amount: Mapped[float] = mapped_column(Float)


class Price(Base):
    """A price the household entered (what they paid). The only price source: Australian
    supermarkets publish no price API (ACCC recommended one in March 2025)."""
    __tablename__ = "prices"
    __table_args__ = (UniqueConstraint("household_id", "key", "store"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    household_id: Mapped[int] = mapped_column(ForeignKey("households.id"), index=True)
    key: Mapped[str] = mapped_column(String(120))  # ingredient, or "own:<name>"
    store: Mapped[str] = mapped_column(String(32))
    cents_per_unit: Mapped[float] = mapped_column(Float)
    unit: Mapped[str] = mapped_column(String(8))  # pack | g | mL | item
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class AppliedOp(Base):
    """Client op ids already applied to a list, so an offline queue can be replayed safely."""
    __tablename__ = "applied_list_ops"
    __table_args__ = (UniqueConstraint("list_id", "op_id"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    list_id: Mapped[int] = mapped_column(Integer, index=True)
    op_id: Mapped[str] = mapped_column(String(64))
    at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


_engines: dict[str, object] = {}


def get_engine(url: str | None = None):
    url = url or os.environ.get("DATABASE_URL", DEFAULT_DB)
    if url not in _engines:
        if url.startswith("sqlite:///"):
            os.makedirs(os.path.dirname(url[len("sqlite:///"):]) or ".", exist_ok=True)
        _engines[url] = create_engine(url, future=True)
        Base.metadata.create_all(_engines[url])
    return _engines[url]


def session_factory(url: str | None = None):
    return sessionmaker(bind=get_engine(url), expire_on_commit=False, future=True)


