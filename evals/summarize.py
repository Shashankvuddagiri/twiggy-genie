"""Summarize or compare saved Phase 8 traces without calling a provider."""
import json
import sys
from collections import Counter
from math import ceil
from pathlib import Path
from statistics import mean


def summarize(path):
    data = json.loads(path.read_text(encoding="utf8"))
    cases = data["scenarios"]
    turns = [turn for case in cases for turn in case["turns"]]
    timings = sorted(turn["ms"] for turn in turns)
    passed = {case["id"] for case in cases if case["success"]}
    models = Counter(t["usage"]["model"] for t in turns if t["usage"])
    print(path.name, data["summary"])
    print("Outcomes", dict(Counter(c["outcome"] for c in cases)))
    print("Planner attempts", dict(models))
    if timings:
        print("Turn p95 (ms)", timings[ceil(.95 * len(timings)) - 1])
        for kind in (True, False):
            subset = [t["ms"] for t in turns if bool(t["usage"]) == kind]
            if subset:
                print("With planner" if kind else "Without planner", len(subset),
                      "turns, mean ms", round(mean(subset)))
    for case in cases:
        if not case["success"]:
            print("Failed", case["id"], case.get("error"), case["violations"])
    return passed


if __name__ == "__main__":
    files = list(map(Path, sys.argv[1:])) or [Path(__file__).with_name("phase8_results.json")]
    baseline = summarize(files[0])
    for path in files[1:]:
        comparison = summarize(path)
        print("Recovered IDs", sorted(comparison - baseline))
        print("Regressed IDs", sorted(baseline - comparison))

