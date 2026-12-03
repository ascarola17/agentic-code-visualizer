"""Run navigation and execution-view comparisons on a pinned corpus."""
import argparse
import json
import platform
import re
import statistics
import subprocess
import time
from pathlib import Path

from agent import choose_trace
from execution import EXAMPLES, run
from ollama_client import model_name
from repo_agent import explore
from repo_index import index, search

ROOT = Path(__file__).resolve().parent
LEGACY_STOP = {"how", "does", "the", "a", "is", "in", "what", "where", "work"}
EXECUTION_CASES = {"Running total": "array", "Recursive factorial": "stack",
                   "Bubble sort": "array", "Handled exception": "variables",
                   "Unit conversion": "variables", "Sum positive values": "array"}


def now(call):
    start = time.perf_counter()
    value = call()
    return value, round(time.perf_counter() - start, 4)


def legacy(data, question):
    words = set(re.findall(r"[a-zA-Z0-9_]+", question.lower())) - LEGACY_STOP
    def rank(item):
        text = (item["path"] + " " + " ".join(s["name"] for s in item["symbols"])).lower()
        return -sum(word in text for word in words), item["path"]
    return [item["path"] for item in sorted(data["files"], key=rank)[:3]]


def summarize(rows):
    summary = {}
    for method in rows[0]["methods"]:
        results = [row["methods"][method] for row in rows]
        ranks = [result["rank"] for result in results]
        times = [result["seconds"] for result in results]
        summary[method] = {"top1": sum(rank == 1 for rank in ranks),
                           "top3": sum(rank is not None for rank in ranks),
                           "mrr3": round(statistics.mean(1 / rank if rank else 0 for rank in ranks), 3),
                           "median_seconds": round(statistics.median(times), 4),
                           "view_matches": sum(r["view_correct"] for r in results),
                           "fallbacks": sum(bool(r.get("reason")) for r in results)}
    return summary


def evaluate(repos, *, use_model=True, model=None, cases_path=None):
    manifest = json.loads(Path(cases_path or ROOT / "benchmarks/cases.json").read_text(encoding="utf-8"))
    report = {"python": platform.python_version(), "platform": platform.platform(),
              "model": (model or model_name()) if use_model else None, "repositories": {}, "navigation": []}
    for name, spec in manifest.items():
        root = repos / name
        commit = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
        status = subprocess.check_output(["git", "-C", str(root), "status", "--porcelain"], text=True)
        if commit != spec["commit"] or status:
            raise ValueError(f"{name} must be a clean checkout of {spec['commit']}.")
        data, seconds = now(lambda: index(root))
        report["repositories"][name] = {
            "commit": commit, "source_files": len(data["files"]), "edges": len(data["edges"]),
            "scanned_bytes": data["scanned_bytes"], "index_seconds": seconds,
            "truncated": data["truncated"], "notes": data["skipped"],
        }
        fixed = sorted(data["by_path"])[:3]
        for question, expected, expected_view, anchor in spec["cases"]:
            if expected not in data["by_path"] or anchor not in (root / expected).read_text(encoding="utf-8"):
                raise ValueError(f"Missing reference answer {name}:{expected} / {anchor}")
            original, original_time = now(lambda: legacy(data, question))
            weighted, weighted_time = now(lambda: explore(data, question, use_model=False))
            shortlist = search(data, question, 10)
            options = {"alphabetical": ({"paths": fixed, "view": "dependencies"}, 0),
                       "legacy_lexical": ({"paths": original, "view": "dependencies"}, original_time),
                       "weighted_lexical": (weighted, weighted_time)}
            if use_model:
                options["qwen_with_fallback"] = now(lambda: explore(data, question, model=model))
            methods = {}
            for method, (decision, elapsed) in options.items():
                paths = decision["paths"]
                methods[method] = {**decision, "seconds": elapsed,
                                   "rank": paths.index(expected) + 1 if expected in paths else None,
                                   "view_correct": decision["view"] == expected_view}
            report["navigation"].append({"repository": name, "question": question, "expected": expected,
                                         "expected_view": expected_view, "anchor": anchor, "methods": methods,
                                         "in_shortlist": expected in {item["path"] for item in shortlist}})
    report["navigation_summary"] = summarize(report["navigation"])
    if use_model:
        rows = report["navigation"]
        selected = [r["methods"]["qwen_with_fallback"] for r in rows
                    if r["methods"]["qwen_with_fallback"].get("source") == "model"]
        report["actual_model_decisions"] = {"requests": len(rows), "valid": len(selected),
                                            "top1": sum(r["rank"] == 1 for r in selected),
                                            "in_shortlist": sum(row["in_shortlist"] for row in rows)}
    report["execution"] = []
    for name, expected in EXECUTION_CASES.items():
        events = run(EXAMPLES[name])["events"]
        rules, rules_time = now(lambda: choose_trace(events, use_model=False))
        decisions = {"fixed": {"view": "variables", "seconds": 0},
                     "rules": {**rules, "seconds": rules_time}}
        if use_model:
            decision, elapsed = now(lambda: choose_trace(events, model=model))
            decisions["qwen_with_fallback"] = {**decision, "seconds": elapsed}
        report["execution"].append({"example": name, "events": len(events), "expected": expected,
                                    "methods": decisions})
    report["execution_summary"] = {
        name: sum(row["methods"][name]["view"] == row["expected"] for row in report["execution"])
        for name in report["execution"][0]["methods"]
    }
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repos", type=Path, required=True, help="Directory containing the four pinned benchmark checkouts")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--no-model", action="store_true")
    parser.add_argument("--model", help="Installed Ollama model tag")
    args = parser.parse_args()
    report = evaluate(args.repos, use_model=not args.no_model, model=args.model)
    result = json.dumps(report, indent=2) + "\n"
    if args.output:
        args.output.write_text(result, encoding="utf-8")
        print(json.dumps({"repositories": report["repositories"], "navigation": report["navigation_summary"],
                          "execution": report["execution_summary"]}, indent=2))
    else:
        print(result)
