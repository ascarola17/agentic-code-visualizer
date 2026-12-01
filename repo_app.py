"""Repository workspace."""
import ast
import re
import zlib
from collections import Counter, defaultdict
from contextlib import nullcontext
from pathlib import PurePosixPath
from uuid import uuid4

import streamlit as st

from repo_agent import explore
from repo_index import (folder_for, folder_index, folder_neighborhood, importer_counts, neighborhood, search,
                        source_window)
from repo_source import load_repository
from repo_replay import record_navigation, replay_for_file
from ui import (canvas, file_heading, plain_sentence, repository_summary, route_panel, show_heading, source_panel,
                start_here, styles)


JS_NAMED_IMPORT = re.compile(r"""import\s*(?:type\s+)?\{([^}]*)\}\s*from\s*["']([^"']+)["']""")


# Test hooks that say nothing about what a file is for.
UNINFORMATIVE = {"setUp", "tearDown", "setUpClass", "tearDownClass"}


def source_text(item):
    return zlib.decompress(item["source_data"]).decode("utf-8-sig", errors="replace")


# Leading comments that configure tools or state a licence say nothing about what a file is for.
COMMENT_NOISE = re.compile(r"eslint|prettier|istanbul|jshint|@ts-|@flow|@jsx|@license|copyright|\(c\)|©|licen[sc]e|spdx|"
                           r"use strict", re.IGNORECASE)


def leading_comment(source):
    """Return the text of the comment a JavaScript or TypeScript file opens with."""
    rest = source.lstrip("\ufeff")
    if rest.startswith("#!"):
        rest = rest.partition("\n")[2]
    rest = rest.lstrip()
    if rest.startswith("/*"):
        lines = [line.strip().lstrip("*").strip() for line in rest[2:rest.find("*/", 2)].splitlines()] if "*/" in rest else []
    else:
        lines = []
        for line in rest.splitlines():
            if not line.lstrip().startswith("//"):
                break
            lines.append(line.strip().lstrip("/").strip())
    return "\n".join(line for line in lines if line and not COMMENT_NOISE.search(line))


def first_sentence(text, limit=140):
    """Return the opening sentence of a docstring or comment, with its wrapped lines joined."""
    paragraph = []
    for line in text.strip().splitlines():
        if not line.strip():
            break
        paragraph.append(line.strip())
    sentence = re.split(r"(?<=[.!?])\s", " ".join(paragraph), maxsplit=1)[0]
    return sentence if len(sentence) <= limit else sentence[:limit].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def describe_file(data, path):
    """Return the first sentence a file's author wrote about it, or nothing. It is never generated."""
    known = data.setdefault("descriptions", {})
    if path not in known:
        item, text = data["by_path"][path], ""
        if item["language"] == "Python":
            try:
                text = ast.get_docstring(ast.parse(source_text(item))) or ""
            except (SyntaxError, RecursionError, ValueError):
                text = ""
        elif item["language"] == "JavaScript / TypeScript":
            text = leading_comment(source_text(item))
        known[path] = first_sentence(text)
    return known[path]


def imported_names(item):
    """Map each imported module's last name to the names this file takes from it."""
    used = defaultdict(set)
    source = source_text(item)
    if item["language"] != "Python":
        for names, module in JS_NAMED_IMPORT.findall(source):
            used[PurePosixPath(module).stem].update(name.split(" as ")[0].strip() for name in names.split(","))
        return used
    try:
        tree = ast.parse(source)
    except (SyntaxError, RecursionError, ValueError):
        return used
    aliases = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            used[node.module.rpartition(".")[2]].update(alias.name for alias in node.names)
        elif isinstance(node, ast.Import):
            aliases.update({alias.asname or alias.name: alias.name.rpartition(".")[2]
                            for alias in node.names if alias.asname or "." not in alias.name})
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in aliases:
            used[aliases[node.value.id]].add(node.attr)
    return used


def declaration_spans(item):
    """Give the line count of each declaration, keyed by its name and first line."""
    spans = {}
    if item["language"] == "Python":
        try:
            for node in ast.walk(ast.parse(source_text(item))):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    spans[node.name, node.lineno] = (node.end_lineno or node.lineno) - node.lineno + 1
            return spans
        except (SyntaxError, RecursionError, ValueError):
            spans.clear()
    # Without a syntax tree, a declaration is taken to run until the next one starts.
    symbols = item["symbols"]
    for symbol, following in zip(symbols, [*symbols[1:], {"line": item["lines"] + 1}]):
        spans[symbol["name"], symbol["line"]] = max(1, following["line"] - symbol["line"])
    return spans


def ranked_symbols(data, path):
    """List a file's public declarations, most telling first.

    Names other indexed files import come first. The rest follow with a declaration named after the
    file ahead of the others, and longer declarations ahead of shorter ones.
    """
    ranked = data.setdefault("ranked_symbols", {})
    if path not in ranked:
        parsed = data.setdefault("imported_names", {})
        module = PurePosixPath(path)
        stem = module.parent.name if module.stem in {"__init__", "index"} else module.stem
        uses = Counter()
        for importer in data["incoming"].get(path, ())[:80]:
            if importer not in parsed:
                parsed[importer] = imported_names(data["by_path"][importer])
            uses.update(parsed[importer].get(stem, ()))
        public = {}
        for symbol in data["by_path"][path]["symbols"]:
            if not symbol["name"].startswith("_") and symbol["name"] not in UNINFORMATIVE:
                public.setdefault(symbol["name"], symbol)
        spans = declaration_spans(data["by_path"][path])
        plain = lambda name: name.replace("_", "").casefold()
        ranked[path] = sorted(
            ({**symbol, "uses": uses[symbol["name"]]} for symbol in public.values()),
            key=lambda symbol: (-symbol["uses"], plain(symbol["name"]) != plain(stem),
                                -spans.get((symbol["name"], symbol["line"]), 1), symbol["line"]))
    return ranked[path]


def short_names(paths):
    """Name each file by its last part, adding its folder where that alone would not tell files apart."""
    parts = {path: PurePosixPath(path) for path in paths}
    shared = Counter(part.name for part in parts.values())
    return {path: part.name if shared[part.name] == 1 and part.stem not in {"__init__", "index"}
            else "/".join(part.parts[-2:]) for path, part in parts.items()}


def connection_sentence(name, uses, used_by, one="file", many="files", shown=4):
    """Say in one plain sentence what the focus uses and what uses it, most connected first."""
    def listing(names):
        more = len(names) - shown
        return (f'{len(names):,} {one if len(names) == 1 else many} ({", ".join(names[:shown])}'
                f'{f" and {more:,} more" if more > 0 else ""})')

    left = f"uses {listing(uses)}" if uses else f"uses no other {one} in this repository"
    right = f"is used by {listing(used_by)}" if used_by else f"is not used by any other {one}"
    return f"{name} {left} and {right}."


def direct_graph(data, focus, direction, opened, keep=8, per_side=False, busy=None, limit=45, edge_cap=220):
    """Build the focus's own graph: its most connected direct neighbours, with the rest of each side
    folded into one card that reads "N more". A side listed in `opened` shows all of its members.

    `data` holds "outgoing" and "incoming" maps, for files or for folders. `keep` neighbours stay
    in view across both sides, or on each side with `per_side`. `busy` is the sort key that puts the
    most connected first.
    """
    busy = busy or (lambda path: (-(len(data["incoming"].get(path, ())) + len(data["outgoing"].get(path, ()))), path))
    sides = {}
    if direction != "Imported by":
        sides["imports"] = sorted(data["outgoing"].get(focus, ()), key=busy)
    if direction != "Imports":
        sides["importers"] = sorted((path for path in data["incoming"].get(focus, ())
                                     if path not in sides.get("imports", ())), key=busy)
    kept = ({path for members in sides.values() for path in members[:keep]} if per_side else
            set(sorted((path for members in sides.values() for path in members), key=busy)[:keep]))
    nodes, folded, room, clipped = [{"path": focus, "layer": 0, "hops": 0}], [], limit - 1, False
    for side, members in sides.items():
        layer = 1 if side == "imports" else -1
        visible = (members if side in opened else [path for path in members if path in kept])[:room]
        room -= len(visible)
        nodes += [{"path": path, "layer": layer, "hops": 1} for path in visible]
        if len(members) > len(visible):
            # An opened side only keeps a card when the graph's size limit cut it short.
            clipped = clipped or side in opened
            folded.append({"path": f"//more/{side}", "more": side, "count": len(members) - len(visible),
                           "layer": layer, "hops": 1, "open": side not in opened})
    shown = {node["path"] for node in nodes}
    edges = sorted((path, target) for path in shown for target in data["outgoing"].get(path, ()) if target in shown)
    edges = edges[:edge_cap] + [(focus, node["path"]) if node["more"] == "imports" else (node["path"], focus)
                                for node in folded]
    return {"nodes": nodes + folded, "edges": edges, "clipped": clipped or len(edges) - len(folded) >= edge_cap}


TEST_FOLDERS = {"test", "tests", "__tests__", "spec", "specs"}
# Folders whose files run on their own but are not where the project itself starts.
SIDE_FOLDERS = TEST_FOLDERS | {"example", "examples", "doc", "docs", "benchmark", "benchmarks"}


def is_test(path):
    part = PurePosixPath(path)
    stem = part.name.partition(".")[0]
    return (bool(TEST_FOLDERS & set(part.parts[:-1])) or stem.startswith("test_") or stem.endswith("_test")
            or stem == "conftest" or ".test." in part.name or ".spec." in part.name)


def repository_overview(data, core_count=5, start_count=6):
    """Gather a newcomer's first look from the index: folders, the most used files, the files nothing
    else imports, and questions built from the names of the most used files."""
    if "overview" not in data:
        used_by = lambda path: len(data["incoming"].get(path, ()))
        uses = lambda path: len(data["outgoing"].get(path, ()))
        folders = Counter(path.partition("/")[0] if "/" in path else "." for path in data["by_path"])
        core = sorted((path for path in data["by_path"] if used_by(path)), key=lambda path: (-used_by(path), path))[:core_count]
        starts = sorted((path for path in data["by_path"] if uses(path) and not used_by(path) and not is_test(path)
                         and not SIDE_FOLDERS & set(PurePosixPath(path).parts[:-1])),
                        key=lambda path: (-uses(path), path))
        # With no such file, the folder that holds the most core files stands in as the main package.
        homes = Counter(folder_for(path) for path in core)
        size = Counter(folder_for(path) for path in data["by_path"])
        home = min(homes, key=lambda folder: (-homes[folder], -size[folder], folder)) if homes else None
        # Questions name a declaration from each core file: the one other files import most.
        asked = list(dict.fromkeys(ranked[0]["name"] for ranked in (ranked_symbols(data, path) for path in core) if ranked))
        names = short_names([*core, *starts])
        entry = lambda path, count: {"path": path, "name": names[path], "about": describe_file(data, path), "count": count}
        data["overview"] = {
            "folders": [("Repository root" if folder == "." else folder, count)
                        for folder, count in sorted(folders.items(), key=lambda pair: (-pair[1], pair[0]))],
            "core": [entry(path, used_by(path)) for path in core],
            "starts": [entry(path, uses(path)) for path in starts[:start_count]],
            "more_starts": max(0, len(starts) - start_count),
            "main_package": None if starts or home is None else
                            {"folder": "Repository root" if home == "." else home, "count": size[home]},
            "questions": [template.format(name) for template, name in zip(
                ("Where is {} defined?", "What uses {}?", "Where is {} defined?"), asked)],
        }
    return data["overview"]


def describe_nodes(data, graph, focus, cards):
    """Add the details node cards show, using what the index already holds."""
    for node in graph["nodes"]:
        if "more" in node:
            continue
        item = data["by_path"][node["path"]]
        node.update(language=item["language"], lines=item["lines"], declarations=len(item["symbols"]))
        if cards != "rich":
            continue
        ranked = ranked_symbols(data, node["path"])
        node["names"] = [symbol["name"] for symbol in ranked[:2]]
        node["about"] = describe_file(data, node["path"])
        if node["path"] == focus:
            # The preview opens at the top-ranked declaration, else at the first one of any kind.
            first = ranked[0]["line"] if ranked else item["symbols"][0]["line"] if item["symbols"] else 1
            excerpt = source_window(item, first, line_count=7, char_limit=900)[0] if item["lines"] else ""
            node.update(preview={"first": first, "lines": [line[:120] for line in excerpt.split("\n")] if excerpt else []},
                        imports=len(data["outgoing"].get(focus, ())),
                        imported_by=len(data["incoming"].get(focus, ())))


styles()
# The heading and guide are drawn once the page knows what is loaded and which step it is on.
top = st.empty()


def show_top(step=None, compact=True):
    show_heading(top, "Explore a codebase", "Find your way from a question to the files, symbols, and imports behind it.",
                 step, compact)


with st.form("repository", border=False):
    source, location, submit = st.columns([1.2, 3, 1.1], vertical_alignment="bottom")
    with source:
        mode = st.selectbox("Repository source", ["Local directory", "Public GitHub URL"])
    with location:
        value = st.text_input("Directory or GitHub URL", placeholder="/path/to/your/repository")
    load = submit.form_submit_button("Index repository", type="primary", icon=":material/folder_open:",
                                     width="stretch")
if load:
    try:
        with st.spinner("Indexing source and resolving local imports…", show_time=True):
            name, data = load_repository(value, remote=(mode == "Public GitHub URL"))
    except (ValueError, OSError) as exc:
        # A failed load leaves nothing from the previous repository on screen.
        for key in ("repository_data", "route", "focus", "preferred_view", "graph_event", "overview",
                    "navigation_record", "source_inspection"):
            st.session_state.pop(key, None)
        st.error(str(exc))
    else:
        for key in ("route", "focus", "preferred_view", "graph_event", "navigation_record", "source_inspection"):
            st.session_state.pop(key, None)
        st.session_state["repository_data"] = (uuid4().hex, name, data)
        st.session_state["route_revision"] = 0
        st.session_state["focus_revision"] = 0
        st.session_state["overview"] = True
        if data["by_path"]:
            st.session_state["focus"] = min(
                data["by_path"],
                key=lambda path: (-(len(data["incoming"].get(path, ())) + len(data["outgoing"].get(path, ()))), path),
            )

if "repository_data" not in st.session_state:
    st.markdown(
        '<div class="cl-empty"><strong>Load a repository to start exploring.</strong>'
        '<span>Python and JavaScript / TypeScript include symbols and local import graphs. '
        'Other supported source files appear in the index.</span></div>', unsafe_allow_html=True,
    )
    show_top(compact=False)
    st.stop()

repo_id, name, data = st.session_state["repository_data"]
summary, back = st.columns([6, 1], vertical_alignment="center")
with summary:
    repository_summary(name, [
        (len(data["files"]), "source file", "source files"),
        (len(data["edges"]), "local import", "local imports"),
        (sum(len(item["symbols"]) for item in data["files"]), "declaration", "declarations"),
        (len({item["language"] for item in data["files"]}), "language", "languages"),
    ])
# Filled further down, once the page knows whether the overview is showing.
back_slot = back.empty()
if data["truncated"]:
    st.warning("The index reached its file or byte budget. Search and graphs cover the indexed portion.")
if data["skipped"]:
    st.caption("Index notes · " + " · ".join(f"{n:,} {label}" for label, n in sorted(data["skipped"].items())))
if not data["files"]:
    st.info("No supported source files were indexed.")
    show_top()
    st.stop()

with st.form(f"navigation:{repo_id}", border=False):
    query_box, a, b = st.columns([3.7, 1, 1], vertical_alignment="bottom")
    question = query_box.text_input("Find files or ask about the code", key=f"route_query:{repo_id}", max_chars=500,
                                    placeholder="Where is the request router implemented?")
    lexical = a.form_submit_button("Find files", icon=":material/search:", width="stretch")
    model = b.form_submit_button("Ask Qwen", type="primary", icon=":material/auto_awesome:", width="stretch")

if lexical or model:
    st.session_state.pop("source_inspection", None)
    if question.strip():
        matches = search(data, question, 100)
        exact = data["by_path"].get(question.strip().replace("\\", "/"))
        if exact:
            matches = [exact] + [item for item in matches if item["path"] != exact["path"]][:99]
        with st.spinner("Choosing a route through indexed files…", show_time=True) if model else nullcontext():
            plan = explore(data, question, use_model=model, matches=matches)
        st.session_state["navigation_record"] = record_navigation(question, matches, plan, exact_path=exact["path"] if exact else None)
        st.session_state["route"] = (question, plan, matches)
        st.session_state["overview"] = False
        st.session_state["preferred_view"] = plan["view"].title()
        st.session_state["route_revision"] += 1
        st.session_state["focus_revision"] += 1
        paths = plan["paths"] if model else [item["path"] for item in matches]
        if paths:
            st.session_state["focus"] = paths[0]
    else:
        st.session_state.pop("route", None)
        st.session_state.pop("navigation_record", None)

route = st.session_state.get("route")
choices = []
if route:
    query, plan, matches = route
    choices = plan["paths"] + [item["path"] for item in matches]
    if not choices:
        st.info(f"No indexed paths or symbols matched “{query}”.")
# A route with results gets a panel to the left of the file views.
routed = bool(choices)
all_paths = data["by_path"]
with st.expander("Browse indexed files"):
    page_size = 100
    page_max = (len(all_paths) - 1) // page_size + 1
    page = int(st.number_input("Page", min_value=1, max_value=page_max, step=1, key=f"file_page:{repo_id}"))
    page_paths = list(all_paths)[(page - 1) * page_size:page * page_size]
    st.dataframe([{"Path": path, "Language": all_paths[path]["language"], "Lines": all_paths[path]["lines"]}
                  for path in page_paths], hide_index=True, width="stretch", height=242)
    st.caption(f"Page {page:,} of {page_max:,}")
choices = list(dict.fromkeys(choices + page_paths))
current = st.session_state.get("focus")
if current in all_paths and current not in choices:
    choices.insert(0, current)

# Until a question is asked or a file is opened, the page introduces the repository instead of a graph.
overview = repository_overview(data) if st.session_state.get("overview") and not routed else None
if overview and overview["core"]:
    def open_file(path):
        if path in all_paths:
            st.session_state.update(focus=path, overview=False)
            st.session_state["focus_revision"] += 1

    picker = f"overview_picker:{repo_id}"
    st.selectbox("Focus file", choices, index=None, placeholder="Choose a file to open", key=picker,
                 on_change=lambda: open_file(st.session_state.get(picker)))
    start_here(overview, open_file, lambda text: st.session_state.update({f"route_query:{repo_id}": text}))
    show_top(1)
    st.stop()

# Once a file or a question has replaced the overview, this brings it back without indexing again.
if repository_overview(data)["core"]:
    def back_to_overview():
        st.session_state["overview"] = True
        st.session_state.pop("route", None)

    back_slot.button("Back to overview", type="tertiary", icon=":material/arrow_back:", on_click=back_to_overview,
                     width="stretch")

def open_source_range(location):
    target, first = location["path"], location["first"]
    st.session_state[f"source_start:{repo_id}:{target}"] = first
    st.session_state.update(focus=target, preferred_view="Source", source_inspection=location)
    st.session_state["focus_revision"] += 1
    st.session_state["route_revision"] += 1
    st.rerun()


panel, main = st.columns([1, 3.4], gap="medium") if routed else (None, st.container())
with main:
    left, right = st.columns([3, 2], vertical_alignment="top")
    with left:
        selection = st.selectbox("Focus file", choices, index=choices.index(current) if current in choices else 0,
                                 key=f'focus_picker:{repo_id}:{st.session_state["focus_revision"]}')
    with right:
        views = ["Dependencies", "Symbols", "Source", "Replay"]
        view = st.radio("File view", views, index=views.index(st.session_state.get("preferred_view", "Dependencies")),
                        key=f'view:{repo_id}:{st.session_state["route_revision"]}', horizontal=True)
        st.caption("Dependencies: links. Symbols: declarations. Source: code. Replay: search.")
    st.session_state["focus"] = selection
    # Reading a file is step two. Its connections are step three.
    show_top(3 if view == "Dependencies" else 2)
    item = all_paths[selection]
    place = folder_for(selection) if "/" in selection else "Repository root"

    if view == "Dependencies":
        a, b, c = st.columns([2, 1, 2], vertical_alignment="top")
        direction = a.selectbox("Direction", ["Both", "Imports", "Imported by"])
        a.caption("Imports: files this one uses. Imported by: files that use this one.")
        level_key = f"graph_level:{repo_id}"
        level = c.radio("Graph level", ["Files", "Folders", "Walkthrough"], key=level_key, horizontal=True)
        c.caption("One card per file, per folder, or one step at a time.")
        grouped = level == "Folders"
        walkthrough = level == "Walkthrough"
        depth = b.selectbox("Depth", [1, 2, 3], index=1 if walkthrough else 0, key=f"graph_depth:{repo_id}:{level}")
        b.caption("Steps out from this file.")
        if grouped:
            if "folder_index" not in data:
                data["folder_index"] = folder_index(data)
            folders = data["folder_index"]
            focus = folder_for(selection)
            by_node = folders["by_path"]
            opened_key = f"graph_opened:{repo_id}:folders:{focus}"
            if depth > 1:
                graph = folder_neighborhood(folders, focus, direction=direction, depth=depth)
            else:
                # At depth 1 the folder graph follows the file graph: up to eight neighbours a side, the rest folded.
                weight = lambda folder: (folders["weights"].get((folder, focus), 0) + folders["weights"].get((focus, folder), 0))
                graph = direct_graph(folders, focus, direction, st.session_state.get(opened_key, ()), per_side=True,
                                     busy=lambda folder: (-weight(folder), folder))
                listed = [node["path"] for node in graph["nodes"] if "more" not in node]
                names = short_names([folder for folder in listed if folder != "."])
                for node in graph["nodes"]:
                    if "more" not in node:
                        files = folders["counts"][node["path"]]
                        node.update(label=names.get(node["path"], "Repository root"),
                                    subtitle=f"{files:,} {'file' if files == 1 else 'files'}")
                # A link's weight is the number of file imports it stands for. It sets the line's thickness.
                graph["edges"] = [(left, right, folders["weights"].get((left, right), 1)) for left, right in graph["edges"]]
            st.caption("Arrows combine imports between folders. Select a folder to refocus.")
            st.button("Open file graph for this folder",
                      on_click=lambda: st.session_state.update({level_key: "Files"}))
        else:
            focus = selection
            opened_key = f"graph_opened:{repo_id}:{focus}"
            if walkthrough or depth > 1:
                graph = neighborhood(data, focus, direction=direction, depth=depth)
            else:
                # At depth 1 the graph starts small. Raising Depth shows the whole neighbourhood as before.
                graph = direct_graph(data, focus, direction, st.session_state.get(opened_key, ()))
            if walkthrough:
                st.caption("Play to reveal one import hop at a time from the focused file.")
            else:
                st.caption("Select an arrow to see its import in Source, or a file to refocus.")
            direct_count, indirect_count = importer_counts(data, focus)
            st.caption(f"Files that may be affected · {direct_count:,} direct · {indirect_count:,} indirect "
                       "importers in the index.")
        if graph["clipped"]:
            st.caption("Graph reached its 45-node or 220-connection limit. Change direction or focus to see more.")
        # One sentence says what the focus is connected to, counted from the index and never written by a model.
        if grouped:
            label = lambda folder: "Repository root" if folder == "." else folder
            plain_sentence(connection_sentence(label(focus), [label(folder) for folder in folders["outgoing"].get(focus, ())],
                                               [label(folder) for folder in folders["incoming"].get(focus, ())],
                                               "folder", "folders"))
        else:
            busiest = lambda paths: sorted(paths, key=lambda path: (
                -(len(data["incoming"].get(path, ())) + len(data["outgoing"].get(path, ()))), path))
            uses, used_by = busiest(data["outgoing"].get(focus, ())), busiest(data["incoming"].get(focus, ()))
            names = short_names([focus, *uses, *used_by])
            plain_sentence(connection_sentence(names[focus], [names[path] for path in uses],
                                               [names[path] for path in used_by]))
        # Detailed cards suit up to eight nodes. Larger graphs, walkthroughs and folders show a name and
        # place, and crowded graphs fall back to name-only cards.
        size = sum("more" not in node for node in graph["nodes"])
        cards = "compact" if size > 12 else "simple" if grouped or walkthrough or size > 8 else "rich"
        if grouped and depth == 1 and max(sum(node["layer"] == side for node in graph["nodes"]) for side in (-1, 1)) > 6:
            # More than six folders on a side fit one column only as name-only cards.
            cards = "compact"
        import_sites = data.get("import_sites", {})
        if not grouped:
            describe_nodes(data, graph, focus, cards)
            graph["source_edges"] = [edge for edge in graph["edges"] if edge in import_sites]
        graph_key = f'dependency_canvas:{repo_id}:{st.session_state["focus_revision"]}:{level}:{focus}'
        event = canvas(kind="graph", graph=graph, focus=focus, grouped=grouped, cards=cards,
                       direct=not (walkthrough or depth > 1), walkthrough=walkthrough,
                       key=graph_key, default=None)
        if isinstance(event, dict) and event.get("origin") == focus and event.get("id") != st.session_state.get("graph_event"):
            target = event.get("path")
            st.session_state["graph_event"] = event.get("id")
            edge = event.get("import_edge")
            if (isinstance(edge, list) and len(edge) == 2 and all(isinstance(path, str) for path in edge)
                    and tuple(edge) in graph.get("source_edges", ())):
                source, imported = edge
                first, last = import_sites[source, imported]
                open_source_range({"path": source, "first": first, "last": last, "imported": imported})
            if event.get("expand") in ("imports", "importers"):
                st.session_state[opened_key] = {*st.session_state.get(opened_key, ()), event["expand"]}
                st.rerun()
            if event.get("view") in views:
                line = event.get("line")
                if event["view"] == "Source" and type(line) is int and 1 <= line <= item["lines"]:
                    # Open the source where the focus card's preview starts.
                    st.session_state[f"source_start:{repo_id}:{selection}"] = line
                st.session_state["preferred_view"] = event["view"]
                st.session_state["route_revision"] += 1
                st.rerun()
            if isinstance(target, str) and target != focus and any(node["path"] == target for node in graph["nodes"]):
                st.session_state["focus"] = by_node[target] if grouped else target
                st.session_state["focus_revision"] += 1
                st.rerun()
        with st.expander("Declared imports", expanded=False):
            if item["imports"]:
                st.code("\n".join(item["imports"]), language=None)
            else:
                st.caption("No imports were recorded for this file.")
    elif view == "Symbols":
        if item["symbols"]:
            total = len(item["symbols"])
            with st.container(key="symbols_panel"):
                st.html(file_heading(selection, f'{item["language"]} · {place} · {total:,} '
                                                f'{"declaration" if total == 1 else "declarations"}',
                                     describe_file(data, selection)))
                st.dataframe(item["symbols"], hide_index=True, width="stretch", column_order=["line", "name", "kind"])
        else:
            st.info("No declarations were recorded for this file.")
    elif view == "Replay":
        record = st.session_state.get("navigation_record")
        if record is None:
            st.info("Use Find files or Ask Qwen to record a navigation replay.")
        else:
            replay = replay_for_file(record, item, all_paths)
            revision = st.session_state["route_revision"]
            run_id = f"{repo_id}:{revision}:{selection}"
            event = canvas(kind="navigation-replay", replay=replay, run_id=run_id,
                           key=f"file_replay:{repo_id}", default=None)
            if isinstance(event, dict) and event.get("run_id") == run_id:
                step = event.get("inspection_step")
                if type(step) is int and 0 <= step < len(replay["steps"]):
                    inspection = replay["steps"][step].get("inspection")
                    if inspection:
                        target, first, last = inspection["path"], inspection["first"], inspection["last"]
                        if target in all_paths and 1 <= first <= last <= all_paths[target]["lines"]:
                            open_source_range(inspection)
    else:
        if item["lines"]:
            jump, browse, shown = st.columns([3, 1, 1.6], vertical_alignment="bottom")
            key = f"source_start:{repo_id}:{selection}"
            symbols = {f'{symbol["name"]} · line {symbol["line"]}': symbol["line"]
                       for symbol in item["symbols"]}
            if symbols:
                def jump_to_symbol():
                    target = st.session_state[f"source_jump:{repo_id}:{selection}"]
                    if target in symbols:
                        st.session_state[key] = symbols[target]

                jump.selectbox("Jump to a declaration", list(symbols), index=None, placeholder="Choose a symbol",
                               key=f"source_jump:{repo_id}:{selection}", on_change=jump_to_symbol)
            first = browse.number_input("First source line", min_value=1, max_value=item["lines"],
                                        step=1, key=key)
            excerpt, last, clipped = source_window(item, first)
            shown.caption(f'Lines {first:,}–{last:,} of {item["lines"]:,}' +
                          (" · character limit reached" if clipped else ""))
            inspection = st.session_state.get("source_inspection")
            marked_range = None
            if inspection and inspection["path"] == selection:
                marked_range = inspection["first"], inspection["last"]
                if "imported" in inspection:
                    start, end = marked_range
                    span = f"line {start:,}" if start == end else f"lines {start:,}–{end:,}"
                    st.text(f"Import of {inspection['imported']} · {span}")
                else:
                    st.caption(f"Qwen inspected lines {marked_range[0]:,}–{marked_range[1]:,} in this file.")
            source_panel(selection, f'{item["language"]} · {place}', excerpt, first,
                         marked=first in symbols.values(), about=describe_file(data, selection),
                         marked_range=marked_range)
        else:
            st.info("This file is empty.")

if routed:
    with panel:
        if plan.get("reason"):
            st.warning(f'{plan["reason"]} Using weighted lexical search.')
        route_panel(plan, [match["path"] for match in matches], selection,
                    about=lambda path: describe_file(data, path))
