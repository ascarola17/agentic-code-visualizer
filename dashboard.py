"""CodeLens entry point."""
import streamlit as st

st.set_page_config(page_title="CodeLens", page_icon="🧭", layout="wide")
st.navigation([
    st.Page("repo_app.py", title="Repositories", icon=":material/account_tree:", default=True),
    st.Page("app.py", title="Execution", icon=":material/play_circle:", url_path="execution"),
], position="top").run()
