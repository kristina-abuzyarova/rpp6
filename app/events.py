import asyncio
from dataclasses import dataclass

from app.db import RentalStatus


@dataclass
class RentalStatusChanged:
    rental_id: int
    status: RentalStatus


_subscribers: dict[int, set[asyncio.Queue]] = {}


def subscribe(rental_id: int) -> asyncio.Queue:
    queue: asyncio.Queue = asyncio.Queue()
    _subscribers.setdefault(rental_id, set()).add(queue)
    return queue


def unsubscribe(rental_id: int, queue: asyncio.Queue):
    subs = _subscribers.get(rental_id)
    if subs:
        subs.discard(queue)
        if not subs:
            _subscribers.pop(rental_id, None)


async def publish(event: RentalStatusChanged):
    for queue in list(_subscribers.get(event.rental_id, set())):
        await queue.put(event)
