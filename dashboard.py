import streamlit as st
st.set_page_config(page_title="CodeLens AI",layout="wide")
st.navigation([st.Page("repo_app.py",title="Repository explorer",default=True),st.Page("app.py",title="Execution explorer")]).run()
