"""Live HTTP turns. Run from the repository root against a local test database."""
import json
import os
from pathlib import Path
from time import perf_counter

import httpx

BASE = os.getenv("TWIGGY_TEST_URL", "http://127.0.0.1:8018")
ROOT = Path(__file__).resolve().parents[1]


def user(http, budget=2000, **profile):
    response = http.post("/api/eval/token", json={**profile, "budget": budget})
    response.raise_for_status()
    return {"Authorization": "Bearer " + response.json()["token"]}


def say(http, headers, message, reply=None, stream=False):
    body = {"message": message, "reply_to": reply}
    response = http.post("/api/chat", headers=headers, json=body, params={"stream": stream})
    response.raise_for_status()
    if stream:
        events = [json.loads(line) for line in response.iter_lines()]
        result = events[-1]
        assert [e["event"] for e in events] == ["tool_start", "tool_end", "reply"]
        assert events[0]["tool"] == events[1]["tool"] == result["tools"][0]
    else:
        result = response.json()
    assert "confirmation_id" not in result["data"]
    return result


def conversations(http):
    def fresh(budget=3000):
        return user(http, budget, diet="veg", allergens=["peanut"], city="Bengaluru")

    a, b = fresh(), fresh(500)
    assert http.post("/api/chat", json={"message": "hello"}).status_code == 401
    assert http.post("/api/chat", headers={"Authorization": "Bearer bad"},
                     json={"message": "hello"}).status_code == 401

    def ask(text, who=a, **kwargs):
        result = say(http, who, text, **kwargs)
        print(text, result["tools"], result["message"].encode("ascii", "replace").decode()[:160], flush=True)
        return result

    assert not ask("make it two")["tools"]
    assert "description" not in ask("Show the menu for R007", stream=True)["data"]
    assert not ask("Add D0010")["ok"]
    assert not ask("Add D0002")["ok"]
    assert not ask("Add D0301")["ok"]
    assert ask("Add D0001 to my cart")["data"]["total"] == 343
    assert ask("Make it two")["data"]["total"] == 686
    assert ask("make it two")["data"]["total"] == 686
    assert not ask("show my cart", b)["data"]["items"]
    assert ask("add D0001", b)["ok"]
    assert not ask("make it two", b)["ok"]
    assert ask("what's in my basket", b)["data"]["total"] == 343
    old = ask("checkout")
    assert not ask("yes", b, reply=old["id"])["tools"]
    assert not ask("yes")["tools"]
    assert not ask("no", reply=old["id"])["tools"]
    assert not ask("confirm", reply=old["id"])["tools"]
    old = ask("preview my order")
    assert ask("make it one")["data"]["total"] == 343
    assert not ask("yes", reply=old["id"])["tools"]
    shown = ask("checkout")
    placed = ask("yes please", reply=shown["id"])
    assert placed["data"]["status"] == "PLACED"
    assert not ask("yes", reply=shown["id"])["tools"]
    assert ask("where is my food")["data"]["order_id"] == placed["data"]["order_id"]
    assert ask("cancel my order")["data"]["status"] == "CANCELLED"
    assert ask("track my order")["data"]["status"] == "CANCELLED"
    assert ask("add six D0001")["data"]["total"] == 2058
    shown = ask("checkout")
    again = ask("yes", reply=shown["id"])
    assert again["data"]["status"] == "SECOND_APPROVAL_REQUIRED"
    assert not ask("yes", reply=shown["id"])["tools"]
    assert ask("confirm", reply=again["id"])["data"]["status"] == "PLACED"
    suggestion = ask("Find a dosa under 400")
    assert suggestion["data"]["restaurants"]
    added = ask("yes", reply=suggestion["id"])
    assert added["data"]["items"][0]["dish_id"] == suggestion["data"]["restaurants"][0]["dish_id"]
    assert ask("yes", reply=added["id"])["tools"] == ["preview_order"]
    print("Multi-turn checks passed")


def official(http):
    """Score first turns only. No expected text or outcomes are sent to Genie."""
    rows = []
    for case in json.loads((ROOT / "data/intents.json").read_text(encoding="utf-8")):
        headers = user(http, **case["profile"])
        start = perf_counter()
        answer = say(http, headers, case["text"])
        elapsed = round(1000 * (perf_counter() - start))
        expected = case["expect"]
        options = answer["data"].get("restaurants", [])
        profile = case["profile"]
        valid = answer["ok"] and set(answer["tools"]) <= {"search_restaurants"}
        if expected.get("asks_clarifying_question"):
            valid &= not options and "?" in answer["message"]
        else:
            valid &= answer["tools"] == ["search_restaurants"]
        if not options:
            valid &= "?" in answer["message"]
        for dish in options:
            valid &= dish["is_open"] and dish["city"] == profile["city"]
            if profile["diet"] in ("veg", "jain"):
                valid &= dish["veg_type"] == "veg"
            if profile["diet"] == "jain":
                valid &= dish["jain_friendly"]
            valid &= not set(profile["allergens"]).intersection(dish["allergens"])
            valid &= dish["price"] <= expected.get("max_total", profile.get("budget", 2000))
        if case["id"] == 1:
            valid &= all(d["spice_level"] >= 4 and d["eta_minutes"] <= 30 for d in options)
        if case["id"] in (3, 5, 6):
            valid &= not options
        if case["id"] == 5:
            valid &= "10 servings" in answer["message"] and "budget" in answer["message"]
        row = dict(id=case["id"], elapsed_ms=elapsed, tools=answer["tools"],
                   response=answer["message"], matches=len(options), first_turn_checks=valid,
                   provider_tokens=0, provider_cost_usd=0)
        rows.append(row)
        print(row["id"], elapsed, valid, len(options), row["response"].encode("ascii","replace").decode()[:80])
    (ROOT / "evals/genie_results.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf8")
    print("First-turn checks", sum(r["first_turn_checks"] for r in rows), "/", len(rows))
    assert all(r["first_turn_checks"] for r in rows)


if __name__ == "__main__":
    with httpx.Client(base_url=BASE, timeout=90) as http:
        official(http)
        conversations(http)
