import asyncio
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import func, select

from app import db


async def main():
    await db.create_tables()

    async with db.Session() as session, session.begin():
        if await session.scalar(select(func.count()).select_from(db.StationRow)):
            print("База уже заполнена. Данные сохранены.")
            return

        names = [
            "Прокат на Ленина",
            "Самокат-Сити",
            "Электро-Драйв",
            "Городской прокат",
            "Скорость+",
        ]

        for i, name in enumerate(names, start=1):
            session.add(
                db.StationRow(
                    id=i,
                    name=name,
                    address=f"Новосибирск, ул. Ленина, {i + 5}",
                )
            )

        await session.flush()

        scooters = {}
        for station_id in range(1, 6):
            for j in range(1, 11):
                scooter_id = (station_id - 1) * 10 + j
                scooters[scooter_id] = db.ScooterRow(
                    id=scooter_id,
                    station_id=station_id,
                    model=f"Модель-{j}",
                    price_per_hour=Decimal(150 + station_id * 20 + j * 15) + Decimal("0.50"),
                )
                session.add(scooters[scooter_id])

        await session.flush()

        statuses = list(db.RentalStatus)
        started = datetime(2026, 11, 14, 6, 0, tzinfo=timezone.utc)

        for n in range(100):
            station_id = (n // 5) % 5 + 1
            status = statuses[n % 5]
            items = [
                ((station_id - 1) * 10 + j + 1, j + 1)
                for j in range(n % 4 + 1)
            ]
            total = sum(
                (scooters[scooter_id].price_per_hour * hours for scooter_id, hours in items),
                Decimal("0.00"),
            )
            rental = db.RentalRow(
                station_id=station_id,
                customer_name=f"Клиент {n + 1}",
                delivery_address=f"Новосибирск, ул. Кирова, {n + 1}",
                status=status,
                cancel_reason="Изменились планы" if status == db.RentalStatus.CANCELLED else None,
                total=total,
                created_at=started + timedelta(minutes=n),
            )
            session.add(rental)
            await session.flush()

            session.add_all([
                db.RentalItemRow(
                    rental_id=rental.id,
                    scooter_id=scooter_id,
                    hours=hours,
                    price=scooters[scooter_id].price_per_hour,
                )
                for scooter_id, hours in items
            ])

        print("Создано 5 пунктов проката, 50 самокатов, 100 аренд (по 20 в каждом состоянии).")


if __name__ == "__main__":
    asyncio.run(main())
