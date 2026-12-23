import asyncio
import logging
from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from .auth import principal
from .db import engine

router = APIRouter()
Status = Literal["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"]
FINAL = {"DELIVERED", "CANCELLED"}


class Event(BaseModel):
    status: Status
    occurred_at: datetime


class Tracking(BaseModel):
    order_id: UUID
    status: Status
    restaurant: str
    total: int
    can_cancel: bool
    history: list[Event]


def advance():
    # Lock due orders only. Other workers and cancellations can skip this batch.
    with engine.begin() as conn:
        conn.execute(text("""
            WITH due AS (
                SELECT o.id, o.status FROM orders o JOIN order_events e
                ON e.order_id=o.id AND e.status=o.status
                WHERE o.status NOT IN ('DELIVERED','CANCELLED')
                  AND e.occurred_at <= statement_timestamp() - interval '5 seconds'
                ORDER BY e.occurred_at LIMIT 100 FOR UPDATE OF o SKIP LOCKED
            )
            UPDATE orders o SET status = CASE due.status
                WHEN 'PLACED' THEN 'ACCEPTED'
                WHEN 'ACCEPTED' THEN 'PREPARING'
                WHEN 'PREPARING' THEN 'OUT_FOR_DELIVERY'
                WHEN 'OUT_FOR_DELIVERY' THEN 'DELIVERED'
            END FROM due WHERE o.id=due.id AND o.status=due.status
        """))
        # A single API worker owns the simulator. Check once on startup for unfinished orders.
        return conn.scalar(text("""
            SELECT EXISTS(SELECT 1 FROM orders WHERE status NOT IN ('DELIVERED','CANCELLED'))
        """))


wake_simulator = asyncio.Event()


async def simulate():
    while True:
        try:
            wake_simulator.clear()
            if not await run_in_threadpool(advance):
                await wake_simulator.wait()
                continue
        except SQLAlchemyError:
            logging.getLogger(__name__).exception("Order simulation failed, retrying")
        await asyncio.sleep(0.5)


def tracking(uid, order_id, cancel=False):
    params = {"uid": uid, "id": order_id}
    with engine.begin() as conn:
        lock = "FOR UPDATE" if cancel else "FOR SHARE"
        order = conn.execute(text("""
            SELECT status,snapshot FROM orders WHERE id=:id AND user_id=:uid
        """ + lock), params).one_or_none()
        if not order:
            raise ValueError("Order not found")
        status = order.status
        if cancel:
            if status == "DELIVERED":
                raise ValueError("Delivered orders cannot be cancelled")
            if status != "CANCELLED":
                conn.execute(text("""
                    UPDATE orders SET status='CANCELLED' WHERE id=:id AND user_id=:uid
                """), params)
                status = "CANCELLED"
        events = conn.execute(text("""
            SELECT status,occurred_at FROM order_events WHERE order_id=:id ORDER BY occurred_at
        """), params)
        return Tracking(order_id=order_id, status=status, restaurant=order.snapshot["restaurant"],
                        total=order.snapshot["cart"]["total"], can_cancel=status not in FINAL,
                        history=[Event(**row) for row in events.mappings()])


@router.get("/api/orders/{order_id}/events")
async def stream(order_id: UUID, uid: UUID = Depends(principal)):
    try:
        first = await run_in_threadpool(tracking, uid, order_id)
    except ValueError as exc:
        raise HTTPException(404, "Order not found") from exc

    async def changes():
        current = first
        sent = 0
        while True:
            for event in current.history[sent:]:
                yield f"data: {event.model_dump_json()}\n\n"
                sent += 1
            if current.status in FINAL:
                return
            await asyncio.sleep(1)
            current = await run_in_threadpool(tracking, uid, order_id)

    return StreamingResponse(changes(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-store"})
