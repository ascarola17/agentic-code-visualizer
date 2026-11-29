"""Measure indexing and graph construction on the pinned TypeScript tree."""
import argparse
import json
import subprocess
import time
from pathlib import Path

from repo_index import index, neighborhood, search

COMMIT = "68cead182cc24afdc3f1ce7c8ff5853aba14b65a"
TARGET = "src/compiler/scanner.ts"


def measure(root):
    git = ["git", "-C", str(root), "-c", "core.longpaths=true"]
    commit = subprocess.check_output([*git, "rev-parse", "HEAD"], text=True).strip()
    status = subprocess.check_output([*git, "status", "--porcelain"], text=True).strip()
    if commit != COMMIT or status:
        raise ValueError(f"TypeScript must be a clean checkout of {COMMIT}.")
    start = time.perf_counter()
    data = index(root)
    index_time = time.perf_counter() - start
    start = time.perf_counter()
    hits = search(data, "createScanner", 3)
    search_time = time.perf_counter() - start
    start = time.perf_counter()
    graph = neighborhood(data, TARGET, depth=2)
    graph_time = time.perf_counter() - start
    return {"commit": commit, "files": len(data["files"]), "imports": len(data["edges"]),
            "scanned_bytes": data["scanned_bytes"], "index_seconds": round(index_time, 4),
            "indexed_portion_only": data["truncated"], "index_notes": data["skipped"],
            "search_query": "createScanner", "search_top3": [item["path"] for item in hits],
            "search_seconds": round(search_time, 6),
            "graph_focus": TARGET, "graph_depth": 2, "graph_nodes": len(graph["nodes"]),
            "graph_edges": len(graph["edges"]), "graph_clipped": graph["clipped"],
            "graph_seconds": round(graph_time, 6)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = json.dumps(measure(args.root), indent=2) + "\n"
    if args.output:
        args.output.write_text(result, encoding="utf-8")
    print(result, end="")
