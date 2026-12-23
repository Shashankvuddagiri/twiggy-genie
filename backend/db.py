import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import URL, create_engine

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
database_url = os.getenv("DATABASE_URL", "")
if database_url.startswith(("postgres://", "postgresql://")):
    database_url = "postgresql+psycopg://" + database_url.split("://", 1)[1]
engine = create_engine(database_url or URL.create(
    "postgresql+psycopg", username="postgres", password=os.environ["POSTGRES_PASSWORD"],
    host="127.0.0.1", port=int(os.getenv("PGPORT", "55432")), database="twiggy",
), pool_pre_ping=True)
