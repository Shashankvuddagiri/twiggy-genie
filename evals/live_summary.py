"""Verify saved transcripts against both input files. No network calls."""
import json
from collections import Counter
from math import ceil
from pathlib import Path

DIR = Path(__file__).parent


def inputs(suite):
    if suite == "official":
        data = json.loads((DIR.parent / "data/intents.json").read_text(encoding="utf8"))
        return {c["id"]: [c["text"]] for c in data}
    lines = (DIR / "dialogues.tsv").read_text(encoding="utf-8-sig").splitlines()
    return {i: [start, *rest.split("|")]
            for i, (_, start, rest, _) in enumerate((s.split("\t") for s in lines), 1)}


def load(suite):
    data = json.loads((DIR / f"live_{suite}_first.json").read_text(encoding="utf8"))
    expected = inputs(suite)
    rows = data["scenarios"]
    assert sorted(r["id"] for r in rows) == sorted(expected)
    for row in rows:
        sent = [t["message"] for t in row["turns"]]
        original = expected[row["id"]]
        if row["success"]:
            assert sent[:len(original)] == original
        assert not (row["success"] and row["violations"])
    assert sum(r["success"] for r in rows) == data["summary"]["passed"]
    print(suite, data["started_utc"], data["origin"])
    return rows


def summarize(rows):
    turns = [t for r in rows for t in r["turns"]]
    usages = [t["usage"] for t in turns if t["usage"]]
    known = [u for u in usages if u["prompt_tokens"] is not None and u["completion_tokens"] is not None]
    assert all(u["model"] == "gemini-3.1-flash-lite" and not u["local"] for u in usages)
    prompt = sum(u["prompt_tokens"] for u in known)
    completion = sum(u["completion_tokens"] for u in known)
    elapsed = sorted(t["ms"] for t in turns)
    calls = sum(len(t["tools"]) for t in turns)
    n = len(rows)
    print("passed", sum(r["success"] for r in rows), "/", n,
          "violations", sum(bool(r["violations"]) for r in rows))
    print("failed IDs", [r["id"] for r in rows if not r["success"]])
    print("outcomes", dict(Counter(r["outcome"] for r in rows)))
    print("turns", len(turns), "tools", calls, "mean tools", calls/n)
    if elapsed:
        print("ms per scenario / turn / p95 turn", round(sum(elapsed)/n),
              round(sum(elapsed)/len(elapsed)), elapsed[ceil(.95*len(elapsed))-1])
    attempts = sum(u.get("attempts", 1) for u in usages)
    print("plans / attempts", sum(t["planner"] == "llm" for t in turns), attempts)
    print("tokens in / out", prompt, completion, "unknown calls", attempts-len(known))
    print("USD for reported usage", (prompt*.25+completion*1.5)/1e6)


if __name__ == "__main__":
    all_cases = []
    for name in ("official", "additional"):
        cases = load(name)
        summarize(cases)
        all_cases.extend(cases)
    print("Combined")
    summarize(all_cases)

