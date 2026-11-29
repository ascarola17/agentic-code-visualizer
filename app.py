"""Execution workspace."""
from uuid import uuid4

import streamlit as st

from agent import choose_trace
from execution import EXAMPLES, run
from ui import canvas, decision_status, header

header("EXECUTION WORKSPACE", "Step through Python", "Watch a snippet run line by line, with live variable changes, call frames, and output.")
st.caption("Run trusted classroom code only. The trace subprocess uses your local account permissions.")

editor, controls = st.columns([3, 1], vertical_alignment="top")
with controls:
    example = st.selectbox("Classroom example", list(EXAMPLES))
    use_model = st.checkbox("Let Qwen recommend a view", value=False)
with editor:
    code = st.text_area("Python snippet", EXAMPLES[example], key=f"example_{example}", height=220,
                        max_chars=12_000)
with controls:
    start = st.button("Run trace", type="primary", icon=":material/play_arrow:", width="stretch")
if start:
    st.session_state.pop("execution_result", None)
    try:
        with st.spinner("Capturing trace and choosing a playback view…", show_time=True):
            trace = run(code)
            decision = choose_trace(trace["events"], use_model=use_model)
    except ValueError as exc:
        st.error(str(exc))
    else:
        st.session_state["execution_result"] = (str(uuid4()), code, trace, decision)

if "execution_result" in st.session_state:
    run_id, captured_code, trace, decision = st.session_state["execution_result"]
    if trace["error"]:
        (st.warning if trace["truncated"] else st.error)(trace["error"])
    if trace["events"]:
        decision_status(decision, "rules-based view")
        canvas(kind="playback", trace=trace, code=captured_code, initial_view=decision["view"],
               run_id=run_id, key="execution_canvas", default=None)
    else:
        st.info("No execution events were captured.")
else:
    st.markdown(
        '<div class="cl-empty"><strong>A trace is ready when you run a snippet.</strong>'
        '<span>Use the step controls or press play to inspect the recorded execution.</span></div>',
        unsafe_allow_html=True,
    )
