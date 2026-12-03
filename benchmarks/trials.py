"""Repeated benchmark trials with a JSONL log of every model decision.

The app never imports this module. Without overrides it repeats the app settings exactly
(temperature 0, seed 42, same prompts, schemas, validation and fallback). Overrides change
only the request payload inside this process.

    python -m benchmarks.trials --repos ../benchmark-repos --trials 3
"""
import argparse
import json
import os
import platform
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import ProxyHandler
from urllib.request import Request as UrllibRequest
from urllib.request import build_opener

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import agent  # noqa: E402
import evaluate  # noqa: E402
import ollama_client  # noqa: E402
import repo_agent  # noqa: E402

# Written December 2, 2026, after the December 1 single loop run. Not pre-registered for that run.
CRITERIA = {
    "valid_routes_min": 19,      # of 20 navigation cases, per trial, with no fallback
    "top1_margin_min": 2,        # loop first-file hits minus weighted lexical hits, per trial
    "median_seconds_max": 5.0,   # warmed median per navigation question
    "model_calls_max": 3,        # per navigation case; the loop's MAX_ROUNDS
}


class Log:
    def __init__(self, path):
        self.handle = path.open("w", encoding="utf-8")
        self.context = {}
        self.calls = {}

    def write(self, record):
        self.handle.write(json.dumps(record, ensure_ascii=False, default=list) + "\n")
        self.handle.flush()


def compact(observation):
    if not observation:
        return None
    return {key: observation.get(key) for key in ("kind", "path", "first", "last", "query", "hit_count")
            if key in observation}


def logged_call(call, log, component):
    def run(system, context, schema, *, model=None):
        record = {**log.context, "component": component}
        if component == "navigation":
            key = (log.context.get("trial"), log.context.get("question"))
            log.calls[key] = log.calls.get(key, 0) + 1
            record.update(step=context.get("step"),
                          candidates=[item["path"] for item in context.get("files", ())],
                          inspectable_ids=context.get("inspectable_ids"),
                          allowed_actions=schema["properties"]["action"]["enum"],
                          last_observation=compact(context.get("last_observation")))
        else:
            record.update(model_context=context, allowed=schema["properties"]["view"]["enum"])
        try:
            decision, timing = call(system, context, schema, model=model)
        except ollama_client.ModelError as exc:
            log.write({**record, "error": str(exc)})
            raise
        log.write({**record, "decision": decision, "timing": timing})
        return decision, timing
    return run


def logged_route(route, log, cases):
    def run(data, question, **options):
        if not options.get("use_model", True):
            return route(data, question, **options)
        log.context["question"] = question
        result = route(data, question, **options)
        repository, expected, expected_view = cases[question]
        key = (log.context.get("trial"), question)
        log.write({**log.context, "component": "navigation_outcome", "repository": repository,
                   "expected": expected, "expected_view": expected_view, "source": result["source"],
                   "paths": result["paths"], "view": result["view"],
                   "first_correct": bool(result["paths"]) and result["paths"][0] == expected,
                   "model_calls": log.calls.get(key, 0), "reason": result.get("reason"),
                   "events": result.get("events", [])})
        return result
    return run


def payload_override(options):
    def build(url, data=None, headers=None):
        if options and data:
            payload = json.loads(data)
            payload.setdefault("options", {}).update(options)
            data = json.dumps(payload).encode()
        return UrllibRequest(url, data, headers or {})
    return build


def ollama_metadata(model):
    base = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
    opener = build_opener(ProxyHandler({}))
    meta = {"url": base}
    try:
        with opener.open(base + "/api/version", timeout=5) as response:
            meta["version"] = json.loads(response.read(4096)).get("version")
        with opener.open(base + "/api/tags", timeout=5) as response:
            tags = json.loads(response.read(1 << 20)).get("models", [])
        match = next((m for m in tags if m.get("name") == model or m.get("model") == model), {})
        meta["digest"] = match.get("digest")
        meta["quantization"] = (match.get("details") or {}).get("quantization_level")
    except Exception as exc:  # metadata is best effort; the run records the failure
        meta["error"] = f"{type(exc).__name__}: {exc}"
    return meta


def check(summary, calls_max, n_cases):
    loop, weighted = summary["qwen_with_fallback"], summary["weighted_lexical"]
    return {
        "valid_routes": loop["fallbacks"] <= 20 - CRITERIA["valid_routes_min"],
        "top1_margin": loop["top1"] - weighted["top1"] >= CRITERIA["top1_margin_min"],
        "median_seconds": loop["median_seconds"] <= CRITERIA["median_seconds_max"],
        "model_calls": calls_max <= CRITERIA["model_calls_max"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repos", type=Path, required=True)
    parser.add_argument("--trials", type=int, default=3)
    parser.add_argument("--model", help="Installed Ollama tag (default: MODEL_NAME or qwen3.5:4b)")
    parser.add_argument("--temperature", type=float, help="Override the app's temperature 0")
    parser.add_argument("--seed", type=int, help="Override the app's seed 42")
    parser.add_argument("--seed-per-trial", action="store_true", help="Use seed + trial index")
    parser.add_argument("--cases", type=Path, help="Cases file (default benchmarks/cases.json)")
    parser.add_argument("--label", default="trials")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()

    model = args.model or ollama_client.model_name()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = args.out or ROOT / "benchmarks" / "trials" / f"{stamp}-{args.label}"
    out.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((args.cases or ROOT / "benchmarks/cases.json").read_text(encoding="utf-8"))
    cases = {q: (name, expected, view) for name, spec in manifest.items()
             for q, expected, view, _ in spec["cases"]}

    log = Log(out / "decisions.jsonl")
    repo_agent.ask = logged_call(repo_agent.ask, log, "navigation")
    agent.ask = logged_call(agent.ask, log, "execution")
    evaluate.explore = logged_route(evaluate.explore, log, cases)

    run = {"label": args.label, "cases_file": str(args.cases or "benchmarks/cases.json"), "env_flags": {k: v for k, v in os.environ.items() if k.startswith("CODELENS_")}, "started_utc": stamp, "model": model, "trials": args.trials,
           "python": platform.python_version(), "platform": platform.platform(),
           "ollama": ollama_metadata(model), "criteria": CRITERIA,
           "overrides": {"temperature": args.temperature, "seed": args.seed,
                         "seed_per_trial": args.seed_per_trial},
           "app_defaults": {"temperature": 0, "seed": 42}, "per_trial": []}
    for trial in range(args.trials):
        options = {}
        if args.temperature is not None:
            options["temperature"] = args.temperature
        if args.seed is not None or args.seed_per_trial:
            options["seed"] = (42 if args.seed is None else args.seed) + (trial if args.seed_per_trial else 0)
        ollama_client.Request = payload_override(options)
        log.context = {"trial": trial, "options": options or "app defaults"}
        report = evaluate.evaluate(args.repos, model=args.model, cases_path=args.cases)
        (out / f"trial-{trial}.json").write_text(json.dumps(report, indent=2, default=list) + "\n",
                                                 encoding="utf-8")
        calls_max = max((n for (t, _), n in log.calls.items() if t == trial), default=0)
        summary = report["navigation_summary"]
        run["per_trial"].append({"trial": trial, "options": options, "navigation": summary,
                                 "execution": report["execution_summary"], "max_model_calls": calls_max,
                                 "criteria_met": check(summary, calls_max, len(cases))})
        print(json.dumps(run["per_trial"][-1]))

    loops = [t["navigation"]["qwen_with_fallback"] for t in run["per_trial"]]
    firsts = {}
    for line in (out / "decisions.jsonl").read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        if record["component"] == "navigation_outcome":
            firsts.setdefault(record["question"], set()).add(record["paths"][0] if record["paths"] else None)
    run["aggregate"] = {
        "loop_top1": {"min": min(t["top1"] for t in loops), "max": max(t["top1"] for t in loops),
                      "mean": round(statistics.mean(t["top1"] for t in loops), 2)},
        "loop_top3": {"min": min(t["top3"] for t in loops), "max": max(t["top3"] for t in loops)},
        "loop_view_matches": {"min": min(t["view_matches"] for t in loops),
                              "max": max(t["view_matches"] for t in loops)},
        "loop_fallbacks_total": sum(t["fallbacks"] for t in loops),
        "loop_median_seconds": [t["median_seconds"] for t in loops],
        "cases_with_identical_first_file_across_trials": sum(len(v) == 1 for v in firsts.values()),
        "all_criteria_met_every_trial": all(all(t["criteria_met"].values()) for t in run["per_trial"]),
    }
    (out / "summary.json").write_text(json.dumps(run, indent=2, default=list) + "\n", encoding="utf-8")
    print(json.dumps(run["aggregate"], indent=2))
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
