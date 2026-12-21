import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import URL, create_engine

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
engine = create_engine(os.getenv("DATABASE_URL") or URL.create(
    "postgresql+psycopg", username="postgres", password=os.environ["POSTGRES_PASSWORD"],
    host="127.0.0.1", port=int(os.getenv("PGPORT", "55432")), database="twiggy",
))
