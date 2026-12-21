"""Live checkout tests. Run against the same local database as the API."""
import asyncio
import os

import httpx
from sqlalchemy import text

from .check_phase2 import PROFILE, bearer
from .check_phase3 import call, session
from .db import engine

BASE = os.getenv("TWIGGY_TEST_URL", "http://127.0.0.1:8014")


async def reject(client, name, reason, **args):
    result = await client.call_tool(name, args)
    assert result.isError and reason in result.content[0].text, result.content
    print("Rejected:", reason)


def approval(result):
    return dict(confirmation_id=result["confirmation_id"], confirmed=True)


async def main():
    with httpx.Client(base_url=BASE) as http:
        profile = dict(PROFILE, budget=3000)
        owner = bearer(http.post("/api/eval/token", json=profile))
        other = bearer(http.post("/api/eval/token", json=profile))
        uid = http.get("/api/profile", headers=owner).json()["id"]
        async with session(owner, BASE) as a, session(other, BASE) as b, session(owner, BASE) as c:
            print([tool.name for tool in (await a.list_tools()).tools])
            await reject(a, "preview_order", "empty")
            await call(a, "add_to_cart", dish_id="D0001")
            first = await call(a, "preview_order")
            assert first["cart"]["total"] == 343 and not first["requires_second_approval"]
            await reject(b, "place_order", "Invalid", **approval(first))
            await reject(a, "place_order", "Explicit", **dict(approval(first), confirmed=False))
            await call(a, "add_to_cart", dish_id="D0001")
            await reject(a, "place_order", "changed", **approval(first))
            old = await call(a, "preview_order")
            http.put("/api/profile", headers=owner, json=dict(profile, address="Test Road")).raise_for_status()
            await reject(a, "place_order", "changed", **approval(old))
            expired = await call(a, "preview_order")
            with engine.begin() as conn:
                assert conn.execute(text("""
                    UPDATE previews SET expires_at=now() - interval '1 second'
                    WHERE user_id=:uid AND confirmation_id=:token
                """), dict(uid=uid, token=expired["confirmation_id"])).rowcount == 1
            await reject(a, "place_order", "expired", **approval(expired))
            valid = await call(a, "preview_order")
            assert valid["cart"]["total"] == 686 and valid["address"] == "Test Road"
            attempts = await asyncio.gather(*(client.call_tool("place_order", approval(valid))
                                              for client in (a, c)))
            assert sum(r.isError for r in attempts) == 1
            placed = next(r.structuredContent for r in attempts if not r.isError)
            assert placed["status"] == "PLACED" and placed["total"] == 686
            assert not (await call(a, "view_cart"))["items"]
            print("Concurrent checkout: one PLACED, INR 686, cart empty")
            await reject(a, "place_order", "used", **approval(valid))
            await call(a, "add_to_cart", dish_id="D0001", quantity=6)
            high = await call(a, "preview_order")
            assert high["requires_second_approval"] and high["cart"]["total"] == 2058
            challenge = await call(a, "place_order", **approval(high))
            assert challenge["status"] == "SECOND_APPROVAL_REQUIRED" and not challenge["order_id"]
            assert challenge["confirmation_id"] != high["confirmation_id"]
            assert (await call(a, "view_cart"))["total"] == 2058
            print("INR 2058: second approval required, cart preserved")
            await reject(a, "place_order", "Invalid", **approval(high))
            await reject(b, "place_order", "Invalid", **approval(challenge))
            final = await call(a, "place_order", **approval(challenge))
            assert final["status"] == "PLACED" and final["total"] == 2058
            await reject(a, "place_order", "used", **approval(challenge))
            with engine.connect() as conn:
                orders = conn.execute(text("""
                    SELECT o.id,o.snapshot FROM orders o JOIN order_events e
                    ON e.order_id=o.id AND e.status='PLACED'
                    WHERE o.user_id=:uid ORDER BY o.placed_at
                """), {"uid": uid}).all()
                assert [str(o.id) for o in orders] == [placed["order_id"], final["order_id"]]
                for order, shown in zip(orders, (valid, high)):
                    assert order.snapshot["cart"] == shown["cart"]
            print("Two stored orders match both previews. Phase 4 passed.")


if __name__ == "__main__":
    asyncio.run(main())
