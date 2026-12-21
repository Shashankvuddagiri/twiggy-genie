"""Check that the official release and the identifiers used by the grader are intact."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

DATA = Path(__file__).resolve().parents[1] / "data"


def read_json(filename):
    return json.loads((DATA / filename).read_text(encoding="utf-8"))


def check_ids(records, expected, label):
    ids = [row["id"] for row in records]
    if len(ids) != len(expected) or set(ids) != expected:
        raise ValueError(f"{label}: missing, unexpected or duplicate IDs")


def main():
    for name, expected in read_json("checksums.json").items():
        if sha256((DATA / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"{name} differs from the supplied v1 dataset")
    restaurants = read_json("restaurants.json")
    dishes = read_json("dishes.json")
    intents = read_json("intents.json")
    restaurant_ids = {f"R{i:03d}" for i in range(1, 121)}
    check_ids(restaurants, restaurant_ids, "restaurants")
    check_ids(dishes, {f"D{i:04d}" for i in range(1, 3001)}, "dishes")
    check_ids(intents, set(range(1, 41)), "intents")
    menu_sizes = Counter(dish["restaurant_id"] for dish in dishes)
    if menu_sizes != Counter({key: 25 for key in restaurant_ids}):
        raise ValueError("Expected 25 dishes linked to each official restaurant")
    cities = {r["city"] for r in restaurants}
    closed = sum(not r["is_open"] for r in restaurants)
    print(f"PASS | {len(restaurants)} restaurants | {len(dishes)} dishes | "
          f"{len(cities)} cities | {closed} closed | {len(intents)} sample intents")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError) as exc:
        sys.exit(f"FAIL | {exc}")
