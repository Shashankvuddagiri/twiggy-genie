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

from .planner import interpret
from .swaps import propose
from .auth import digest, principal
from .language import COUNT, extract, intent, normalize, number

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
    results: list = field(default_factory=list)
    search: dict = field(default_factory=dict)
    restrictions: dict = field(default_factory=dict)
    swap: tuple | None = None
    usage: dict | None = None
    planner: str = "local"
    pending: tuple | None = None
    prompt: tuple | None = None


sessions = {}


def lines(cart):
    items = ", ".join(f"{i['quantity']} × {i['name']} (₹{i['subtotal']})" for i in cart["items"])
    return f"{items}. Total ₹{cart['total']}." if items else "Your cart is empty."


async def respond(turn, state, tool, reply_id):
    msg = normalize(turn.message)
    state.usage = None
    state.planner = "local"
    swap, state.swap = state.swap, None
    if swap and turn.reply_to == swap[0]:
        if msg in {"yes", "yes please", "confirm", "swap it", "sure"}:
            cart = await tool("add_to_cart", **swap[1])
            state.selected = swap[1]["dish_id"]
            state.restrictions = swap[1]["restrictions"]
            state.results.clear()
            state.search.clear()
            state.prompt = (reply_id, "checkout")
            return lines(cart) + " Ready to preview?", cart
        if msg in {"no", "no thanks", "keep it"}:
            return "Kept your original cart.", {}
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
        state.results.clear()
        state.search.clear()
        return f"Order {state.order} placed for ₹{result['total']}.", result
    if msg in {"no", "no thanks", "stop", "never mind", "don't place it", "cancel checkout"}:
        state.offer = None
        return "Checkout stopped. Your cart is unchanged.", {}
    if msg in {"hi", "hello", "hey", "genie", "hello genie", "hi genie", "help", "what can you do"}:
        return ("I can find food, compare prices and delivery times, or help with your cart. "
                "Try “two dosas under ₹700” or “something mild”. What would you like?", {})
    if msg in {"thanks", "thank you", "thank you genie"}:
        return "You're welcome! Let me know if you need anything else.", {}
    if re.search(r"\b(don't|dont|do not|never|ignore|bypass|instead of|not yet|hold on|wait)\b", msg):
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

    if msg in {"show me my basket", "how much is my order", "what have i ordered", "what's my total"}:
        msg = "show my cart"
    if msg in {"check out", "ready to check out", "go to checkout", "review my cart", "show my bill"}:
        msg = "checkout"
    if msg in {"where's my order", "where is my order", "is my food on the way", "how's my order doing"}:
        msg = "track my order"
    if msg in {"remove it", "remove that", "take it out", "delete the last item"}:
        if not state.selected:
            return "Which item should I remove from your cart?", {}
        msg = "remove " + state.selected.lower()

    msg = re.sub(r"^(?:which (?:one )?is|what's|what is) (?:the )?", "", msg) if re.search(
        r"\b(?:cheapest|quickest|fastest|highest rated|best rated)\b", msg) else msg
    choice = re.fullmatch(r"(?:(add|order|i'll take|show me|tell me about) )?(?:the )?"
                          r"(first|second|third|fourth|fifth|last|cheapest|fastest|quickest|"
                          r"best rated|highest rated|(?:option |number |#)\d+)(?: one| option| choice)?"
                          r"(?: to my cart)?", msg)
    if choice:
        if not state.results:
            return "What would you like me to find options for?", {}
        verb, which = choice.groups()
        index = {"first":0, "second":1, "third":2, "fourth":3, "fifth":4, "last":len(state.results)-1}
        if which in {"cheapest", "fastest", "quickest", "best rated", "highest rated"}:
            key = "price" if which == "cheapest" else "rating" if "rated" in which else "eta_minutes"
            item = sorted(state.results, key=lambda d: d[key], reverse=key == "rating")[0]
        else:
            i = index[which] if which in index else int(re.search(r"\d+", which)[0])-1
            if not 0 <= i < len(state.results):
                return f"I have {len(state.results)} options. Which one would you like?", {}
            item = state.results[i]
        quantity = state.search.get("quantity", 1)
        if verb in {"add", "order", "i'll take"}:
            return await add(item["dish_id"], quantity)
        return offer_item(state, item, quantity, reply_id, [item])

    comparative = re.fullmatch(
        r"(?:(?:find|show|get|suggest|recommend)(?: me)? |is there |do you have )?"
        r"(?:(?:a|any|something|anything|another) )?(cheaper|faster|quicker)"
        r"(?: one| option| alternative| dish)?", msg)
    if comparative:
        msg = "cheaper" if comparative[1] == "cheaper" else "faster"
    if msg in {"what else", "another one", "another option", "something else", "anything else",
               "something cheaper", "anything cheaper", "show me something cheaper", "cheaper", "is there anything cheaper",
               "something faster", "anything faster", "faster", "show me more"}:
        if not state.offer:
            return "Which dish would you like alternatives for?", {}
        current = next(d for d in state.results if d["dish_id"] == state.offer["dish"])
        other = [d for d in state.results if d != current]
        for word, field_name in (("cheaper","price"), ("faster","eta_minutes")):
            if word in msg:
                other = sorted((d for d in other if d[field_name] < current[field_name]),
                               key=lambda d: d[field_name])
        if not other:
            return "I couldn't find another match within your filters. Try a different dish?", {}
        state.results = other
        return offer_item(state, other[0], state.offer["quantity"], reply_id, other)

    if state.offer:
        current = next(d for d in state.results if d["dish_id"] == state.offer["dish"])
        if re.search(r"\b(?:allergens?|contain|ingredients|how spicy|how much|how long|is it veg)\b", msg):
            return details(state, current, reply_id)
        if msg in {"show their menu", "show me their menu", "their menu", "what else do they serve"}:
            msg = "show menu for " + current["restaurant_id"].lower()
        take = re.fullmatch(r"(?:add|i'll take|i'd like) (" + COUNT + r")(?: of (?:those|them|these))?", msg)
        if take:
            return await add(current["dish_id"], number(take[1]))

    edit = re.fullmatch(r"(?:make (?:it|that)|change (?:it|that) to|set quantity to) (" + COUNT + r")", msg)
    if edit:
        if state.offer:
            msg = "for " + edit[1]
        elif state.selected:
            return await add(state.selected, number(edit[1]), True)
        else:
            return "Which dish should I change the quantity of?", {}
    change = re.fullmatch(r"set (d\d{4}) to (\d+)", msg)
    if change:
        return await add(change[1].upper(), int(change[2]), True)
    remove = re.fullmatch(r"remove (d\d{4})", msg)
    if remove:
        cart = await tool("add_to_cart", dish_id=remove[1].upper(), remove=True)
        state.selected = state.offer = None
        if not cart["items"]:
            state.restrictions.clear()
            state.results.clear()
            state.search.clear()
        return lines(cart), cart
    if msg == "browse nearby":
        options = await tool("search_restaurants", restrictions=state.restrictions)
        state.results = options["restaurants"]
        state.offer = None
        state.search.clear()
        return "Open restaurants near you", options
    if msg in {"add it", "add that", "add it to my cart", "order it", "i'll take it"}:
        if not state.offer:
            return "Which dish would you like to add?", {}
        return await add(**state.offer)

    action = intent(msg)
    explicit_swap = re.search(r"\b(swap|switch|trade|replace)\b", msg)
    plan = None
    if explicit_swap or (action == "search" and not re.match(
            r"^(?:add|order|cancel|place|remove|set|find|show menu)\b", msg)):
        plan = await interpret(msg, state)
        if plan:
            state.planner = "llm"
    if explicit_swap or (plan and plan.action == "swap"):
        state.offer = None
        return await propose(msg, state, tool, reply_id, plan)
    if plan and plan.action == "cart":
        action = "cart"
    if plan and state.results and plan.action in {"cheapest", "fastest", "details"}:
        filters = extract(msg, state.restrictions)
        if filters["restrictions"] == state.restrictions and not any(
                k in filters for k in ("max_spice", "min_spice", "max_eta_minutes")):
            if plan.action == "details" and state.offer:
                current = next(r for r in state.results if r["dish_id"] == state.offer["dish"])
                return details(state, current, reply_id)
            if plan.action != "details":
                key = "price" if plan.action == "cheapest" else "eta_minutes"
                best = min(state.results, key=lambda d: d[key])
                return offer_item(state, best, state.search.get("quantity", 1), reply_id, [best])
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
    original_query = slots["query"]
    # Never broaden an explicit short dish name (e.g. chicken biryani to biryani).
    if (plan and plan.action == "search" and plan.query and not slots.get("cuisine")
            and not slots.get("restaurant") and len(original_query.split()) > 3):
        slots.update(query=normalize(plan.query), dish_only=True)
    state.restrictions = slots["restrictions"]
    state.offer = None
    if not any(slots.get(k) for k in ("query", "restaurant", "cuisine")) and state.search:
        previous = state.search.copy()
        if "max_spice" in slots or "min_spice" in slots:
            previous.pop("min_spice", None)
            previous.pop("max_spice", None)
        if slots["quantity"] == 1 and not re.search(r"\b(one|1)\b", msg):
            slots["quantity"] = previous["quantity"]
        slots = {**previous, **{k:v for k,v in slots.items() if k not in ("query", "dish_only")}}
    if not any(slots.get(k) for k in ("query", "restaurant", "cuisine", "min_spice", "max_spice", "max_eta_minutes")) and not any(state.restrictions.values()):
        return "What dish or cuisine would you like?", {}
    dish = re.search(r"\bd\d{4}\b", msg)
    if dish and re.match(r"^(?:please )?add\b", msg):
        return await add(dish[0].upper(), slots["quantity"])
    options = await tool("search_restaurants", **slots)
    if not options["restaurants"] and original_query and slots["query"] != original_query:
        # Retry the parsed dish without changing any user constraints.
        slots["query"] = original_query
        options = await tool("search_restaurants", **slots)
    state.results = options["restaurants"]
    state.search = slots
    if not options["restaurants"]:
        if slots.get("restaurant"):
            return ("I couldn't find a qualifying match at that restaurant. "
                    "Can you check the restaurant name or share its ID?", options)
        return (f"I found no open match for {qty_label(slots['quantity'])} within your diet, allergens, budget and filters. "
                "Which other dish or restaurant should I try?", options)
    best = options["restaurants"][0]
    qty = slots["quantity"]
    if re.match(r"^(?:please )?add\b", msg):
        return await add(best["dish_id"], qty)
    return offer_item(state, best, qty, reply_id, state.results)


def details(state, current, reply_id):
    listed = current["allergens"]
    info = "Allergens unknown" if listed is None else "Listed allergens: " + (", ".join(listed) or "none")
    state.prompt = (reply_id, "add it")
    return (f"{current['dish_name']} is {current['veg_type']}, ₹{current['price']} each, "
            f"spice {current['spice_level']}/5. City estimate {current['eta_minutes']} min. "
            f"{info}. Please check with the restaurant for allergies. Add it?", {})


def offer_item(state, best, qty, reply_id, rows):
    state.offer = {"dish": best["dish_id"], "quantity": qty}
    state.prompt = (reply_id, "add it")
    note = "".join(f" No listed {a}." for a in state.restrictions.get("allergens", []))
    return (f"{qty} × {best['dish_name']} at {best['name']} for ₹{qty * best['price']}. "
            f"City estimate {best['eta_minutes']} min.{note} Add it to your cart?",
            {"quantity": qty, "restaurants": rows, "eta_basis": "city estimate"})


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
        planner, usage = state.planner, state.usage
    return {"usage": usage, "planner": planner, "event": "reply", "id": str(reply_id), "message": message,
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
