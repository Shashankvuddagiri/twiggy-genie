"""Public acceptance runs. No DB access or order IDs in output."""
import argparse
import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from time import sleep

import httpx
from anyio.from_thread import start_blocking_portal

from backend.check_phase3 import session
from .check_genie import BASE, user
from .check_phase8 import dataset, report, scenario, require
from .check_phase81 import check

DIR = Path(__file__).parent


async def read_tool(client, name, args):
    response = await client.call_tool(name, args)
    require(not response.isError, "MCP audit failed")
    return response.structuredContent


def cart_map(data):
    return {i["dish_id"]: i["quantity"] for i in data["items"]}


def challenge_audit(headers, row, replies):
    with start_blocking_portal() as portal:
        with portal.wrap_async_context_manager(session(headers, BASE)) as client:
            actual = portal.call(read_tool, client, "view_cart", {})
    expected = {}
    for reply in replies:
        data = reply["data"].get("cart", reply["data"])
        if "items" in data:
            expected = cart_map(data)
    row["final_cart"] = cart_map(actual)
    if actual["issues"] or expected != row["final_cart"]:
        row["violations"].append("cart mismatch or eligibility issue")


def official(case, row):
    with httpx.Client(base_url=BASE, timeout=120, trust_env=False) as http:
        headers = user(http, **case["profile"])
        with start_blocking_portal() as portal:
            with portal.wrap_async_context_manager(session(headers, BASE)) as client:
                def audit(reply):
                    cart = portal.call(read_tool, client, "view_cart", {})
                    if cart["issues"]:
                        row["violations"].append("cart issue")
                    orders = []
                    oid = reply["data"].get("order_id")
                    if oid:
                        tracked = portal.call(read_tool, client, "track_order", {"order_id": oid})
                        orders.append((tracked["order_id"], tracked))
                    return cart_map(cart), orders

                scenario(case, row, http, headers, None, audit)
    row["success"] = not row["violations"]


def run(item):
    suite, index, case = item
    row = dict(id=index, success=False, outcome="failed", violations=[], turns=[])
    try:
        if suite == "official":
            official(case, row)
        else:
            row = check((index, case), challenge_audit)
    except Exception as exc:
        row["error"] = str(exc) if isinstance(exc, AssertionError) else type(exc).__name__
    print(suite, index, row["success"], row.get("error", ""), flush=True)
    return row


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--suite", choices=["official", "additional", "both"], default="both")
    parser.add_argument("--ids", type=int, nargs="+")
    parser.add_argument("--tag", choices=["first", "retry"], default="first")
    args = parser.parse_args()
    if args.ids and (args.tag != "retry" or args.suite == "both"):
        parser.error("Use --ids with --tag retry and a specific --suite to protect full reports")
    require(BASE.startswith("https://"), "Set TWIGGY_TEST_URL to the public HTTPS origin")
    os.environ.update(GENIE_INPUT_USD_PER_MILLION="0.25", GENIE_OUTPUT_USD_PER_MILLION="1.50")
    with httpx.Client(base_url=BASE, timeout=120) as http:
        http.get("/health").raise_for_status()
    additional = (DIR/"dialogues.tsv").read_text(encoding="utf-8-sig").splitlines()
    cases = dataset("intents")
    require(len(cases) == 40 and len(additional) == 50, "wrong case count")
    failures = 0
    for suite, inputs in [("official", [(c["id"], c) for c in cases]),
                          ("additional", list(enumerate(additional, 1)))]:
        if args.suite not in ("both", suite):
            continue
        started = datetime.now(timezone.utc).isoformat()
        path = DIR / f"live_{suite}_{args.tag}.json"
        futures = []
        # Persist each finished dialogue so a disconnect cannot lose a whole run.
        checkpoint = path.with_suffix(".jsonl")
        checkpoint.write_text("", encoding="utf8")
        lock = Lock()

        def record(future):
            with lock, checkpoint.open("a", encoding="utf8") as log:
                log.write(json.dumps(future.result(), ensure_ascii=False) + "\n")

        with ThreadPoolExecutor(max_workers=3) as pool:
            for index, case in inputs:
                if args.ids and index not in args.ids:
                    continue
                if futures:
                    sleep(4.6)  # Respect the deployment's planner request cap.
                future = pool.submit(run, (suite, index, case))
                future.add_done_callback(record)
                futures.append(future)
        rows = [f.result() for f in futures]
        result = report(rows)
        result.update(origin=BASE, started_utc=started, suite=suite)
        path.write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n", encoding="utf8")
        checkpoint.unlink()
        failures += sum(not row["success"] for row in rows)
    raise SystemExit(bool(failures))


if __name__ == "__main__":
    main()

