"""Build a bounded static index and a weighted inverted search index."""
import ast
import heapq
import math
import os
import posixpath
import re
import stat
import zlib
from bisect import bisect_right
from collections import defaultdict, deque
from pathlib import Path, PurePosixPath

SKIP = {"node_modules", "venv", "dist", "build", "__pycache__", "vendor", "site-packages",
        "coverage", "target", "generated"}
PY = {".py", ".pyi"}
JS = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".mts", ".cts"}
LANGUAGES = {ext: "Python" for ext in PY} | {
    ext: "JavaScript / TypeScript" for ext in JS
} | {".go": "Go", ".rs": "Rust", ".java": "Java", ".cs": "C#", ".rb": "Ruby",
     ".c": "C / C++", ".cc": "C / C++", ".cpp": "C / C++", ".h": "C / C++",
     ".hpp": "C / C++", ".kt": "Kotlin", ".swift": "Swift", ".vue": "Vue", ".svelte": "Svelte"}
MAX_FILES = 30_000
MAX_FILE_BYTES = 512_000
MAX_SCANNED_BYTES = 128_000_000
STOP = set("a an and are as be by code do does file find for from how i in is it me of or "
           "show tell that the this to what when where which who with work works can should".split())
JS_TOKEN = re.compile(r"""//[^\n]*|/\*[\s\S]*?\*/|("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`)|([A-Za-z_$][\w$]*|[^\s])""")
JS_DECLARATIONS = {"class", "function", "interface", "type", "enum", "const", "let", "var"}


def tokens(value):
    value = re.sub(r"([A-Z])([A-Z][a-z])", r"\1 \2", value)
    value = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", value)
    return set(re.findall(r"[^\W_]+", value.casefold())) - STOP


def _python(source):
    imports, symbols = [], []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            symbols.append({"name": node.name, "line": node.lineno, "kind": type(node).__name__})
        elif isinstance(node, ast.Import):
            imports.extend((alias.name, (), node.lineno, node.end_lineno) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imports.append(("." * node.level + (node.module or ""), tuple(a.name for a in node.names),
                            node.lineno, node.end_lineno))
    return imports, symbols


def _javascript(source):
    matches = [match for match in JS_TOKEN.finditer(source) if match.lastindex]
    values = [match.group() for match in matches]
    imports, symbols = [], []
    line_starts = [0] + [match.end() for match in re.finditer("\n", source)]
    for i, token in enumerate(values[:-1]):
        following = values[i + 1]
        if token in {"from", "import"} and matches[i + 1].lastindex == 1:
            line = bisect_right(line_starts, matches[i].start())
            last = bisect_right(line_starts, matches[i + 1].end() - 1)
            imports.append((following[1:-1], (), line, last))
        elif token in {"require", "import"} and following == "(" and i + 2 < len(matches):
            if matches[i + 2].lastindex == 1:
                line = bisect_right(line_starts, matches[i].start())
                last = bisect_right(line_starts, matches[i + 2].end() - 1)
                imports.append((values[i + 2][1:-1], (), line, last))
        elif token in JS_DECLARATIONS and re.fullmatch(r"[A-Za-z_$][\w$]*", following):
            symbols.append({"name": following, "line": bisect_right(line_starts, matches[i].start()),
                            "kind": token})
    return imports, symbols


def _resolve(file, name, members, paths, python_roots):
    parent = PurePosixPath(file).parent
    if PurePosixPath(file).suffix in PY:
        level = len(name) - len(name.lstrip("."))
        stem = name.lstrip(".").replace(".", "/")
        if level > len(parent.parts) + 1:
            return []
        roots = ([PurePosixPath(*parent.parts[:len(parent.parts) - level + 1])] if level
                 else python_roots)
        for root in roots:
            base = root / stem
            base_path = base.as_posix()
            options = [base_path + ext for ext in (".py", ".pyi")] + [
                (base / "__init__.py").as_posix(), (base / "__init__.pyi").as_posix()]
            target = next((p for p in options if p in paths), None)
            children = []
            if target is None or PurePosixPath(target).stem == "__init__":
                for member in members:
                    child = (base / member).as_posix()
                    target_child = next((p for p in (child + ".py", child + ".pyi",
                                                     child + "/__init__.py") if p in paths), None)
                    if target_child:
                        children.append(target_child)
            if target or children:
                return ([target] if target else []) + children
    elif name.startswith("."):
        base = posixpath.normpath(posixpath.join(parent.as_posix(), name))
        suffix = PurePosixPath(base).suffix
        aliases = {".js": (".ts", ".tsx"), ".jsx": (".tsx",), ".mjs": (".mts",), ".cjs": (".cts",)}
        options = [base] + [base.removesuffix(suffix) + ext for ext in aliases.get(suffix, ())]
        options += [base + ext for ext in sorted(JS)] + [base + "/index" + ext for ext in sorted(JS)]
        return [next(p for p in options if p in paths)] if any(p in paths for p in options) else []
    return []


def _reparse(path):
    info = path.lstat()
    return bool(getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT) or path.is_symlink()


def filesystem_path(path):
    """Use the Windows extended namespace for paths beyond MAX_PATH."""
    path = Path(os.path.abspath(path))
    if os.name != "nt":
        return path
    name = str(path)
    if name.startswith("\\\\?\\"):
        return path
    if name.startswith("\\\\"):
        return Path("\\\\?\\UNC\\" + name[2:])
    return Path("\\\\?\\" + name)


def index(root, limit=MAX_FILES):
    root = filesystem_path(filesystem_path(root).resolve(strict=True))
    if not root.is_dir():
        raise ValueError("Choose an existing repository directory.")
    if not 1 <= limit <= MAX_FILES:
        raise ValueError(f"File limit must be between 1 and {MAX_FILES:,}.")
    files, refs = {}, {}
    skipped = defaultdict(int)
    scanned_bytes = 0
    truncated = False
    def walk_error(_):
        skipped["unreadable directory"] += 1

    for folder, dirs, names in os.walk(root, followlinks=False, onerror=walk_error):
        directory = Path(folder)
        allowed = []
        for name in sorted(dirs):
            if name.startswith(".") or name in SKIP:
                continue
            try:
                if not _reparse(directory / name):
                    allowed.append(name)
            except OSError:
                skipped["unreadable directory"] += 1
        dirs[:] = allowed
        for name in sorted(names):
            path = directory / name
            ext = path.suffix.casefold()
            if ext not in LANGUAGES:
                continue
            try:
                if _reparse(path) or not stat.S_ISREG(path.lstat().st_mode):
                    continue
                size = path.stat().st_size
                if size > MAX_FILE_BYTES:
                    skipped["oversize file"] += 1
                    continue
                if len(files) >= limit or scanned_bytes + size > MAX_SCANNED_BYTES:
                    truncated = True
                    break
                with path.open("rb") as stream:
                    blob = stream.read(MAX_FILE_BYTES + 1)
                scanned_bytes += len(blob)
                if len(blob) > MAX_FILE_BYTES or b"\0" in blob:
                    skipped["binary or oversize file"] += 1
                    continue
            except OSError:
                skipped["unreadable file"] += 1
                continue

            source = blob.decode("utf-8-sig", errors="replace")
            rel = path.relative_to(root).as_posix()
            line_count = len(source.splitlines())
            imports, symbols = [], []
            if ext in PY or ext in JS:
                try:
                    imports, symbols = (_python if ext in PY else _javascript)(source)
                except (SyntaxError, RecursionError, ValueError):
                    skipped["parse failure"] += 1
            refs[rel] = imports
            files[rel] = {"path": rel, "language": LANGUAGES[ext], "lines": line_count,
                          "symbols": sorted(symbols, key=lambda s: s["line"]),
                          "imports": list(dict.fromkeys(name for name, *_ in imports)),
                          "source_data": zlib.compress(blob, level=3)}

        if truncated:
            break

    roots = [PurePosixPath(name) for name in ("src", ".", "Lib") if (root / name).is_dir()]
    import_sites, incoming, outgoing = {}, defaultdict(list), defaultdict(list)
    postings = defaultdict(dict)
    for path, item in files.items():
        package_parent = PurePosixPath(path).parent
        original_parent = package_parent
        while ((package_parent / "__init__.py").as_posix() in files
               or (package_parent / "__init__.pyi").as_posix() in files):
            if package_parent == package_parent.parent:
                break
            package_parent = package_parent.parent
        file_roots = roots if package_parent == original_parent else list(dict.fromkeys([package_parent, *roots]))
        for name, members, first, last in refs[path]:
            for target in _resolve(path, name, members, files, file_roots):
                if target != path:
                    edge = (path, target)
                    site = (first, last)
                    import_sites[edge] = min(import_sites.get(edge, site), site)
        fields = ((5, PurePosixPath(path).stem), (2, path),
                  (6, " ".join(s["name"] for s in item["symbols"])),
                  (1, " ".join(item["imports"])))
        for weight, value in fields:
            for token in tokens(value):
                postings[token][path] = postings[token].get(path, 0) + weight
        exact_names = {PurePosixPath(path).stem.casefold()} | {s["name"].casefold() for s in item["symbols"]}
        for name in exact_names:
            postings[f"={name}"][path] = 100
    edges = sorted(import_sites)
    for left, right in edges:
        outgoing[left].append(right)
        incoming[right].append(left)
    return {"files": list(files.values()), "by_path": files, "edges": edges, "postings": postings,
            "incoming": incoming, "outgoing": outgoing, "import_sites": import_sites,
            "truncated": truncated, "skipped": dict(skipped),
            "scanned_bytes": scanned_bytes}


def source_window(item, first=1, line_count=120, char_limit=20_000):
    """Open a small window from the indexed snapshot, including after a clone is cleaned up."""
    lines = zlib.decompress(item["source_data"]).decode("utf-8-sig", errors="replace").splitlines()
    if not 1 <= first <= max(1, len(lines)):
        raise ValueError("Source start is outside the file.")
    excerpt = lines[first - 1:first - 1 + line_count]
    text, used, clipped = [], 0, False
    for line in excerpt:
        if used + len(line) > char_limit:
            if not text:
                text.append(line[:char_limit])
            clipped = True
            break
        text.append(line)
        used += len(line) + 1
    return "\n".join(text), first + len(text) - 1, clipped


def search(data, question, limit=12):
    if not question.strip():
        return [data["by_path"][p] for p in sorted(data["by_path"])[:limit]]
    scores = defaultdict(float)
    terms = tokens(question)
    if re.fullmatch(r"[A-Za-z_$][\w$]*", question.strip()):
        terms.add("=" + question.strip().casefold())
    for term in sorted(terms):
        hits = data["postings"].get(term, {})
        rarity = 1 + math.log((1 + len(data["files"])) / (1 + len(hits)))
        for path, weight in hits.items():
            scores[path] += weight * rarity
    include_tests = bool(terms & {"test", "tests", "fixture", "fixtures"})
    for path in scores:
        if not include_tests and any(p in {"test", "tests", "fixtures", "examples"}
                                     for p in PurePosixPath(path).parts[:-1]):
            scores[path] *= 0.72
    ranked = heapq.nsmallest(limit, scores, key=lambda path: (-scores[path], path))
    return [data["by_path"][path] for path in ranked]


def folder_for(path):
    return path.rpartition("/")[0] or "."


def folder_index(data):
    """Aggregate cross-folder file edges and pick a representative file per folder."""
    representative, counts, activity = {}, defaultdict(int), {}
    by_file = {path: folder_for(path) for path in data["by_path"]}
    for path, folder in by_file.items():
        counts[folder] += 1
        rank = (-(len(data["incoming"].get(path, ())) + len(data["outgoing"].get(path, ()))), path)
        if folder not in activity or rank < activity[folder]:
            activity[folder] = rank
            representative[folder] = path
    weights = defaultdict(int)
    for source, target in data["edges"]:
        left, right = by_file[source], by_file[target]
        if left != right:
            weights[left, right] += 1
    outgoing, incoming = defaultdict(list), defaultdict(list)
    for left, right in sorted(weights, key=lambda edge: (-weights[edge], edge)):
        outgoing[left].append(right)
        incoming[right].append(left)
    return {"by_path": representative, "outgoing": outgoing, "incoming": incoming,
            "weights": weights, "counts": counts}


def folder_neighborhood(folders, focus, *, depth=1, direction="Both"):
    graph = neighborhood(folders, focus, depth=depth, direction=direction)
    for node in graph["nodes"]:
        folder = node["path"]
        node["label"] = folder.rsplit("/", 1)[-1] if folder != "." else "Repository root"
        count = folders["counts"][folder]
        node["subtitle"] = f"{count:,} {'file' if count == 1 else 'files'}"
    graph["edges"] = [(left, right, folders["weights"][left, right]) for left, right in graph["edges"]]
    return graph


def importer_counts(data, focus):
    """Count distinct direct and indirect importers across the indexed graph."""
    incoming = data["incoming"]
    direct = set(incoming.get(focus, ())) - {focus}
    visited = direct | {focus}
    pending = list(direct)
    while pending:
        for path in incoming.get(pending.pop(), ()):
            if path not in visited:
                visited.add(path)
                pending.append(path)
    return len(direct), len(visited) - len(direct) - 1


def neighborhood(data, focus, *, depth=1, direction="Both", limit=45):
    """Choose a deterministic bounded neighborhood without walking the full edge list."""
    directions = {"Both": ("outgoing", "incoming"), "Imports": ("outgoing",),
                  "Imported by": ("incoming",)}[direction]
    if focus not in data["by_path"]:
        raise ValueError("Unknown graph focus.")
    nodes = {focus: 0}
    distance = {focus: 0}
    queue = deque([focus])
    clipped = False
    while queue:
        path = queue.popleft()
        hops = distance[path]
        level = nodes[path]
        if hops >= depth:
            continue
        for key in directions:
            for neighbor in data[key].get(path, ()):
                if neighbor in nodes:
                    continue
                if len(nodes) >= limit:
                    clipped = True
                    break
                nodes[neighbor] = level + (1 if key == "outgoing" else -1)
                distance[neighbor] = hops + 1
                queue.append(neighbor)
    edges = [(path, target) for path in nodes for target in data["outgoing"].get(path, ())
             if target in nodes]
    if direction != "Both":
        allowed = (lambda level: level >= 0) if direction == "Imports" else (lambda level: level <= 0)
        edges = [(a, b) for a, b in edges if allowed(nodes[a]) and allowed(nodes[b])]
    edge_cap = 220
    edges.sort(key=lambda pair: (focus not in pair, abs(nodes[pair[0]]) + abs(nodes[pair[1]]), pair))
    return {"nodes": [{"path": path, "layer": layer, "hops": distance[path]} for path, layer in nodes.items()],
            "edges": edges[:edge_cap], "clipped": clipped or len(edges) > edge_cap}
