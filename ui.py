"""Shared presentation and Streamlit component boundary."""
import re
from html import escape
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

ROOT = Path(__file__).resolve().parent
canvas = components.declare_component("codelens_canvas", path=str(ROOT / "web"))


def styles():
    st.markdown((ROOT / "web" / "app.css").read_text(encoding="utf-8"), unsafe_allow_html=True)


def heading(title, description):
    return f'<header class="cl-hero"><div class="cl-brand">CodeLens</div><h1>{title}</h1><p>{description}</p></header>'


def header(title, description):
    styles()
    st.markdown(heading(title, description), unsafe_allow_html=True)


def repository_summary(name, stats):
    """Show the repository name over one line of counts, given as (number, singular, plural)."""
    counts = "".join(f"<span><b>{count:,}</b> {one if count == 1 else many}</span>" for count, one, many in stats)
    st.html(f'<div class="cl-repo"><h2>{escape(name)}</h2><p>{counts}</p></div>')


STEPS = ("Ask a question", "Read the file it opens", "See what it connects to")


def show_heading(place, title, description, current=None, compact=False):
    """Draw the page heading and the three-step guide into a placeholder, marking the step the page is
    on, if any. With `compact` they share one row, which leaves the room to a loaded repository."""
    now, later = '<li class="cl-now" aria-current="step">', "<li>"
    items = "".join(f"{now if number == current else later}<b>{number}.</b> {text}</li>"
                    for number, text in enumerate(STEPS, 1))
    place.markdown(f'<div class="cl-top{" cl-compact" if compact else ""}">{heading(title, description)}'
                   f'<ol class="cl-steps" aria-label="How to use this page">{items}</ol></div>', unsafe_allow_html=True)


def start_here(overview, open_file, ask):
    """Introduce a repository before any question: its folders, most used files, entry points and
    example questions. `open_file` opens a file as the focus and `ask` fills the question box."""
    plural = lambda count, one, many: f"{count:,} {one if count == 1 else many}"
    # Button labels are Markdown, so names such as __init__.py are escaped to show as written.
    literal = lambda text: re.sub(r"([\\`*_{}\[\]<>#~$:])", r"\\\1", text)

    def files(section, entries, count_text):
        for number, entry in enumerate(entries):
            st.button(literal(entry["name"]), key=f"start_{section}_{number}", type="tertiary", help=entry["path"],
                      on_click=open_file, args=(entry["path"],))
            st.caption(" · ".join(part for part in (entry["about"], count_text(entry["count"])) if part))

    st.html('<div class="cl-start"><h3>Start here</h3><p>A first look at this repository, counted from its files '
            "and imports. Open a file below, or ask a question above.</p></div>")
    left, right = st.columns(2, gap="medium")
    with left:
        with st.container(key="start_folders"):
            rows = "".join(f"<li><code>{escape(folder)}</code><span>{plural(count, 'file', 'files')}</span></li>"
                           for folder, count in overview["folders"])
            st.html(f'<h4>What\'s in this repository</h4><ul class="cl-folders">{rows}</ul>')
        with st.container(key="start_begin"):
            st.html("<h4>Where it starts</h4><p>Files that use others but that nothing else imports, leaving out "
                    "examples, docs, tests and benchmarks.</p>")
            files("begin", overview["starts"], lambda count: f"uses {plural(count, 'file', 'files')}")
            package = overview["main_package"]
            if package:
                st.html('<p class="cl-package">No file outside the examples, docs, tests and benchmarks starts on its '
                        f'own. The main package is <code>{escape(package["folder"])}</code>, with '
                        f'{plural(package["count"], "file", "files")}.</p>')
            if overview["more_starts"]:
                st.caption(f'and {overview["more_starts"]:,} more')
    with right:
        with st.container(key="start_core"):
            st.html("<h4>Core files</h4><p>The files the most other files import.</p>")
            files("core", overview["core"], lambda count: f"used by {plural(count, 'file', 'files')}")
        with st.container(key="start_questions"):
            st.html("<h4>Try a question</h4><p>Each one fills the question box. Then choose Find files or Ask Qwen.</p>"
                    if overview["questions"] else "<h4>Try a question</h4><p>The core files declare no public names "
                    "to ask about.</p>")
            for number, question in enumerate(overview["questions"]):
                st.button(literal(question), key=f"start_question_{number}", on_click=ask, args=(question,),
                          width="stretch")


def plain_sentence(text):
    """Show one computed sentence that explains the view below it."""
    st.html(f'<p class="cl-sentence">{escape(text)}</p>')


def route_panel(decision, matches, focus, shown=10, about=lambda path: ""):
    """Show how a question was routed: who chose, the ordered files, the view, and the search matches.

    `about` returns the description a file's author wrote for it, or nothing.
    """
    answered = decision["source"] == "model"

    def rows(paths):
        current, plain = '<li class="cl-current">', "<li>"
        # A long path may break after any slash, so it never splits in the middle of a name.
        broken = lambda path: escape(path).replace("/", "/<wbr>")
        return "".join(
            f"{current if path == focus else plain}<span>{number}</span><div><code>{broken(path)}</code>"
            f'{f"<small>{escape(about(path))}</small>" if about(path) else ""}</div>'
            f'{"<em>Focus</em>" if path == focus else ""}</li>' for number, path in enumerate(paths, 1))

    note = f'{escape(decision["model"])} · {decision["seconds"]:.2f} s' if answered else "Weighted lexical search"
    parts = [f'<header><strong>{"Qwen route" if answered else "Route"}</strong><span>{note}</span></header>']
    if decision["paths"]:
        parts.append(f'<ol class="cl-route-files">{rows(decision["paths"])}</ol>')
    parts.append(f'<p class="cl-route-view">{"View Qwen chose" if answered else "View chosen"}'
                 f'<span>{escape(decision["view"].title())} view</span></p>')
    if matches:
        more = len(matches) - shown
        parts.append('<hr><p class="cl-route-note">Search matches'
                     f'{" · Qwen sees the top 10" if answered else ""}</p><ol>{rows(matches[:shown])}</ol>')
        if more > 0:
            parts.append(f'<p class="cl-route-note">{more:,} more under Focus file</p>')
    st.html(f'<aside class="cl-route" aria-label="Question route">{"".join(parts)}</aside>')


def file_heading(path, note, about=""):
    """Return the title bar shared by the Source and Symbols panels, with the file's own description if any."""
    name = path.rpartition("/")[2]
    description = f"<p>{escape(about)}</p>" if about else ""
    return (f'<header class="cl-file-head"><code>{escape(name)}</code><span>{escape(note)}</span>'
            f"{description}</header>")


def source_panel(path, note, excerpt, first, marked=False, about="", marked_range=None):
    """Show numbered source lines and highlight a declaration or a recorded inspection."""
    start, end = marked_range or (0, 0)
    lines = "".join(
        f'<div class="cl-line{" cl-mark" if (marked and number == first) or start <= number <= end else ""}">'
        f'<span>{number}</span>'
        f"<code>{escape(text) or ' '}</code></div>" for number, text in enumerate(excerpt.split("\n"), first))
    st.html(f'<section class="cl-file">{file_heading(path, note, about)}<div class="cl-code" tabindex="0" role="region" '
            f'aria-label="Source of {escape(path, quote=True)}">{lines}</div></section>')


def decision_status(decision, default):
    if decision["source"] == "model":
        st.caption(f'{decision["model"]} · {decision["seconds"]:.2f} s')
    elif decision.get("reason"):
        st.warning(f'{decision["reason"]} Using {default}.')
    else:
        st.caption(default.capitalize())
