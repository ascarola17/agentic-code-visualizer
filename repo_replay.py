"""Bounded, replayable receipts of repository navigation, not model reasoning."""

from repo_index import source_window


def record_navigation(question, matches, plan, *, exact_path=None):
    """Capture the real shortlist and validated result without retaining source in the receipt."""
    return {
        "question": question[:500],
        "ranks": {item["path"]: rank for rank, item in enumerate(matches[:100], 1)},
        "shortlist": {path: i for i, path in enumerate(plan["shortlist"])},
        "model_inputs": tuple(plan["model_inputs"]),
        "exact_path": exact_path,
        "attempted": plan["model_attempted"],
        "route": tuple(plan["paths"]),
        "source": plan["source"],
        "view": plan["view"],
        "fallback": bool(plan.get("reason")),
        "events": tuple(plan.get("events", ())),
    }


def replay_for_file(record, item, by_path=None):
    """Project a shared receipt onto the selected file; preview never implies a model read."""
    path = item["path"]
    rank = record["ranks"].get(path)
    slot = record["shortlist"].get(path)
    sent = record["model_inputs"][slot] if slot is not None and record["attempted"] else None
    route = record["route"]
    position = route.index(path) + 1 if path in route else None
    steps = [{
        "label": "Ranked",
        "title": f"Search result #{rank}" if rank is not None else "Not in the recorded results",
        "note": ("An exact indexed path match was placed first." if path == record["exact_path"] else
                 "Weighted search ranked this file among the recorded matches."
                 if rank is not None else "This file was not in the first 100 recorded search matches."),
    }, {
        "label": "Shortlisted",
        "title": ("Included in Qwen request" if sent is not None else
                  "Shortlisted without Qwen" if slot is not None else "Not shortlisted"),
        "note": (("The attempted request carried indexed metadata, not source code. No valid model result was used."
                  if record["fallback"] else "Only indexed metadata was included, not source code.") if sent is not None else
                 "The search included this file among the first ten; no model request included it."
                 if slot is not None else "The file was not in the first ten candidates."),
        "metadata": sent,
    }]
    inspected = False
    for event in record.get("events", ()):
        round_number = event["step"]
        if event["kind"] == "inspect":
            same_file = event["path"] == path
            inspected |= same_file
            has_lines = event["last"] >= event["first"]
            span = f"lines {event['first']}–{event['last']}" if has_lines else "an empty excerpt"
            inspected_item = (by_path or {}).get(event["path"], item if same_file else None)
            preview = None
            if has_lines and inspected_item and event["last"] <= inspected_item.get("lines", 0):
                start = event["first"]
                count = min(9, event["last"] - start + 1)
                excerpt, _, _ = source_window(inspected_item, start, line_count=count, char_limit=1400)
                preview = {"start": start, "lines": excerpt.split("\n")}
            steps.append({
                "label": f"Inspect {round_number}",
                "preview": preview,
                "title": "Qwen requested this source window" if same_file else "Qwen inspected another file",
                "note": (f"Read-only inspection: {event['path']} ({span}). "
                         "Replay keeps the location, not the text sent to the model."),
                "inspection": {"path": event["path"], "first": event["first"], "last": event["last"]}
                if has_lines else None,
            })
        else:
            candidates = dict(zip(event["candidate_paths"], event["model_inputs"]))
            order = event["paths"]
            refined_rank = order.index(path) + 1 if path in order else None
            details = (f"This file ranked #{refined_rank} in that search." if refined_rank
                       else "This file did not appear among the first ten refinement results.")
            steps.append({
                "label": f"Search {round_number}",
                "title": "Qwen refined the search",
                "note": f"Query: {event['query']}. {details}",
                "metadata": candidates.get(path),
            })
    outcome = ("Qwen" if record["source"] == "model" else
               "Weighted search fallback" if record["fallback"] else "Weighted search")
    steps.append({
        "label": "Result",
        "title": ("Opened first" if position == 1 else f"Suggested follow-up #{position - 1}"
                  if position else "Not on the returned route"),
        "note": (f"{outcome} selected {route[0]} in {record['view']} view."
                 if route else f"{outcome} returned no route."),
        "route": list(route),
    })
    # Show one bounded, indexed source window as an optional reader aid, never as input.
    declaration = next((entry for entry in item["symbols"][:16]
                        if 1 <= entry["line"] <= item["lines"]), None)
    line = declaration["line"] if declaration else 1
    first = max(1, line - 3)
    if item["lines"]:
        excerpt, _, _ = source_window(item, first, line_count=9, char_limit=1400)
    else:
        excerpt = ""
    return {
        "file": path, "question": record["question"], "steps": steps,
        "source_start": first, "source_lines": excerpt.split("\n") if excerpt else [],
        "anchor": line if declaration else None,
        "inspected": inspected,
    }
