"""Split navigation misses into ranker recall, chooser, and view errors.

Offline arms need only the pinned checkouts. Model arms read saved trial-N.json files.

    python -m benchmarks.diagnose --repos ../benchmark-repos [--cases benchmarks/holdout.json]
        [--trial benchmarks/trials/<run>/trial-0.json ...]
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from repo_agent import MAX_FILES, default_view  # noqa: E402
from repo_index import index, search  # noqa: E402


def offline(repos, manifest):
    rows = []
    for name, spec in manifest.items():
        data = index(repos / name)
        for question, expected, view, _ in spec["cases"]:
            paths = [item["path"] for item in search(data, question, MAX_FILES)]
            rank = paths.index(expected) + 1 if expected in paths else None
            rows.append({"repository": name, "question": question, "expected": expected,
                         "rank": rank, "expected_view": view, "rule_view": default_view(question)})
    n = len(rows)
    at = lambda k: sum(r["rank"] is not None and r["rank"] <= k for r in rows)  # noqa: E731
    return rows, {"cases": n, "ranker_top1": at(1), "ranker_recall@3": at(3), f"ranker_recall@{MAX_FILES}": at(MAX_FILES),
                  "oracle_shortlist_recall": n, "rule_view_matches": sum(r["rule_view"] == r["expected_view"] for r in rows),
                  "recall_misses": [f'{r["repository"]}:{r["expected"]}' for r in rows if r["rank"] is None]}


def from_trial(path, rows):
    report = json.loads(Path(path).read_text(encoding="utf-8"))
    rank = {r["question"]: r["rank"] for r in rows}
    out = {"trial": str(path), "arms": {}}
    for method in report["navigation"][0]["methods"]:
        hits = in_list = in_list_hits = view_ok = 0
        views, misses = {}, []
        for row in report["navigation"]:
            m = row["methods"][method]
            first_ok = bool(m["paths"]) and m["paths"][0] == row["expected"]
            listed = rank.get(row["question"]) is not None
            hits += first_ok
            in_list += listed
            in_list_hits += first_ok and listed
            view_ok += m["view"] == row["expected_view"]
            views[m["view"]] = views.get(m["view"], 0) + 1
            if not first_ok:
                misses.append({"expected": row["expected"], "chose": m["paths"][:1],
                               "cause": "chooser" if listed else "ranker recall"})
        out["arms"][method] = {"first_file": hits, "chooser_accuracy_given_listed": f"{in_list_hits}/{in_list}",
                               "view_matches": view_ok, "views_returned": views, "misses": misses}
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repos", type=Path, required=True)
    parser.add_argument("--cases", type=Path, default=ROOT / "benchmarks/cases.json")
    parser.add_argument("--trial", type=Path, nargs="*", default=[])
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    manifest = json.loads(args.cases.read_text(encoding="utf-8"))
    rows, summary = offline(args.repos, manifest)
    result = {"cases_file": str(args.cases), "offline": summary, "per_case": rows,
              "model_arms": [from_trial(t, rows) for t in args.trial],
              "not_measured_here": "single call vs loop on the same list needs a single-call trial run"}
    text = json.dumps(result, indent=2)
    if args.output:
        args.output.write_text(text + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    for arm in result["model_arms"]:
        print(json.dumps({k: {x: v[x] for x in ("first_file", "chooser_accuracy_given_listed", "view_matches")}
                          for k, v in arm["arms"].items()}, indent=1))


if __name__ == "__main__":
    main()
