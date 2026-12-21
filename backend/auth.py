from hashlib import sha256
from secrets import token_urlsafe
from typing import Literal
from uuid import UUID, uuid4

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr
from sqlalchemy import text

from .db import engine

router = APIRouter(prefix="/api")
hasher = PasswordHasher()


class Preferences(BaseModel):
    model_config = ConfigDict(extra="forbid")
    city: str = Field(pattern=r"\S", max_length=150)
    diet: Literal["veg", "jain", "eggetarian", "nonveg"]
    allergens: list[str]
    budget: int = Field(gt=0, le=2147483647, strict=True)


class Profile(Preferences):
    address: str | None = Field(default=None, max_length=500)


class Credentials(BaseModel):
    email: EmailStr
    password: SecretStr = Field(min_length=8, max_length=256)


class Signup(Credentials, Profile):
    address: str = Field(pattern=r"\S", max_length=500)


class Account(Profile):
    id: UUID


class Token(BaseModel):
    token: str


def digest(token):
    return sha256(token.encode()).hexdigest()


def issue(conn, user_id):
    token = token_urlsafe(32)
    conn.execute(text("INSERT INTO sessions(token_hash,user_id) VALUES (:hash,:id)"),
                 {"hash": digest(token), "id": user_id})
    return Token(token=token)


def create(profile: Preferences, email=None, password_hash=None, address=None):
    with engine.begin() as conn:
        user_id = conn.scalar(text("""
            INSERT INTO users(id,email,password_hash,address,city,diet,allergens,budget)
            VALUES (:id,:email,:hash,:address,:city,:diet,:allergens,:budget)
            ON CONFLICT(email) DO NOTHING RETURNING id
        """), dict(id=uuid4(), email=email, hash=password_hash, address=address,
                   city=profile.city, diet=profile.diet, allergens=profile.allergens,
                   budget=profile.budget))
        if user_id is None:
            raise HTTPException(409, "Email already registered")
        return issue(conn, user_id)


@router.post("/eval/token")
def eval_token(profile: Preferences) -> Token:
    return create(profile)


@router.post("/auth/signup", status_code=201)
def signup(data: Signup) -> Token:
    return create(data, data.email.lower(), hasher.hash(data.password.get_secret_value()),
                  data.address)


@router.post("/auth/login")
def login(data: Credentials) -> Token:
    with engine.begin() as conn:
        user = conn.execute(text("SELECT id,password_hash FROM users WHERE email=:email"),
                            {"email": data.email.lower()}).one_or_none()
        if user:
            try:
                hasher.verify(user.password_hash, data.password.get_secret_value())
                return issue(conn, user.id)
            except VerifyMismatchError:
                pass
    raise HTTPException(401, "Invalid credentials")


def principal(request: Request) -> UUID:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() == "bearer" and token:
        with engine.connect() as conn:
            uid = conn.scalar(text("""
                SELECT user_id FROM sessions WHERE token_hash=:hash AND expires_at > now()
            """), {"hash": digest(token)})
            if uid:
                return uid
    raise HTTPException(401, "Valid bearer token required", headers={"WWW-Authenticate": "Bearer"})


@router.get("/profile")
def profile(uid: UUID = Depends(principal)) -> Account:
    with engine.connect() as conn:
        return Account(**conn.execute(text("""
            SELECT id,address,city,diet,allergens,budget FROM users WHERE id=:id
        """), {"id": uid}).mappings().one())


@router.put("/profile")
def replace_profile(data: Profile, uid: UUID = Depends(principal)) -> Account:
    with engine.begin() as conn:
        conn.execute(text("""
            UPDATE users SET address=:address,city=:city,diet=:diet,
                allergens=:allergens,budget=:budget WHERE id=:id
        """), {"id": uid, **data.model_dump()})
        conn.execute(text("UPDATE carts SET revision=revision+1 WHERE user_id=:id"), {"id": uid})
    return Account(id=uid, **data.model_dump())
