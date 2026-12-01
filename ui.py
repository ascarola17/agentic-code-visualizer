"""Shared presentation and Streamlit component boundary."""
from html import escape
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

ROOT = Path(__file__).resolve().parent
canvas = components.declare_component("codelens_canvas", path=str(ROOT / "web"))


def header(title, description):
    st.markdown((ROOT / "web" / "app.css").read_text(encoding="utf-8"), unsafe_allow_html=True)
    st.markdown(f'<header class="cl-hero"><div class="cl-brand">CodeLens</div>'
                f'<h1>{title}</h1><p>{description}</p></header>', unsafe_allow_html=True)


def repository_summary(name, stats):
    """Show the repository name over one line of counts, given as (number, singular, plural)."""
    counts = "".join(f"<span><b>{count:,}</b> {one if count == 1 else many}</span>" for count, one, many in stats)
    st.html(f'<div class="cl-repo"><h2>{escape(name)}</h2><p>{counts}</p></div>')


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
        return "".join(
            f"{current if path == focus else plain}<span>{number}</span><div><code>{escape(path)}</code>"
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


def source_panel(path, note, excerpt, first, marked=False, about=""):
    """Show numbered source lines, optionally marking the first as the declaration jumped to."""
    lines = "".join(
        f'<div class="cl-line{" cl-mark" if marked and number == first else ""}"><span>{number}</span>'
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
