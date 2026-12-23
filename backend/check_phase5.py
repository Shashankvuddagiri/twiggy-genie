"""Exercise two simulated orders using real MCP sessions and the HTTP event stream."""
import asyncio
import json
import os
from uuid import uuid4

import httpx

from .check_phase2 import PROFILE, bearer
from .check_phase3 import call, session
from .check_phase4 import approval, reject

BASE = os.getenv("TWIGGY_TEST_URL", "http://127.0.0.1:8015")
STATES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]


async def order(client):
    await call(client, "add_to_cart", dish_id="D0001")
    shown = await call(client, "preview_order")
    result = await call(client, "place_order", **approval(shown))
    assert result["status"] == "PLACED"
    return result["order_id"]


async def events(http, path, headers):
    async with http.stream("GET", path, headers=headers) as response:
        response.raise_for_status()
        assert response.headers["content-type"].startswith("text/event-stream")
        return [json.loads(line[6:]) async for line in response.aiter_lines()
                if line.startswith("data: ")]


async def check():
    async with httpx.AsyncClient(base_url=BASE, timeout=15) as http:
        owner = bearer(await http.post("/api/eval/token", json=PROFILE))
        other = bearer(await http.post("/api/eval/token", json=PROFILE))
        async with session(owner, BASE) as a, session(other, BASE) as b, session(owner, BASE) as c:
            tools = (await a.list_tools()).tools
            print([t.name for t in tools])
            assert len(tools) == 8 and all(t.outputSchema for t in tools)
            for headers in ({}, {"Authorization": "Bearer invalid"}):
                assert (await http.post("/mcp", headers=headers, json={})).status_code == 401
            print("Missing and invalid bearer: 401")
            live = await order(a)
            path = f"/api/orders/{live}/events"
            assert (await http.get(path, headers=other)).status_code == 404
            assert (await http.get(path)).status_code == 401
            for tool in ("track_order", "cancel_order"):
                for oid in (live, str(uuid4())):
                    await reject(b, tool, "Order not found", order_id=oid)
            print("Foreign and unknown orders indistinguishable, stream 404/401")
            stream = asyncio.create_task(events(http, path, owner))
            stop = await order(a)
            before = await call(a, "track_order", order_id=stop)
            assert before["can_cancel"]
            x, y = await asyncio.gather(*(call(client, "cancel_order", order_id=stop)
                                          for client in (a, c)))
            assert x == y and x["status"] == "CANCELLED" and not x["can_cancel"]
            assert sum(e["status"] == "CANCELLED" for e in x["history"]) == 1
            print("Concurrent cancellations: one CANCELLED event")
            # order() checked the actual placement response. Other network
            # checks may take longer than a state lasts on a hosted service.
            seen = ["PLACED"]
            print("MCP PLACED (placement response)")
            while True:
                current = await call(a, "track_order", order_id=live)
                assert current["total"] == 343
                if not seen or current["status"] != seen[-1]:
                    seen.append(current["status"])
                    print("MCP", seen[-1], flush=True)
                if current["status"] == "DELIVERED":
                    break
                await asyncio.sleep(0.7)
            assert seen == [status for status in STATES if status in seen]
            assert not current["can_cancel"]
            assert [e["status"] for e in current["history"]] == STATES
            assert await stream == current["history"]
            print("Owner event stream matches all five MCP events")
            await reject(a, "cancel_order", "Delivered", order_id=live)
            assert await call(c, "track_order", order_id=live) == current
            assert await call(c, "track_order", order_id=stop) == x
            print("DELIVERED and CANCELLED remained final. Phase 5 passed.")


if __name__ == "__main__":
    asyncio.run(asyncio.wait_for(check(), timeout=75))
