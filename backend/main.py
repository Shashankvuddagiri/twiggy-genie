import asyncio
import os
from starlette.staticfiles import StaticFiles
from mcp.server.transport_security import TransportSecuritySettings
from contextlib import asynccontextmanager, suppress
from . import orders
from . import genie
from uuid import UUID
from .checkout import Placement, Preview, place, preview

from fastapi import FastAPI, HTTPException, Request
from mcp.server.fastmcp import Context, FastMCP
from starlette.concurrency import run_in_threadpool
from starlette.routing import Route
from pydantic import BaseModel, Field, PositiveInt
from typing import Annotated
from .commerce import Cart, Restrictions, Results, cart_for, search
from sqlalchemy import text

from .auth import principal, router
from .db import ROOT, engine

public_host = os.getenv("RENDER_EXTERNAL_HOSTNAME") or os.getenv("TWIGGY_PUBLIC_HOST")
security = None
if public_host:
    security = TransportSecuritySettings(
        allowed_hosts=[public_host, public_host + ":443", "127.0.0.1:*", "localhost:*"],
        allowed_origins=["https://" + public_host, "http://127.0.0.1:*", "http://localhost:*"],
    )
mcp = FastMCP("Twiggy Genie", stateless_http=True, streamable_http_path="/mcp",
              transport_security=security)
transport = mcp.streamable_http_app()


@asynccontextmanager
async def lifespan(app):
    async with mcp.session_manager.run():
        worker = asyncio.create_task(orders.simulate())
        try:
            yield
        finally:
            worker.cancel()
            with suppress(asyncio.CancelledError):
                await worker


class AuthenticatedMCP:
    async def __call__(self, scope, receive, send):
        request = Request(scope)
        request.state.user_id = await run_in_threadpool(principal, request)
        await transport(scope, receive, send)


app = FastAPI(lifespan=lifespan)
app.include_router(router)
app.include_router(orders.router)
app.include_router(genie.router)
app.router.routes.append(Route("/mcp", AuthenticatedMCP()))


class Dish(BaseModel):
    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str] | None
    price: int
    prep_minutes: int
    rating: float


class Menu(BaseModel):
    restaurant_id: str
    name: str
    is_open: bool
    open_hours: str
    dishes: list[Dish]


@app.get("/livez")
def live():
    return {"status": "ok"}


@app.get("/health")
def health():
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return {"status": "ok"}


@app.get("/api/restaurants/{restaurant_id}/menu")
def load_menu(restaurant_id: str) -> Menu:
    params = {"id": restaurant_id}
    with engine.connect() as conn:
        restaurant = conn.execute(text("""
            SELECT id AS restaurant_id, name, is_open, open_hours
            FROM restaurants WHERE id = :id
        """), params).mappings().one_or_none()
        if restaurant is None:
            raise HTTPException(404, "Restaurant not found")
        dishes = conn.execute(text("""
            SELECT id, restaurant_id, name, veg_type, jain_friendly, spice_level,
                   allergens, price, prep_minutes, rating
            FROM dishes WHERE restaurant_id = :id ORDER BY id
        """), params).mappings().all()
        return Menu(**restaurant, dishes=dishes)


@mcp.tool()
async def get_menu(restaurant_id: str) -> Menu:
    """Return the restaurant's full catalogue, availability and whole INR prices."""
    return await run_in_threadpool(load_menu, restaurant_id)


@mcp.tool()
async def search_restaurants(
    ctx: Context, query: str = "", cuisine: str = "", max_price: PositiveInt | None = None,
    max_spice: Annotated[int, Field(ge=0, le=5)] | None = None,
    max_eta_minutes: PositiveInt | None = None, restrictions: Restrictions | None = None,
    lat: Annotated[float, Field(ge=-90, le=90)] | None = None,
    lng: Annotated[float, Field(ge=-180, le=180)] | None = None,
    min_spice: Annotated[int, Field(ge=1, le=5)] | None = None,
    quantity: PositiveInt = 1,
    restaurant: str = "", dish_only: bool = False,
) -> Results:
    """Search open restaurants in your profile city by name, cuisine or dish.
    Returns the cheapest qualifying dish per restaurant. Pass any additional
    restrictions again when adding. Prices are per dish in INR.
    """
    return await run_in_threadpool(search, ctx.request_context.request.state.user_id,
                                   query, cuisine, max_price, max_spice, max_eta_minutes,
                                   restrictions, lat, lng, min_spice, quantity, restaurant, dish_only)


@mcp.tool()
async def add_to_cart(ctx: Context, dish_id: str, quantity: PositiveInt = 1,
                      restrictions: Restrictions | None = None, set_quantity: bool = False,
                      remove: bool = False, replace_dish_id: str | None = None,
                      expected_revision: int | None = None) -> Cart:
    """Increment quantity or use set_quantity to replace an existing line's count. Successful adds retain
    stricter restrictions for the cart. Set remove to delete the line.
    For an atomic swap supply replace_dish_id and expected_revision from view_cart.
    This moves the entire old quantity onto dish_id, merging existing lines.
    """
    return await run_in_threadpool(cart_for, ctx.request_context.request.state.user_id,
                                   dish_id, quantity, restrictions, set_quantity, remove,
                                   replace_dish_id, expected_revision)


@mcp.tool()
async def view_cart(ctx: Context) -> Cart:
    """Read your cart at current INR prices, including any eligibility issues."""
    return await run_in_threadpool(cart_for, ctx.request_context.request.state.user_id)


@mcp.tool()
async def preview_order(ctx: Context) -> Preview:
    """Show the current cart, payable INR, delivery details and expiry to the user.
    The client must wait for a subsequent affirmative reply before calling place_order.
    """
    return await run_in_threadpool(preview, ctx.request_context.request.state.user_id)


@mcp.tool()
async def place_order(ctx: Context, confirmation_id: UUID, confirmed: bool) -> Placement:
    """Only send true after the user explicitly approves the displayed preview.
    The client gathers consent. For SECOND_APPROVAL_REQUIRED show the total again,
    wait for another affirmative user reply and use the new confirmation_id.
    """
    result = await run_in_threadpool(place, ctx.request_context.request.state.user_id,
                                     confirmation_id, confirmed)
    if result.status == "PLACED":
        orders.wake_simulator.set()
    return result


@mcp.tool()
async def track_order(ctx: Context, order_id: UUID) -> orders.Tracking:
    """Read your order's current status, INR total and recorded status history."""
    return await run_in_threadpool(orders.tracking, ctx.request_context.request.state.user_id,
                                   order_id)


@mcp.tool()
async def cancel_order(ctx: Context, order_id: UUID) -> orders.Tracking:
    """Cancel your order before delivery. Cancellation is final and safe to retry."""
    return await run_in_threadpool(orders.tracking, ctx.request_context.request.state.user_id,
                                   order_id, cancel=True)


# Keep this last so API routes and the exact MCP path retain precedence.
dist = ROOT / "frontend" / "dist"
if dist.is_dir():
    app.mount("/", StaticFiles(directory=dist, html=True), name="frontend")
