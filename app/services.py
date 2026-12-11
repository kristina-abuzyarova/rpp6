from decimal import Decimal

from sqlalchemy import select

from app import db, events


class NotFound(Exception):
    pass


class TransitionNotAllowed(Exception):
    pass


class RentalValidationError(Exception):
    pass


async def create_rental(
    station_id: int, customer_name: str, delivery_address: str,
    items: list[tuple[int, int]],
):
    if not 1 <= len(items) <= 10:
        raise RentalValidationError("В аренде должно быть от 1 до 10 позиций")
    if len({scooter_id for scooter_id, _ in items}) != len(items):
        raise RentalValidationError("Самокат может входить в аренду только одной позицией")
    if any(not 1 <= hours <= 24 for _, hours in items):
        raise RentalValidationError("Количество часов должно быть от 1 до 24")
    customer_name, delivery_address = customer_name.strip(), delivery_address.strip()
    if not customer_name or len(customer_name) > 200:
        raise RentalValidationError("Имя клиента должно содержать от 1 до 200 символов")
    if not delivery_address or len(delivery_address) > 300:
        raise RentalValidationError("Адрес доставки должен содержать от 1 до 300 символов")

    async with db.Session() as session, session.begin():
        if await session.get(db.StationRow, station_id) is None:
            raise NotFound(f"Пункт проката {station_id} не найден")

        scooters = {
            r.id: r for r in (await session.scalars(
                select(db.ScooterRow).where(
                    db.ScooterRow.id.in_([i for i, _ in items])
                ).with_for_update()
            )).all()
        }

        for scooter_id, _ in items:
            if scooter_id not in scooters:
                raise NotFound(f"Самокат {scooter_id} не найден")
            if scooters[scooter_id].station_id != station_id:
                raise RentalValidationError(
                    f"Самокат {scooter_id} не принадлежит пункту проката {station_id}"
                )

        total = sum((scooters[i].price_per_hour * h for i, h in items), Decimal("0.00"))
        if total > Decimal("9999999.99"):
            raise RentalValidationError("Сумма аренды превышает допустимое значение")

        rental = db.RentalRow(
            station_id=station_id, customer_name=customer_name,
            delivery_address=delivery_address, status=db.RentalStatus.BOOKED, total=total,
        )
        session.add(rental)
        await session.flush()
        session.add_all([
            db.RentalItemRow(
                rental_id=rental.id, scooter_id=scooter_id, hours=h,
                price=scooters[scooter_id].price_per_hour,
            )
            for scooter_id, h in items
        ])

    await events.publish(events.RentalStatusChanged(rental.id, rental.status))
    return rental


async def _transition(rental_id: int, event: str, allowed: set[db.RentalStatus],
                       target: db.RentalStatus, reason=None):
    async with db.Session() as session, session.begin():
        rental = await session.scalar(
            select(db.RentalRow).where(db.RentalRow.id == rental_id).with_for_update()
        )
        if rental is None:
            raise NotFound(f"Аренда {rental_id} не найдена")
        if rental.status not in allowed:
            raise TransitionNotAllowed(
                f"Событие {event} недопустимо в состоянии {rental.status.value}"
            )
        if event == "cancel":
            reason = reason.strip()
            if not 3 <= len(reason) <= 200:
                raise RentalValidationError("Причина отмены должна содержать от 3 до 200 символов")
            rental.cancel_reason = reason
        rental.status = target

    await events.publish(events.RentalStatusChanged(rental.id, target))
    return rental


async def start_rental(rental_id: int):
    return await _transition(rental_id, "start_rental", {db.RentalStatus.BOOKED}, db.RentalStatus.ACTIVE)


async def mark_returned(rental_id: int):
    return await _transition(rental_id, "mark_returned", {db.RentalStatus.ACTIVE}, db.RentalStatus.RETURNED)


async def complete(rental_id: int):
    return await _transition(rental_id, "complete", {db.RentalStatus.RETURNED}, db.RentalStatus.COMPLETED)


async def cancel(rental_id: int, reason: str):
    return await _transition(
        rental_id, "cancel", {db.RentalStatus.BOOKED, db.RentalStatus.ACTIVE},
        db.RentalStatus.CANCELLED, reason,
    )
