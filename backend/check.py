from fastapi.testclient import TestClient
from sqlalchemy import text

from .main import app
from .seed import catalogue, engine


def check():
    dishes = catalogue("dishes")
    with engine.connect() as conn:
        for table in ("restaurants", "dishes"):
            rows = conn.execute(text(f"SELECT * FROM {table} ORDER BY id")).mappings().all()
            assert rows == sorted(catalogue(table), key=lambda row: row["id"]), table
            print(table, len(rows), "all IDs and fields match")
        assert not conn.scalar(text("""
            SELECT count(*) FROM dishes d LEFT JOIN restaurants r ON r.id=d.restaurant_id
            WHERE r.id IS NULL
        """))
        print("0 orphan dishes")

    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/api/restaurants/unknown/menu").status_code == 404
        print("health 200, unknown 404")
        for r in catalogue("restaurants"):
            rid = r["id"]
            response = client.get(f"/api/restaurants/{rid}/menu")
            assert response.status_code == 200
            menu = response.json()
            assert menu["restaurant_id"] == rid and menu["is_open"] == r["is_open"]
            assert "description" not in menu and r["description"] not in response.text
            assert menu["dishes"] == sorted(
                [d for d in dishes if d["restaurant_id"] == rid], key=lambda d: d["id"])
            if rid == "R001":
                first = menu["dishes"][0]
                assert len(menu["dishes"]) == 25
                assert (first["id"], first["name"], first["price"]) == (
                    "D0001", "Mysore Masala Dosa", 343)
                print("R001 200, 25 dishes", first)
            if rid == "R007":
                print("R007 200, stored description matches, omitted from menu")
        print("All menus passed")


if __name__ == "__main__":
    check()
