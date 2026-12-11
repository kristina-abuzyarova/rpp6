from datetime import datetime
from decimal import Decimal
from typing import AsyncGenerator

import strawberry
from strawberry.types import Info
from graphql import GraphQLError  # <-- Добавлен импорт для ошибок

from app import db, events, services


@strawberry.type
class Station:
    id: strawberry.ID
    name: str
    address: str

    @strawberry.field
    async def scooters(self) -> list["Scooter"]:
        return [to_scooter(r) for r in await db.list_scooters(int(self.id))]


@strawberry.type
class Scooter:
    id: strawberry.ID
    model: str
    price_per_hour: Decimal
    station_id: strawberry.Private[int]

    @strawberry.field
    async def station(self, info: Info) -> Station:
        row = (
            await info.context["stations"].load(self.station_id)
            if info.context.get("use_loaders")
            else await db.get_station(self.station_id)
        )
        return to_station(row)


@strawberry.type
class RentalItem:
    scooter_id: strawberry.Private[int]
    hours: int
    price: Decimal

    @strawberry.field
    def amount(self) -> Decimal:
        return self.price * self.hours

    @strawberry.field
    async def scooter(self, info: Info) -> Scooter:
        row = (
            await info.context["scooters"].load(self.scooter_id)
            if info.context.get("use_loaders")
            else await db.get_scooter(self.scooter_id)
        )
        return to_scooter(row)


@strawberry.type
class Rental:
    id: strawberry.ID
    status: db.RentalStatus
    total: Decimal
    created_at: datetime
    customer_name: str
    delivery_address: str
    cancel_reason: str | None
    station_id: strawberry.Private[int]

    @strawberry.field
    async def station(self, info: Info) -> Station:
        row = (
            await info.context["stations"].load(self.station_id)
            if info.context.get("use_loaders")
            else await db.get_station(self.station_id)
        )
        return to_station(row)

    @strawberry.field
    async def items(self, info: Info) -> list[RentalItem]:
        rows = (
            await info.context["items"].load(int(self.id))
            if info.context.get("use_loaders")
            else await db.get_items(int(self.id))
        )
        return [
            RentalItem(scooter_id=r.scooter_id, hours=r.hours, price=r.price) for r in rows
        ]


def to_station(row):
    return Station(id=strawberry.ID(str(row.id)), name=row.name, address=row.address)


def to_scooter(row):
    return Scooter(
        id=strawberry.ID(str(row.id)), model=row.model,
        price_per_hour=row.price_per_hour, station_id=row.station_id,
    )


def to_rental(row):
    return Rental(
        id=strawberry.ID(str(row.id)), status=row.status, total=row.total,
        created_at=row.created_at, customer_name=row.customer_name,
        delivery_address=row.delivery_address, cancel_reason=row.cancel_reason,
        station_id=row.station_id,
    )


@strawberry.input
class CreateRentalItemInput:
    scooter_id: strawberry.ID
    hours: int


@strawberry.input
class CreateRentalInput:
    station_id: strawberry.ID
    customer_name: str
    delivery_address: str
    items: list[CreateRentalItemInput]


@strawberry.type
class Query:
    @strawberry.field
    async def rental(self, id: strawberry.ID) -> Rental | None:
        row = await db.get_rental(int(id))
        return to_rental(row) if row else None

    @strawberry.field
    async def rentals(self, status: db.RentalStatus | None = None) -> list[Rental]:
        return [to_rental(r) for r in await db.list_rentals(status)]

    @strawberry.field
    async def stations(self) -> list[Station]:
        return [to_station(r) for r in await db.list_stations()]


# --- Функция для обработки ошибок ---
ERROR_CODES = {
    services.NotFound: "NOT_FOUND",
    services.TransitionNotAllowed: "TRANSITION_NOT_ALLOWED",
    services.RentalValidationError: "VALIDATION_ERROR",
}

async def call(coro):
    try:
        return await coro
    except tuple(ERROR_CODES.keys()) as exc:
        raise GraphQLError(str(exc), extensions={"code": ERROR_CODES[type(exc)]})
    except Exception:
        raise GraphQLError("Internal error", extensions={"code": "INTERNAL_ERROR"})


@strawberry.type
class Mutation:
    @strawberry.mutation
    async def create_rental(self, input: CreateRentalInput) -> Rental | None:
        items = [(int(i.scooter_id), i.hours) for i in input.items]
        return to_rental(
            await call(services.create_rental(
                int(input.station_id), input.customer_name,
                input.delivery_address, items,
            ))
        )

    @strawberry.mutation
    async def start_rental(self, id: strawberry.ID) -> Rental | None:
        return to_rental(await call(services.start_rental(int(id))))

    @strawberry.mutation
    async def mark_returned(self, id: strawberry.ID) -> Rental | None:
        return to_rental(await call(services.mark_returned(int(id))))

    @strawberry.mutation
    async def complete_rental(self, id: strawberry.ID) -> Rental | None:
        return to_rental(await call(services.complete(int(id))))

    @strawberry.mutation
    async def cancel_rental(self, id: strawberry.ID, reason: str) -> Rental | None:
        return to_rental(await call(services.cancel(int(id), reason)))


@strawberry.type
class Subscription:
    @strawberry.subscription
    async def rental_status_changed(
        self, rental_id: strawberry.ID
    ) -> AsyncGenerator[Rental, None]:
        rid = int(rental_id)
        queue = events.subscribe(rid)
        try:
            while True:
                event = await queue.get()
                row = await db.get_rental(event.rental_id)
                if row:
                    yield to_rental(row)
        finally:
            events.unsubscribe(rid, queue)


schema = strawberry.Schema(
    query=Query, mutation=Mutation, subscription=Subscription
)