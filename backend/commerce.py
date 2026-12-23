from math import asin, ceil, cos, radians, sin, sqrt
from typing import Literal

from pydantic import BaseModel, Field, PositiveInt
from sqlalchemy import text

from .db import engine

Diet = Literal["jain", "veg", "eggetarian", "nonveg"]
ORDER = ("jain", "veg", "eggetarian", "nonveg")
CENTRES = {
    "bengaluru": (12.9716, 77.5946), "mumbai": (19.076, 72.8777),
    "delhi": (28.6139, 77.209), "hyderabad": (17.385, 78.4867),
    "chennai": (13.0827, 80.2707), "pune": (18.5204, 73.8567),
}


class Restrictions(BaseModel):
    diet: Diet | None = None
    allergens: list[str] = Field(default_factory=list)
    budget: PositiveInt | None = None


class Match(BaseModel):
    restaurant_id: str
    name: str
    city: str
    cuisine: str
    rating: float
    is_open: bool
    dish_id: str
    dish_name: str
    price: int
    veg_type: str
    jain_friendly: bool
    allergens: list[str] | None
    spice_level: int
    eta_minutes: int


class Results(BaseModel):
    restaurants: list[Match]
    eta_basis: str


class Line(BaseModel):
    dish_id: str
    name: str
    quantity: int
    price: int
    subtotal: int


class Cart(BaseModel):
    restaurant_id: str | None
    items: list[Line]
    total: int
    budget: int
    revision: int
    issues: list[str]


def normalize(value):
    return "_".join(value.casefold().replace("-", " ").split())


def combine(*rules):
    return Restrictions(
        diet=min((r.diet for r in rules if r.diet), key=ORDER.index, default=None),
        allergens=sorted({normalize(a) for r in rules for a in r.allergens if a.strip()}),
        budget=min((r.budget for r in rules if r.budget), default=None),
    )


def policy(conn, uid, requested):
    # Serialize edits and profile changes even before the first cart exists.
    user = conn.execute(text("SELECT city,diet,allergens,budget FROM users WHERE id=:id FOR UPDATE"),
                        {"id": uid}).one()
    cart = conn.execute(text("SELECT * FROM carts WHERE user_id=:id"), {"id": uid}).one_or_none()
    extra = combine(cart or Restrictions(), requested or Restrictions())
    return user.city.strip().lower(), combine(user, extra), extra, cart.revision if cart else 0


def conflict(dish, rules):
    if not dish.is_open:
        return "Restaurant closed"
    allowed = {"jain": ("veg",), "veg": ("veg",), "eggetarian": ("veg", "egg"),
               "nonveg": ("veg", "egg", "nonveg")}
    if dish.veg_type not in allowed[rules.diet] or (rules.diet == "jain" and not dish.jain_friendly):
        return "Diet conflict"
    if rules.allergens and dish.allergens is None:
        return "Unknown allergens"
    if set(rules.allergens).intersection(map(normalize, dish.allergens or [])):
        return "Allergen conflict"


def travel(row, target):
    lat, lng = map(radians, target)
    origin = radians(row.lat)
    a = sin((lat-origin)/2)**2 + cos(lat)*cos(origin)*sin((lng-radians(row.lng))/2)**2
    return ceil(2 * 6371 * asin(sqrt(a)) * 60 / 20)


CATALOGUE = """
    SELECT d.*, r.name AS restaurant_name, r.city, r.cuisine, r.rating AS stars,
           r.is_open, r.lat, r.lng
    FROM dishes d JOIN restaurants r ON r.id=d.restaurant_id
"""


def search(uid, query, cuisine, max_price, max_spice, max_eta_minutes, restrictions, lat, lng,
           min_spice=None, quantity=1, restaurant="", dish_only=False):
    with engine.begin() as conn:
        city, rules, _, _ = policy(conn, uid, restrictions)
        if (lat is None) != (lng is None):
            raise ValueError("Supply both lat and lng")
        target = CENTRES.get(city) if lat is None else (lat, lng)
        if target is None:
            return Results(restaurants=[], eta_basis="Unsupported city")
        rows = conn.execute(text(CATALOGUE + """
            WHERE lower(r.city)=:city AND r.is_open AND d.price <= :price
            ORDER BY r.rating DESC, r.id, d.price, d.id
        """), {"city": city, "price": min(max_price or rules.budget, rules.budget // quantity)})
        matches = {}
        for d in rows:
            if d.restaurant_id in matches or conflict(d, rules):
                continue
            if min_spice and d.spice_level < min_spice:
                continue
            if cuisine and cuisine.casefold() not in d.cuisine.casefold():
                continue
            if restaurant and restaurant.casefold() not in (d.restaurant_name.casefold(), d.restaurant_id.casefold()):
                continue
            fields = (d.name, d.id) if dish_only else (d.restaurant_name, d.name, d.cuisine, d.restaurant_id, d.id)
            if not any(query.strip().casefold() in v.casefold() for v in fields):
                continue
            eta = d.prep_minutes + travel(d, target)
            if (max_spice is not None and d.spice_level > max_spice) or (max_eta_minutes and eta > max_eta_minutes):
                continue
            matches[d.restaurant_id] = Match(
                restaurant_id=d.restaurant_id, name=d.restaurant_name, city=d.city,
                cuisine=d.cuisine, rating=d.stars, is_open=d.is_open, dish_id=d.id,
                dish_name=d.name, price=d.price, veg_type=d.veg_type, allergens=d.allergens,
                jain_friendly=d.jain_friendly, spice_level=d.spice_level, eta_minutes=eta)
        return Results(restaurants=list(matches.values()),
                       eta_basis="city estimate" if lat is None else "coordinates")


def cart_for(uid, dish_id=None, quantity=1, restrictions=None, set_quantity=False, remove=False,
             replace_dish_id=None, expected_revision=None):
    with engine.begin() as conn:
        if replace_dish_id is not None:
            if (remove or set_quantity or quantity != 1 or not dish_id or
                    replace_dish_id == dish_id or expected_revision is None):
                raise ValueError("Provide distinct swap items and the current cart revision")
            _, _, _, revision = policy(conn, uid, restrictions)
            if revision != expected_revision:
                raise ValueError("Your cart changed. Please request a new swap.")
            # The user lock and transaction span both deletion and full cart validation.
            quantity = conn.execute(text("""
                DELETE FROM cart_items WHERE user_id=:uid AND dish_id=:old
                RETURNING quantity
            """), {"uid": uid, "old": replace_dish_id}).scalar_one_or_none()
            if quantity is None:
                raise ValueError("Item no longer in cart")
        elif expected_revision is not None:
            raise ValueError("Revision requires a swap target")
        if remove:
            policy(conn, uid, None)
            params = {"uid": uid, "dish": dish_id}
            deleted = conn.execute(text("""
                DELETE FROM cart_items WHERE user_id=:uid AND dish_id=:dish
            """), params)
            if not deleted.rowcount:
                raise ValueError("Item no longer in cart")
            conn.execute(text("UPDATE carts SET revision=revision+1 WHERE user_id=:uid"), params)
            conn.execute(text("""
                UPDATE carts SET diet=NULL, allergens='{}', budget=NULL WHERE user_id=:uid
                AND NOT EXISTS (SELECT 1 FROM cart_items WHERE user_id=:uid)
            """), params)
            return cart_in_transaction(conn, uid)
        return cart_in_transaction(conn, uid, dish_id, quantity, restrictions, set_quantity)


def cart_in_transaction(conn, uid, dish_id=None, quantity=1, restrictions=None, set_quantity=False):
    city, rules, extra, revision = policy(conn, uid, restrictions)
    counts = dict(conn.execute(text("""
        SELECT dish_id,quantity FROM cart_items WHERE user_id=:id
    """), {"id": uid}).tuples().all())
    if dish_id is not None:
        if set_quantity and dish_id not in counts:
            raise ValueError("Select an item already in the cart")
        counts[dish_id] = quantity if set_quantity else counts.get(dish_id, 0) + quantity
    items, issues, restaurants = [], [], set()
    if counts:
        rows = conn.execute(text(CATALOGUE + """
            WHERE d.id = ANY(:ids) ORDER BY d.id FOR SHARE OF d,r
        """), {"ids": list(counts)})
        for d in rows:
            restaurants.add(d.restaurant_id)
            reason = conflict(d, rules)
            if reason:
                issues.append(f"{d.id}: {reason}")
            if city != d.city.lower():
                issues.append("Restaurant outside delivery city")
            items.append(Line(dish_id=d.id, name=d.name, price=d.price,
                              quantity=counts[d.id], subtotal=d.price * counts[d.id]))
        if len(items) != len(counts):
            raise ValueError("Unknown dish ID")
        if len(restaurants) > 1:
            raise ValueError("Choose dishes from one restaurant")
    total = sum(item.subtotal for item in items)
    if total > rules.budget:
        issues.append(f"Budget exceeded: INR {total} > {rules.budget}")
    if dish_id is not None:
        if issues:
            raise ValueError("; ".join(issues))
        revision += 1
        conn.execute(text("""
            INSERT INTO carts(user_id,revision,diet,allergens,budget)
            VALUES (:uid,:revision,:diet,:allergens,:budget)
            ON CONFLICT(user_id) DO UPDATE SET revision=excluded.revision,
                diet=excluded.diet, allergens=excluded.allergens, budget=excluded.budget
        """), dict(uid=uid, revision=revision, **extra.model_dump()))
        conn.execute(text("""
            INSERT INTO cart_items(user_id,dish_id,quantity) VALUES (:uid,:dish,:qty)
            ON CONFLICT(user_id,dish_id) DO UPDATE SET quantity=excluded.quantity
        """), dict(uid=uid, dish=dish_id, qty=counts[dish_id]))
    return Cart(restaurant_id=next(iter(restaurants), None), items=items, total=total,
                budget=rules.budget, revision=revision, issues=issues)
