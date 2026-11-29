"""Shared presentation and Streamlit component boundary."""
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

ROOT = Path(__file__).resolve().parent
canvas = components.declare_component("codelens_canvas", path=str(ROOT / "web"))


def header(title, description):
    st.markdown((ROOT / "web" / "app.css").read_text(encoding="utf-8"), unsafe_allow_html=True)
    st.markdown(f'<header class="cl-hero"><div class="cl-brand">CodeLens</div>'
                f'<h1>{title}</h1><p>{description}</p></header>', unsafe_allow_html=True)


def decision_status(decision, default):
    if decision["source"] == "model":
        st.caption(f'{decision["model"]} · {decision["seconds"]:.2f} s')
    elif decision.get("reason"):
        st.warning(f'{decision["reason"]} Using {default}.')
    else:
        st.caption(default.capitalize())
