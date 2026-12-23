"""Replay only dialogues with missing planner responses. Preserve the first attempt."""
import json

from .check_phase81 import DIR, ROOT, PROVIDER, check, report, require, os


if __name__ == "__main__":
    require(PROVIDER in ("qwen", "gemini"), "invalid provider")
    source = DIR / f"phase81_{PROVIDER}.json"
    if PROVIDER == "gemini":
        source = ROOT / ".venv" / "gemini_partial.json"
        os.environ.update(GENIE_INPUT_USD_PER_MILLION="0.25", GENIE_OUTPUT_USD_PER_MILLION="1.50")
    rows = json.loads(source.read_text(encoding="utf8"))["scenarios"]
    cases = (DIR / "dialogues.tsv").read_text(encoding="utf-8-sig").splitlines()
    retried = []
    for row in rows:
        if any(t["usage"] and t["planner"] != "llm" for t in row["turns"]):
            index = row["id"]
            retried.append(index)
            replacement = check((index, cases[index-1]))
            require(replacement["turns"] and any(t["usage"] and t["usage"]["model"] ==
                    ("qwen" if PROVIDER=="qwen" else "gemini-3.1-flash-lite")
                    for t in replacement["turns"]), "missing expected provider")
            rows[index-1] = replacement
    result = report(rows)
    result["retried_ids"] = retried
    result["note"] = "One replay of fallback dialogues. Summary excludes superseded attempts."
    (DIR / f"phase81_{PROVIDER}_retry.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2)+"\n", encoding="utf8")

