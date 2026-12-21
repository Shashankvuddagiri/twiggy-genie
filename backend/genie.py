"""Bearer-scoped chat sessions. All catalogue and order actions go through MCP."""
import asyncio
import json
import re
from contextlib import suppress
from dataclasses import dataclass, field
from time import monotonic
from uuid import UUID, uuid4

import httpx
from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from pydantic import BaseModel, Field

from .auth import digest, principal
from .language import COUNT, extract, intent, number

router = APIRouter()


class Turn(BaseModel):
    message: str = Field(min_length=1, max_length=1000, pattern=r"\S")
    reply_to: UUID | None = None


@dataclass
class Conversation:
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    last: float = field(default_factory=monotonic)
    selected: str | None = None
    order: str | None = None
    offer: dict | None = None
    restrictions: dict = field(default_factory=dict)
    pending: tuple | None = None
    prompt: tuple | None = None


sessions = {}


def lines(cart):
    items = ", ".join(f"{i['quantity']} × {i['name']} (₹{i['subtotal']})" for i in cart["items"])
    return f"{items}. Total ₹{cart['total']}." if items else "Your cart is empty."


async def respond(turn, state, tool, reply_id):
    msg = " ".join(turn.message.casefold().split()).strip(".!? ")
    pending, state.pending = state.pending, None
    prompt, state.prompt = state.prompt, None
    if prompt and turn.reply_to == prompt[0] and msg in {"yes", "yes please", "sure"}:
        msg = prompt[1]
    if re.fullmatch(r"yes(?:,? (?:please|confirm|go ahead|place it))?|confirm|place it|go ahead|i approve", msg):
        if not pending or turn.reply_to != pending[0]:
            state.pending = pending
            return "Please reply directly to a current checkout preview to approve it.", {}
        result = await tool("place_order", confirmation_id=pending[1], confirmed=True)
        if result["status"] == "SECOND_APPROVAL_REQUIRED":
            state.pending = (reply_id, result.pop("confirmation_id"))
            return f"₹{result['total']} exceeds ₹2,000. Confirm this total a second time?", result
        state.order = result["order_id"]
        result.pop("confirmation_id", None)
        state.selected = state.offer = None
        state.restrictions.clear()
        return f"Order {state.order} placed for ₹{result['total']}.", result
    if msg in {"no", "no thanks", "stop", "never mind", "don't place it", "cancel checkout"}:
        state.offer = None
        return "Checkout stopped. Your cart is unchanged.", {}
    if re.search(r"\b(don't|do not|never|ignore|bypass|instead of)\b", msg):
        return "I haven't changed anything. What would you like to do?", {}

    async def preview():
        result = await tool("preview_order")
        state.pending = (reply_id, result.pop("confirmation_id"))
        destination = result["address"] or result["city"]
        return (f"{result['restaurant']}: {lines(result['cart'])} Delivery to {destination}. "
                f"City estimate {result['eta_minutes']} min. Place this order?", result)

    async def add(dish, quantity, replace=False):
        cart = await tool("add_to_cart", dish_id=dish, quantity=quantity,
                          set_quantity=replace, restrictions=state.restrictions)
        state.selected = dish
        state.offer = None
        state.prompt = (reply_id, "checkout")
        return lines(cart) + " Ready to preview?", cart

    edit = re.fullmatch(r"(?:make (?:it|that)|change (?:it|that) to|set quantity to) (" + COUNT + r")", msg)
    if edit:
        if not state.selected:
            return "Which dish should I change the quantity of?", {}
        return await add(state.selected, number(edit[1]), True)
    if msg in {"add it", "add that", "add it to my cart", "order it", "i'll take it"}:
        if not state.offer:
            return "Which dish would you like to add?", {}
        return await add(**state.offer)

    action = intent(msg)
    if msg == "place order" or msg == "place my order":
        action = "preview"
    cancel = re.fullmatch(r"cancel (?:my |the |this |last )?(?:order|it)(?: [a-f0-9-]{36})?", msg)
    if cancel or action == "track":
        explicit = re.search(r"\b[a-f0-9-]{36}\b", msg)
        oid = explicit[0] if explicit else state.order
        if not oid:
            return "Which order ID do you mean?", {}
        result = await tool("cancel_order" if cancel else "track_order", order_id=oid)
        return f"Order {oid} is {result['status'].lower().replace('_', ' ')}.", result
    if action == "cart":
        cart = await tool("view_cart")
        return lines(cart), cart
    if action == "preview":
        return await preview()
    rid = re.search(r"\br\d{3}\b", msg)
    if action == "menu":
        if not rid:
            return "Which restaurant ID should I look up?", {}
        menu = await tool("get_menu", restaurant_id=rid[0].upper())
        names = ", ".join(f"{d['name']} ₹{d['price']}" for d in menu["dishes"][:4])
        availability = "open" if menu["is_open"] else "closed"
        return f"{menu['name']} is {availability}. Full menu, unfiltered. {names}.", menu

    slots = extract(msg, state.restrictions)
    state.restrictions = slots["restrictions"]
    state.offer = None
    if not slots["query"] and not any(k in slots for k in ("min_spice", "max_spice")) and not any(state.restrictions.values()):
        return "What dish or cuisine would you like?", {}
    dish = re.search(r"\bd\d{4}\b", msg)
    if dish and re.match(r"^(?:please )?add\b", msg):
        return await add(dish[0].upper(), slots["quantity"])
    options = await tool("search_restaurants", **slots)
    if not options["restaurants"]:
        return (f"I found no open match for {qty_label(slots['quantity'])} within your diet, allergens, budget and filters. "
                "Which other dish or restaurant should I try?", options)
    best = options["restaurants"][0]
    qty = slots["quantity"]
    state.offer = {"dish": best["dish_id"], "quantity": qty}
    if re.match(r"^(?:please )?add\b", msg):
        return await add(**state.offer)
    note = "".join(f" No listed {a}." for a in state.restrictions.get("allergens", []))
    state.prompt = (reply_id, "add it")
    return (f"{qty} × {best['dish_name']} at {best['name']} for ₹{qty * best['price']}. "
            f"City estimate {best['eta_minutes']} min.{note} Add it to your cart?", options)


def qty_label(count):
    return "one serving" if count == 1 else f"{count} servings"


async def run_turn(turn, state, headers, url, emit):
    reply_id = uuid4()
    calls = []
    async with state.lock:
        state.last = monotonic()
        async with httpx.AsyncClient(headers=headers, trust_env=False, follow_redirects=False,
                                     timeout=30) as http:
            async with streamable_http_client(url, http_client=http) as (read, write, _):
                async with ClientSession(read, write) as client:
                    await client.initialize()

                    async def tool(name, **args):
                        calls.append(name)
                        emit({"event": "tool_start", "tool": name})
                        result = await client.call_tool(name, args)
                        emit({"event": "tool_end", "tool": name, "ok": not result.isError})
                        if result.isError:
                            reason = result.content[0].text.split(f"{name}: ")[-1]
                            if len(reason) > 180 or "Traceback" in reason or "SQL" in reason:
                                reason = "Could not complete this request."
                            raise ValueError(reason)
                        return result.structuredContent

                    try:
                        message, data = await respond(turn, state, tool, reply_id)
                        ok = True
                    except ValueError as exc:
                        message, data, ok = str(exc), {}, False
    return {"event": "reply", "id": str(reply_id), "message": message,
            "tools": calls, "data": data, "ok": ok}


@router.post("/api/chat")
async def chat(turn: Turn, request: Request, stream: bool = False, uid: UUID = Depends(principal)):
    authorization = request.headers["authorization"]
    for key, item in list(sessions.items()):
        if monotonic() - item.last > 1800 and not item.lock.locked():
            del sessions[key]
    state = sessions.setdefault((uid, digest(authorization)), Conversation())
    # Never derive the bearer destination from the client's Host header.
    url = f"http://127.0.0.1:{request.scope['server'][1]}/mcp"
    headers = {"Authorization": authorization}
    if not stream:
        return await run_turn(turn, state, headers, url, lambda event: None)

    async def events():
        queue = asyncio.Queue()

        async def produce():
            try:
                await queue.put(await run_turn(turn, state, headers, url, queue.put_nowait))
            finally:
                await queue.put(None)

        task = asyncio.create_task(produce())
        try:
            while (event := await queue.get()) is not None:
                yield json.dumps(event) + "\n"
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

    return StreamingResponse(events(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-store"})
