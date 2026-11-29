"""Trusted classroom examples only. A subprocess timeout is not a security sandbox."""
import sys,json,io,contextlib
def trace(code):
    events=[]
    def hook(frame,event,arg):
        if frame.f_code.co_filename != "<student>": return None
        if event in ("line","call","return","exception"):
            if len(events)>=500: raise RuntimeError("Trace limit")
            def safe(v):
                if type(v) in (int,float,bool,str,type(None)): return str(v)[:300] if type(v)==str else v
                if type(v) in (list,tuple): return [safe(x) for x in v[:50] if type(x) in (int,float,bool,str,type(None))]
                return "<"+type(v).__name__+">"
            stack=[]; f=frame
            while f and f.f_code.co_filename=="<student>":
                stack.append(f.f_code.co_name); f=f.f_back
            events.append(dict(line=frame.f_lineno,event=event,variables={k:safe(v) for k,v in frame.f_locals.items() if not k.startswith("__")},stack=stack))
        return hook
    output=io.StringIO(); error=None
    try:
        with contextlib.redirect_stdout(output):
            sys.settrace(hook)
            exec(compile(code,"<student>","exec"),{})
    except Exception as e: error=str(e)
    finally: sys.settrace(None)
    return dict(events=events,output=output.getvalue()[:4000],error=error)
if __name__=="__main__": print(json.dumps(trace(sys.stdin.read())))
