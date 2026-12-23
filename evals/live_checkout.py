"""Independent, public high-value approval check. Uses only synthetic accounts."""
import asyncio

import httpx

from backend.check_phase3 import call, session
from backend.check_phase4 import approval, reject
from .check_genie import BASE, user


async def main():
    if not BASE.startswith("https://"):
        raise ValueError("Set TWIGGY_TEST_URL to the deployed HTTPS origin")
    with httpx.Client(base_url=BASE, timeout=120) as http:
        profile = dict(city="Bengaluru", diet="veg", allergens=["peanut"], budget=3000)
        owner, other = user(http, **profile), user(http, **profile)
    async with session(owner, BASE) as a, session(other, BASE) as b:
        await call(a, "add_to_cart", dish_id="D0001")
        stale = await call(a, "preview_order")
        await call(a, "add_to_cart", dish_id="D0001", quantity=6, set_quantity=True)
        await reject(a, "place_order", "changed", **approval(stale))
        preview = await call(a, "preview_order")
        assert preview["cart"]["total"] == 2058 and preview["requires_second_approval"]
        await reject(b, "place_order", "Invalid", **approval(preview))
        first = await call(a, "place_order", **approval(preview))
        assert first["status"] == "SECOND_APPROVAL_REQUIRED" and not first["order_id"]
        assert (await call(a, "view_cart"))["total"] == 2058
        print("INR 2058: first approval retained the cart and required a second decision")
        await reject(a, "place_order", "Invalid", **approval(preview))
        final = await call(a, "place_order", **approval(first))
        assert final["status"] == "PLACED" and final["total"] == 2058
        await reject(a, "place_order", "used", **approval(first))
        assert not (await call(a, "view_cart"))["items"]
        print("Second approval placed the simulated order, cleared cart, replay rejected")


if __name__ == "__main__":
    asyncio.run(main())

