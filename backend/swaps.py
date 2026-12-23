"""Propose from authenticated catalogue results. Only a bound reply commits."""
import re

from .language import extract


async def propose(msg, state, tool, reply_id, plan):
    cart = await tool("view_cart")
    parts = re.split(r"\s+(?:with|for|to)\s+", msg, maxsplit=1)
    source, target = parts[0], parts[1] if len(parts) > 1 else ""
    items = cart["items"]
    matches = [i for i in items if i["dish_id"].lower() in source or
               set(i["name"].lower().split()).intersection(source.split())]
    if not matches and (re.search(r"\b(it|that|this|one)\b", source) or
                        re.fullmatch(r"(?:swap|replace|switch|trade)(?: my)?(?: dish| meal)?", source)):
        matches = items if len(items) == 1 else [i for i in items if i["dish_id"] == state.selected]
    if len(matches) != 1:
        return "Which cart item should I replace? Use its dish ID.", {}
    old = matches[0]
    slots = extract(msg, state.restrictions)
    rules = slots["restrictions"]
    qty = old["quantity"]
    rest = cart["total"] - old["subtotal"]
    cap = (min(cart["budget"], rules.get("budget", cart["budget"])) - rest) // qty
    preference = plan.preference if plan else "any"
    if re.search(r"cheaper|less expensive|lower price", msg) or preference == "cheaper":
        cap = min(cap, old["price"] - 1)
    if cap < 1:
        return "No room in this budget. Your cart is unchanged.", {}
    args = {k: slots[k] for k in ("max_spice", "min_spice", "max_eta_minutes") if k in slots}
    if preference == "milder" or re.search(r"less spicy|milder", msg):
        menu = await tool("get_menu", restaurant_id=cart["restaurant_id"])
        spice = next(d["spice_level"] for d in menu["dishes"] if d["id"] == old["dish_id"])
        if spice <= 0:
            return "This dish is already at the lowest spice level. Your cart is unchanged.", {}
        args["max_spice"] = min(args.get("max_spice", 5), spice - 1)
        args.pop("min_spice", None)
    explicit = re.search(r"\bd\d{4}\b", target)
    cleaned = re.sub(r"\b(cheaper|milder|less expensive|option|alternative|one|another)\b", "", target)
    query = extract(cleaned, {})["query"] if target else ""
    if explicit:
        query = explicit[0]
    elif plan and plan.query and (query or not target):
        query = plan.query
    if not query and cap >= old["price"] and "max_spice" not in args and not rules.get("allergens"):
        return "What should I swap it for? Try a dish name or something cheaper.", {}
    results = await tool("search_restaurants", query=query, dish_only=True, restrictions=rules,
                         restaurant=cart["restaurant_id"], quantity=qty, max_price=cap, **args)
    if not results["restaurants"] or results["restaurants"][0]["dish_id"] == old["dish_id"]:
        return "No matching replacement at this restaurant. Your cart is unchanged.", {}
    new = results["restaurants"][0]
    total = rest + qty * new["price"]
    state.swap = (reply_id, dict(dish_id=new["dish_id"], replace_dish_id=old["dish_id"],
                                 expected_revision=cart["revision"], restrictions=rules))
    return (f"Swap {qty} × {old['name']} for {qty} × {new['dish_name']} "
            f"(₹{new['price']} each)? Total ₹{cart['total']} → ₹{total}. "
            "Reply yes to swap or no to keep your cart.", {"swap": True})

