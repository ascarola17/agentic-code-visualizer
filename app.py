import streamlit as st
import subprocess,sys,json
from agent import choose
st.set_page_config(page_title="CodeLens",layout="wide")
st.title("CodeLens — Agentic Python visualization")
st.warning("Local classroom prototype. Run only trusted code; this is not a security sandbox.")
examples={"Loop":"values = [2, 4, 6]\ntotal = 0\nfor n in values:\n    total += n\nprint(total)","Recursion":"def factorial(n):\n    if n <= 1:\n        return 1\n    return n * factorial(n-1)\nprint(factorial(4))","Sorting":"a = [3, 1, 2]\nfor i in range(len(a)):\n    for j in range(len(a)-1):\n        if a[j] > a[j+1]:\n            a[j], a[j+1] = a[j+1], a[j]\nprint(a)"}
sample=st.selectbox("Example",list(examples))
code=st.text_area("Python code",examples[sample],height=240,key=sample)
if st.button("Run trace"):
    try:
        p=subprocess.run([sys.executable,"runner.py"],input=code,text=True,capture_output=True,timeout=3)
        st.session_state.trace=json.loads(p.stdout)
        st.session_state.code=code
        st.session_state.decisions={}
        st.session_state.step=0
    except Exception as e: st.error(str(e))
if "trace" in st.session_state:
    t=st.session_state.trace
    if t["events"]:
        step=st.slider("Execution step",0,len(t["events"])-1,key="step")
        e=t["events"][step]
        if step not in st.session_state.decisions: st.session_state.decisions[step]=choose(e)
        d=st.session_state.decisions[step]
        left,right=st.columns(2)
        with left:
            st.code("\n".join(("▶ " if i==e["line"] else "  ")+str(i)+" "+line for i,line in enumerate(st.session_state.code.splitlines(),1)),language="python")
        with right:
            st.subheader(d["view"].title())
            st.caption("Decision source: "+d["source"]+" | "+e["event"])
            if d["view"]=="array":
                for k,v in e["variables"].items():
                    if isinstance(v,list): st.write(k); st.write(v)
            elif d["view"]=="stack": st.write(" → ".join(reversed(e["stack"])))
            st.json(e["variables"])
    st.subheader("Output")
    st.code(t["output"] or "(none)")
    if t["error"]: st.error(t["error"])
