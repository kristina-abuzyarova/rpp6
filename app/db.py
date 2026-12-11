import enum
import os
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint, DateTime, Enum, ForeignKey, Integer,
    Numeric, String, UniqueConstraint, select,
)
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

DATABASE_URL = os.environ["DATABASE_URL"]
engine = create_async_engine(DATABASE_URL, echo=True)
Session = async_sessionmaker(engine, expire_on_commit=False)


class RentalStatus(str, enum.Enum):
    BOOKED = "BOOKED"
    ACTIVE = "ACTIVE"
    RETURNED = "RETURNED"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class Base(DeclarativeBase):
    pass


class StationRow(Base):
    __tablename__ = "stations"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    address: Mapped[str] = mapped_column(String(300))


class ScooterRow(Base):
    __tablename__ = "scooters"
    __table_args__ = (CheckConstraint("price_per_hour >= 0"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    station_id: Mapped[int] = mapped_column(ForeignKey("stations.id"), index=True)
    model: Mapped[str] = mapped_column(String(200))
    price_per_hour: Mapped[Decimal] = mapped_column(Numeric(10, 2))


class RentalRow(Base):
    __tablename__ = "rentals"
    __table_args__ = (CheckConstraint("total >= 0"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    station_id: Mapped[int] = mapped_column(ForeignKey("stations.id"))
    customer_name: Mapped[str] = mapped_column(String(200))
    delivery_address: Mapped[str] = mapped_column(String(300))
    status: Mapped[RentalStatus] = mapped_column(Enum(RentalStatus), index=True)
    cancel_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    total: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True
    )


class RentalItemRow(Base):
    __tablename__ = "rental_items"
    __table_args__ = (
        UniqueConstraint("rental_id", "scooter_id"),
        CheckConstraint("hours BETWEEN 1 AND 24"),
        CheckConstraint("price >= 0"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    rental_id: Mapped[int] = mapped_column(ForeignKey("rentals.id", ondelete="CASCADE"), index=True)
    scooter_id: Mapped[int] = mapped_column(ForeignKey("scooters.id"))
    hours: Mapped[int] = mapped_column(Integer)
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))


async def create_tables():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def _one(model, key):
    async with Session() as session:
        return await session.get(model, key)


async def get_station(id: int):
    return await _one(StationRow, id)


async def get_scooter(id: int):
    return await _one(ScooterRow, id)


async def get_rental(id: int):
    return await _one(RentalRow, id)


async def _rows(statement):
    async with Session() as session:
        return list((await session.scalars(statement)).all())


async def get_items(rental_id: int):
    return await _rows(
        select(RentalItemRow).where(RentalItemRow.rental_id == rental_id).order_by(RentalItemRow.id)
    )


async def list_scooters(station_id: int):
    return await _rows(
        select(ScooterRow).where(ScooterRow.station_id == station_id).order_by(ScooterRow.id)
    )


async def get_stations(ids: list[int]):
    return {r.id: r for r in await _rows(select(StationRow).where(StationRow.id.in_(ids)))}


async def get_scooters(ids: list[int]):
    return {r.id: r for r in await _rows(select(ScooterRow).where(ScooterRow.id.in_(ids)))}


async def get_items_by_rentals(rental_ids: list[int]):
    result = {key: [] for key in rental_ids}
    for row in await _rows(
        select(RentalItemRow).where(RentalItemRow.rental_id.in_(rental_ids)).order_by(RentalItemRow.id)
    ):
        result[row.rental_id].append(row)
    return result


async def list_rentals(status: RentalStatus | None = None):
    stmt = select(RentalRow).order_by(RentalRow.created_at.desc(), RentalRow.id.desc())
    if status is not None:
        stmt = stmt.where(RentalRow.status == status)
    return await _rows(stmt)


async def list_stations():
    return await _rows(select(StationRow).order_by(StationRow.id))
