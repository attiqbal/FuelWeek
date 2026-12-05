"""Database models. SQLite by default; set DATABASE_URL for Postgres."""
from __future__ import annotations

import os
from datetime import date, datetime

from sqlalchemy import (JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer,
                        String, create_engine)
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


