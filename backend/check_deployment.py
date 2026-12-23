"""Smoke-test the public origin with synthetic data and a fresh eval token."""
import asyncio
import os
import re

import httpx

from .check_phase2 import check, bearer, PROFILE

BASE = os.environ["TWIGGY_TEST_URL"].rstrip("/")


async def main():
    url = httpx.URL(BASE)
    if url.scheme != "https" and url.host not in {"127.0.0.1", "localhost"}:
        raise ValueError("Use the deployed HTTPS origin")
    async with httpx.AsyncClient(base_url=BASE, timeout=120, follow_redirects=False) as http:
        home = await http.get("/")
        home.raise_for_status()
        script = re.search(r'src="(/assets/[^"]+\.js)"', home.text)
        assert script and (await http.get(script[1])).status_code == 200
        assert (await http.get("/health")).json()["status"] == "ok"
        assert (await http.get("/.env")).status_code == 404
        print("React assets, database and hidden environment file OK")
        for headers in [{}, {"Authorization": "Bearer invalid"}]:
            assert (await http.post("/mcp", headers=headers, json={})).status_code == 401
        print("Missing and invalid bearer tokens rejected")
        auth = bearer(await http.post("/api/eval/token", json=PROFILE))
        await check(auth)
        response = await http.post("/api/chat", headers=auth, json={"message":"Mujhe masala dosa dikha do"})
        response.raise_for_status()
        reply = response.json()
        assert reply["ok"] and reply["tools"] == ["search_restaurants"]
        assert reply["data"]["restaurants"]
        assert reply["planner"] == "llm" and reply["usage"]["model"].startswith("gemini-"), "Gemini unavailable"
        print("Gemini and authenticated chat search OK")


if __name__ == "__main__":
    asyncio.run(main())

