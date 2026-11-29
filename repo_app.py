import streamlit as st
import tempfile,subprocess,re
from pathlib import Path
from repo_index import index,search
from repo_agent import explore

st.title("CodeLens â€” Repository Explorer")
st.caption("Static analysis only. Imported repositories are never executed.")
mode=st.radio("Source",["Local directory","Public GitHub URL"],horizontal=True)
value=st.text_input("Directory or URL")
if st.button("Index repository"):
    try:
        if mode=="Public GitHub URL":
            if not re.fullmatch(r"https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/?",value): raise ValueError("Enter a standard GitHub HTTPS repository URL")
            with tempfile.TemporaryDirectory() as tmp:
                subprocess.run(["git","-c","core.hooksPath=/dev/null","clone","--depth","1","--no-recurse-submodules","--",value,str(Path(tmp)/"repo")],check=True,timeout=90,capture_output=True)
                data=index(Path(tmp)/"repo")
        else:
            if not Path(value).is_dir(): raise ValueError("Directory not found")
            data=index(value)
        st.session_state.repo=data
    except Exception as e: st.error(str(e))
if "repo" in st.session_state:
    data=st.session_state.repo
    a,b,c=st.columns(3)
    a.metric("Files",len(data["files"])); b.metric("Resolved dependencies",len(data["edges"])); c.metric("Symbols",sum(len(f["symbols"]) for f in data["files"]))
    if data["truncated"]: st.warning("Index capped at 3000 files.")
    q=st.text_input("Find a feature or symbol","")
    candidates=search(data,q,30) if q else data["files"][:30]
    if q and st.button("Ask local agent"):
        st.session_state.plan=explore(data,q)
    if q and "plan" in st.session_state:
        plan=st.session_state.plan
        st.caption("Agent source: "+plan["source"]+" | View: "+plan["view"])
        st.write(plan["paths"])
        candidates=[f for path in plan["paths"] for f in data["files"] if f["path"]==path] or candidates
    if candidates:
        selected=st.selectbox("Focus file",[f["path"] for f in candidates])
        f=next(f for f in candidates if f["path"]==selected)
        related=[e for e in data["edges"] if selected in e][:40]
        import json
        graph="digraph G { rankdir=LR; node [shape=box]; "+json.dumps(selected)+"; "+" ".join(json.dumps(a)+" -> "+json.dumps(b)+";" for a,b in related)+" }"
        st.graphviz_chart(graph)
        st.subheader("Symbols"); st.dataframe(f["symbols"])
        st.subheader("Imports"); st.write(f["imports"])
    st.subheader("Indexed files")
    st.dataframe([{"path":f["path"],"lines":f["lines"],"symbols":len(f["symbols"])} for f in data["files"]])


