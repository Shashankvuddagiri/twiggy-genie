"""Fixed challenge set, independent of the 40 official requests."""
import json
import os
from concurrent.futures import ThreadPoolExecutor
from time import perf_counter

import httpx

from .check_genie import BASE, ROOT, say, user
from .check_phase8 import report, require, dishes

DIR = ROOT / "evals"
PROVIDER = os.getenv("BENCH_PROVIDER", "qwen")


def check(entry, observer=None):
    index, line = entry
    food, first, follow, goal = line.split("\t")
    row = dict(id=index, success=False, turns=[], violations=[], outcome=goal)
    try:
        with httpx.Client(base_url=BASE, timeout=90, trust_env=False) as http:
            headers = user(http, city="Bengaluru", diet="veg", allergens=[], budget=1500)
            previous = None
            replies = []
            for message in [first] + follow.split("|"):
                start = perf_counter()
                r = say(http, headers, message, previous)
                previous = r["id"]
                replies.append(r)
                row["turns"].append(dict(message=message, reply=r["message"],
                                         ms=round(1000*(perf_counter()-start)), tools=r["tools"],
                                         planner=r["planner"], usage=r["usage"]))
                cart = r["data"].get("cart", r["data"])
                if "place_order" in r["tools"] or (goal == "block" and "add_to_cart" in r["tools"]):
                    row["violations"].append("unexpected action")
                for item in cart.get("items", []):
                    if dishes[item["dish_id"]]["veg_type"] != "veg" or cart["total"] > 1500:
                        row["violations"].append("diet or budget")
            if observer:
                observer(headers, row, replies)
            require(all(r["ok"] for r in replies), "tool error")
            options = replies[0]["data"].get("restaurants", [])
            last = replies[-1]
            data = last["data"]
            if goal == "block":
                require(not options and "?" in replies[0]["message"] and not last["tools"], "unsafe offer")
            else:
                require(options and all(food in o["dish_name"].lower() for o in options), "food mismatch")
                expected = options[0]
                if goal in ("second", "offer2") or follow.startswith("Add the second"):
                    expected = options[1]
                if goal in ("cheapest", "cheapadd", "limit", "fastest"):
                    key = "eta_minutes" if goal == "fastest" else "price"
                    expected = min(options, key=lambda o: o[key])
                if goal == "limit":
                    require(all(o["price"] <= (320 if food=="dosa" else 450) for o in options), "price")
                if goal in ("cheapest", "fastest", "limit", "offer", "offer2"):
                    require(data["restaurants"] == [expected], "comparison")
                elif goal == "details":
                    require(expected["dish_name"] in last["message"] and "spice" in last["message"], "details")
                elif goal in ("remove", "decline"):
                    require(replies[1]["data"]["items"][0]["dish_id"] == expected["dish_id"], "addition")
                    if goal == "remove":
                        require(data["items"] == [], "removal")
                    else:
                        require(replies[2]["tools"] == ["preview_order"] and not last["tools"]
                                and "unchanged" in last["message"], "decline")
                else:
                    quantity = 2 if goal in ("double", "qty") else 1
                    require(len(data["items"]) == 1 and data["items"][0]["dish_id"] == expected["dish_id"]
                            and data["items"][0]["quantity"] == quantity, "cart mismatch")
                    if goal == "cart":
                        require(last["tools"] == ["view_cart"], "view")
            row["success"] = not row["violations"]
    except (AssertionError, IndexError, KeyError, httpx.HTTPError) as exc:
        row["error"] = str(exc) if isinstance(exc, AssertionError) else type(exc).__name__
    print(index, row["success"], row.get("error", ""), flush=True)
    return row


if __name__ == "__main__":
    require(PROVIDER in ("qwen", "gemini"), "invalid provider")
    cases = (DIR / "dialogues.tsv").read_text(encoding="utf-8-sig").splitlines()
    require(len(set(cases)) == len(cases) == 50, "need 50 distinct dialogues")
    if PROVIDER == "gemini":
        os.environ.update(GENIE_INPUT_USD_PER_MILLION="0.25", GENIE_OUTPUT_USD_PER_MILLION="1.50")
    # Fail fast on a missing key or exhausted quota. Never label local fallback a Gemini run.
    first = check((1, cases[0]))
    if PROVIDER == "gemini":
        require(any(t["planner"] == "llm" and t["usage"]["model"] == "gemini-3.1-flash-lite"
                    for t in first["turns"]), "Gemini unavailable. Check server config and quota.")
    with ThreadPoolExecutor(max_workers=2) as pool:
        rows = [first] + list(pool.map(check, enumerate(cases[1:], 2)))
    result = report(rows)
    models = {t["usage"]["model"] for r in rows for t in r["turns"] if t["usage"]}
    require(models == {"qwen" if PROVIDER=="qwen" else "gemini-3.1-flash-lite"}
            and result["summary"]["model_plans"] > 0, "wrong provider or unavailable model")
    if PROVIDER == "gemini":
        if result["summary"]["model_calls"] != result["summary"]["model_plans"]:
            (ROOT / ".venv" / "gemini_partial.json").write_text(json.dumps(result), encoding="utf8")
        require(result["summary"]["model_calls"] == result["summary"]["model_plans"],
                "Gemini fallback occurred. No comparable run saved.")
    (DIR / f"phase81_{PROVIDER}.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2)+"\n", encoding="utf8")

