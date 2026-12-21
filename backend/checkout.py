from datetime import datetime
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel
from sqlalchemy import text

from .commerce import Cart, cart_in_transaction, travel, CENTRES
from .db import engine


class Summary(BaseModel):
    cart: Cart
    restaurant: str
    city: str
    address: str | None
    eta_minutes: int
    eta_basis: Literal["city estimate"] = "city estimate"
    requires_second_approval: bool


class Preview(Summary):
    confirmation_id: UUID
    expires_at: datetime


class Placement(BaseModel):
    status: Literal["SECOND_APPROVAL_REQUIRED", "PLACED"]
    total: int
    order_id: UUID | None = None
    confirmation_id: UUID | None = None
    expires_at: datetime | None = None


def lock_cart(conn, uid):
    # Same lock order as cart edits and profile updates.
    conn.execute(text("SELECT id FROM users WHERE id=:uid FOR UPDATE"), {"uid": uid})
    conn.execute(text("SELECT user_id FROM carts WHERE user_id=:uid FOR UPDATE"), {"uid": uid})


def summary(conn, uid):
    cart = cart_in_transaction(conn, uid)
    if not cart.items:
        raise ValueError("Cart is empty")
    if cart.issues:
        raise ValueError("; ".join(cart.issues))
    row = conn.execute(text("""
        SELECT u.address, u.city, r.name, r.lat, r.lng, max(d.prep_minutes) AS prep
        FROM users u JOIN cart_items i ON i.user_id=u.id
        JOIN dishes d ON d.id=i.dish_id JOIN restaurants r ON r.id=d.restaurant_id
        WHERE u.id=:uid GROUP BY u.id, r.id
    """), {"uid": uid}).one()
    return Summary(cart=cart, restaurant=row.name, city=row.city, address=row.address,
                   eta_minutes=row.prep + travel(row, CENTRES[row.city.strip().lower()]),
                   requires_second_approval=cart.total > 2000)


def preview(uid):
    with engine.begin() as conn:
        lock_cart(conn, uid)
        current = summary(conn, uid)
        token = uuid4()
        expiry = conn.scalar(text("""
            INSERT INTO previews(id,user_id,confirmation_id,snapshot)
            VALUES (:id,:uid,:token,CAST(:snapshot AS jsonb)) RETURNING expires_at
        """), dict(id=uuid4(), uid=uid, token=token, snapshot=current.model_dump_json()))
        return Preview(**current.model_dump(), confirmation_id=token, expires_at=expiry)


def place(uid, confirmation_id, confirmed):
    if confirmed is not True:
        raise ValueError("Explicit approval required")
    with engine.begin() as conn:
        lock_cart(conn, uid)
        saved = conn.execute(text("""
            SELECT * FROM previews WHERE user_id=:uid AND confirmation_id=:token FOR UPDATE
        """), dict(uid=uid, token=confirmation_id)).one_or_none()
        if not saved or saved.consumed_at:
            raise ValueError("Invalid or used confirmation")
        current = summary(conn, uid)
        if current.model_dump(mode="json") != saved.snapshot:
            raise ValueError("Checkout changed. Preview again")
        params = dict(uid=uid, id=saved.id)
        if current.requires_second_approval and saved.first_approved_at is None:
            challenge = uuid4()
            changed = conn.execute(text("""
                UPDATE previews SET first_approved_at=clock_timestamp(), confirmation_id=:challenge
                WHERE id=:id AND user_id=:uid AND expires_at > clock_timestamp()
            """), dict(**params, challenge=challenge))
            if not changed.rowcount:
                raise ValueError("Confirmation expired. Preview again")
            return Placement(status="SECOND_APPROVAL_REQUIRED", total=current.cart.total,
                             confirmation_id=challenge, expires_at=saved.expires_at)

        changed = conn.execute(text("""
            UPDATE previews SET consumed_at=clock_timestamp()
            WHERE id=:id AND user_id=:uid AND expires_at > clock_timestamp()
        """), params)
        if not changed.rowcount:
            raise ValueError("Confirmation expired. Preview again")
        order_id = uuid4()
        conn.execute(text("""
            INSERT INTO orders(id,user_id,preview_id,snapshot)
            SELECT :order_id,user_id,id,snapshot FROM previews WHERE id=:id AND user_id=:uid
        """), dict(**params, order_id=order_id))
        conn.execute(text("DELETE FROM cart_items WHERE user_id=:uid"), params)
        conn.execute(text("""
            UPDATE carts SET revision=revision+1,diet=NULL,allergens='{}',budget=NULL
            WHERE user_id=:uid
        """), params)
        return Placement(status="PLACED", order_id=order_id, total=current.cart.total)
