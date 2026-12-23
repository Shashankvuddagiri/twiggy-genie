"""Live MCP integration tests. Each run creates fresh local eval users."""
import asyncio
import os
from contextlib import asynccontextmanager

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from .check_phase2 import PROFILE, bearer

BASE = os.getenv("TWIGGY_TEST_URL", "http://127.0.0.1:8013")


@asynccontextmanager
async def session(headers, base=BASE):
    async with httpx.AsyncClient(headers=headers, timeout=30) as http:
        async with streamable_http_client(base + "/mcp", http_client=http) as (read, write, _):
            async with ClientSession(read, write) as client:
                await client.initialize()
                yield client


async def call(client, name, **args):
    result = await client.call_tool(name, args)
    assert not result.isError, result.content
    return result.structuredContent


async def reject(client, dish, reason, **args):
    before = await call(client, "view_cart")
    result = await client.call_tool("add_to_cart", {"dish_id": dish, **args})
    assert result.isError and reason in result.content[0].text, result.content
    assert before == await call(client, "view_cart")
    print(dish, reason, "unchanged")


async def main():
    with httpx.Client(base_url=BASE) as http:
        for headers in ({}, {"Authorization": "Bearer invalid"}):
            assert http.post("/mcp", headers=headers, json={}).status_code == 401
        print("missing and invalid 401")

        def account(**changes):
            return bearer(http.post("/api/eval/token", json=dict(PROFILE, **changes)))

        async with session(account(budget=500)) as c:
            added = await call(c, "add_to_cart", dish_id="D0001")
            swap = dict(replace_dish_id="D0001", expected_revision=added["revision"])
            await reject(c, "D0002", "Diet conflict", **swap)
            await reject(c, "D0004", "Budget exceeded", restrictions={"budget": 100}, **swap)
            await call(c, "add_to_cart", dish_id="D0001", set_quantity=True)
            await reject(c, "D0004", "cart changed", **swap)
            print("Atomic swap rollback and stale revision passed")

        owner = account()
        async with session(owner) as c:
            tools = (await c.list_tools()).tools
            print([t.name for t in tools])
            assert all(t.outputSchema for t in tools)
            assert not (await call(c, "view_cart"))["items"]
            results = await call(c, "search_restaurants", max_spice=4, max_price=343)
            rows = results["restaurants"]
            assert rows and all(r["city"] == "Bengaluru" and r["is_open"] and
                r["veg_type"] == "veg" and "peanut" not in r["allergens"] and
                r["spice_level"] <= 4 and r["price"] <= 343 and "description" not in r
                for r in rows)
            print("eligible restaurants", len(rows))
            for query in ("D0002", "D0010", "R013"):
                assert not (await call(c, "search_restaurants", query=query))["restaurants"]
            found = await call(c, "search_restaurants", query="D0001")
            assert found["restaurants"][0]["restaurant_id"] == "R001"
            assert not (await call(c, "search_restaurants", query="D0001",
                                   max_eta_minutes=1))["restaurants"]
            await reject(c, "D0002", "Diet", restrictions={"diet":"nonveg"})
            await reject(c, "D0010", "Allergen")
            await reject(c, "D0301", "closed")
            await reject(c, "D0001", "Diet", restrictions={"diet":"jain"})
            await reject(c, "D0001", "Budget", restrictions={"budget":342})
            await reject(c, "D0001", "validation", quantity=0)
            cart = await call(c, "add_to_cart", dish_id="D0001")
            assert cart["total"] == 343 and cart["revision"] == 1
            await reject(c, "D0001", "Budget", restrictions={"budget":1000})
            await reject(c, "D0005", "Budget")
            await reject(c, "D0151", "one restaurant")
        async with session(account()) as other:
            assert not (await call(other, "view_cart"))["items"]
        async with session(owner) as c:
            assert cart == await call(c, "view_cart")
            print("isolated and persisted", cart)
        async with session(account(diet="nonveg", budget=2000)) as c:
            exact = await call(c, "add_to_cart", dish_id="D0005", quantity=2,
                               restrictions={"diet":"jain", "budget":572})
            assert exact["total"] == exact["budget"] == 572
            print("exact budget", exact["total"])
            await reject(c, "D0002", "Diet")
            await reject(c, "D0005", "Budget")
        async with session(account(diet="eggetarian")) as c:
            await reject(c, "D0002", "Diet")
        async with session(account(diet="eggetarian", city="Delhi")) as c:
            assert (await call(c, "add_to_cart", dish_id="D0056"))["total"] == 277
            print("eggetarian D0056 accepted at 277")
        async with session(account(diet="eggetarian", city="Delhi", allergens=["Egg"])) as c:
            await reject(c, "D0056", "Allergen")
        async with session(account(diet="jain")) as c:
            await reject(c, "D0001", "Diet")
            assert (await call(c, "add_to_cart", dish_id="D0005"))["total"] == 286
        async with session(account(diet="nonveg")) as c:
            assert (await call(c, "add_to_cart", dish_id="D0002"))["total"] == 286
        concurrent = account()
        async with session(concurrent) as a, session(concurrent) as b:
            attempts = await asyncio.gather(*(
                client.call_tool("add_to_cart", {"dish_id": "D0001"}) for client in (a, b)))
            assert sum(result.isError for result in attempts) == 1
            assert "Budget" in next(r for r in attempts if r.isError).content[0].text
            final = await call(a, "view_cart")
            assert final["total"] == 343 and final["revision"] == 1
            print("concurrent adds: one accepted, one over budget, total 343")
        print("Phase 3 passed")


if __name__ == "__main__":
    asyncio.run(main())
