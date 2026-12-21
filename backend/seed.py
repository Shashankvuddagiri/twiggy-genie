import json

from sqlalchemy import MetaData, Table, func, select
from sqlalchemy.dialects.postgresql import insert

from .db import ROOT, engine


def catalogue(name):
    return json.loads((ROOT / "data" / f"{name}.json").read_text(encoding="utf-8"))


def seed():
    with engine.begin() as conn:
        metadata = MetaData()
        for name in ("restaurants", "dishes"):
            table = Table(name, metadata, autoload_with=conn)
            stmt = insert(table)
            update = {c.name: stmt.excluded[c.name] for c in table.c if not c.primary_key}
            conn.execute(stmt.on_conflict_do_update(index_elements=["id"], set_=update),
                         catalogue(name))
            print(name, conn.scalar(select(func.count()).select_from(table)))


if __name__ == "__main__":
    seed()
