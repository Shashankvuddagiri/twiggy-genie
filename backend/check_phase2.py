"""Live integration checks. Creates test accounts on the local server."""
import asyncio
import os
from secrets import token_hex

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

BASE = os.getenv("TWIGGY_TEST_URL", "http://127.0.0.1:8012")
PROFILE = dict(diet="veg", allergens=["peanut"], city="Bengaluru", budget=500)


def bearer(response):
    response.raise_for_status()
    assert set(response.json()) == {"token"}
    return {"Authorization": "Bearer " + response.json()["token"]}


def accounts():
    with httpx.Client(base_url=BASE, timeout=30) as client:
        for label, headers in [("missing", {}), ("invalid", {"Authorization": "Bearer invalid"})]:
            result = client.post("/mcp", headers=headers, json={})
            print(label, result.status_code)
            assert result.status_code == 401
        creds = dict(email=token_hex(10)+"@example.com", password=token_hex(16))
        saved = dict(PROFILE, address="12 Test Road")
        signup = client.post("/api/auth/signup", json={**creds, **saved})
        assert signup.status_code == 201
        first = bearer(signup)
        login = bearer(client.post("/api/auth/login", json=creds))
        assert client.post("/api/auth/login", json=dict(creds, password="wrongpass")).status_code == 401
        user = client.get("/api/profile", headers=first).json()
        assert user == dict(saved, id=user["id"])
        saved["budget"] = 600
        assert client.put("/api/profile", headers=login, json=saved).status_code == 200
        assert client.get("/api/profile", headers=first).json() == dict(saved, id=user["id"])
        print("signup 201, login and profile update passed, wrong password 401")
        ids = set()
        for diet in ("veg", "veg", "jain", "eggetarian", "nonveg"):
            data = dict(PROFILE, diet=diet)
            headers = bearer(client.post("/api/eval/token", json=data))
            profile = client.get("/api/profile", headers=headers).json()
            assert profile == dict(data, id=profile["id"], address=None)
            assert profile["id"] not in ids
            ids.add(profile["id"])
            if len(ids) == 1:
                auth = headers
        assert client.get("/api/profile", headers=auth).json()["budget"] == 500
        print("5 distinct eval users, duplicate veg profile and all four diets passed")
        return auth


async def check(headers):
    async with httpx.AsyncClient(headers=headers, timeout=30) as http:
        async with streamable_http_client(BASE+"/mcp", http_client=http) as (read, write, _):
            async with ClientSession(read, write) as session:
                info = await session.initialize()
                print("initialized", info.serverInfo.name, info.protocolVersion)
                tools = (await session.list_tools()).tools
                print("tools", [tool.name for tool in tools])
                tool = next(tool for tool in tools if tool.name == "get_menu")
                assert tool.inputSchema["properties"]["restaurant_id"]["type"] == "string"
                assert tool.outputSchema
                result = await session.call_tool("get_menu", {"restaurant_id": "R001"})
                assert not result.isError
                menu = result.structuredContent
                assert menu["restaurant_id"] == "R001" and "description" not in menu
                assert len(menu["dishes"]) == 25
                dish = next(d for d in menu["dishes"] if d["id"] == "D0001")
                assert (dish["name"], dish["price"]) == ("Mysore Masala Dosa", 343)
                print("R001", len(menu["dishes"]), "dishes", dish["id"], dish["name"], dish["price"], "INR")


if __name__ == "__main__":
    asyncio.run(check(accounts()))
