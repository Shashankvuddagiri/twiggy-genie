"""Compare original runs with fallback and a matched subset. No network calls."""
import json
from pathlib import Path
from statistics import mean

directory = Path(__file__).parent


def load(name):
    path = directory / f"phase81_{name}.json"
    data = json.loads(path.read_text(encoding="utf8"))
    return {r["id"]: r for r in data["scenarios"]}


def complete(rows):
    return {i for i, row in rows.items() if any(t["usage"] for t in row["turns"])
            and all(t["planner"] == "llm" for t in row["turns"] if t["usage"])}


def totals(rows, ids):
    turns = [t for i in ids for t in rows[i]["turns"]]
    usage = [t["usage"] for t in turns if t["usage"]]
    known = [u for u in usage if u["prompt_tokens"] is not None and u["completion_tokens"] is not None]
    estimate = sum((.25*u["prompt_tokens"]+1.50*u["completion_tokens"])/1e6
                   for u in known if not u["local"])
    return {"cases":len(ids), "passed":sum(rows[i]["success"] for i in ids),
            "mean_turn_ms":round(mean(t["ms"] for t in turns)),
            "mean_scenario_ms":round(sum(t["ms"] for t in turns)/len(ids)),
            "reported_calls":len(known), "unknown_calls":len(usage)-len(known),
            "reported_usd_estimate":round(estimate, 8)}


if __name__ == "__main__":
    qwen, gemini = load("qwen"), load("gemini_mixed")
    assert qwen.keys() == gemini.keys() and len(qwen)==50
    for i in qwen:
        assert [t["message"] for t in qwen[i]["turns"]] == [t["message"] for t in gemini[i]["turns"]]
    paired = complete(qwen) & complete(gemini)
    for name, rows in (("Qwen", qwen), ("Gemini", gemini)):
        print(name, "all", totals(rows, rows.keys()))
        print(name, "both served", totals(rows, paired))
        print(name, "failed", [i for i in rows if not rows[i]["success"]])

