"""Static repository indexing. Never imports or executes repository code."""
import ast, os, re
from pathlib import Path
from collections import Counter
SKIP={".git","node_modules",".venv","venv","dist","build","__pycache__",".next","vendor"}
EXT={".py",".js",".jsx",".ts",".tsx",".java",".cpp",".c",".h",".go",".rs"}
def index(root,limit=3000):
    root=Path(root).resolve()
    files=[]; edges=[]; truncated=False
    for folder,dirs,names in os.walk(root,followlinks=False):
        dirs[:]=sorted(d for d in dirs if d not in SKIP and not d.startswith(".") and not (Path(folder)/d).is_symlink())
        for name in sorted(names):
            p=Path(folder)/name
            if p.suffix not in EXT or p.is_symlink(): continue
            if len(files)>=limit: truncated=True; break
            try:
                if p.stat().st_size>500000: continue
                src=p.read_text(encoding="utf-8",errors="replace")
            except OSError: continue
            rel=p.relative_to(root).as_posix()
            symbols=[]; imports=[]
            if p.suffix==".py":
                try:
                    tree=ast.parse(src)
                    for n in ast.walk(tree):
                        if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
                            symbols.append({"name":n.name,"line":n.lineno,"kind":type(n).__name__})
                        elif isinstance(n,ast.Import): imports.extend(a.name for a in n.names)
                        elif isinstance(n,ast.ImportFrom): imports.append("."*n.level+(n.module or ""))
                except (SyntaxError,RecursionError): pass
            elif p.suffix in {".js",".jsx",".ts",".tsx"}:
                imports=re.findall(r'(?:from\s+|import\s*\(?\s*|require\s*\(\s*)["\']([^"\']+)["\']',src)
                for m in re.finditer(r'\b(function|class|interface)\s+(\w+)',src):
                    symbols.append({"name":m[2],"line":src.count("\n",0,m.start())+1,"kind":m[1]})
            files.append({"path":rel,"lines":len(src.splitlines()),"symbols":symbols,"imports":imports})
        if truncated: break
    paths={f["path"] for f in files}
    for f in files:
        p=Path(f["path"])
        for imp in f["imports"]:
            if p.suffix==".py":
                level=len(imp)-len(imp.lstrip("."))
                base=p.parent
                for _ in range(max(0,level-1)): base=base.parent
                stem=imp.lstrip(".").replace(".","/")
                candidate=(base/stem).as_posix() if level else stem
                options=[candidate+".py",candidate+"/__init__.py"]
            elif imp.startswith("."):
                import posixpath
                candidate=posixpath.normpath(posixpath.join(p.parent.as_posix(),imp))
                options=[candidate]+[candidate+x for x in (".js",".jsx",".ts",".tsx","/index.js","/index.ts")]
            else: continue
            target=next((x for x in options if x in paths),None)
            if target and target!=f["path"]: edges.append((f["path"],target))
    return {"files":files,"edges":sorted(set(edges)),"truncated":truncated}
def search(data,question,limit=12):
    words=set(re.findall(r"[a-zA-Z0-9_]+",question.lower()))-{"how","does","the","a","is","in","what","where","work"}
    def score(f):
        hay=(f["path"]+" "+" ".join(s["name"] for s in f["symbols"])).lower()
        return sum(w in hay for w in words)
    return sorted(data["files"],key=lambda f:(-score(f),f["path"]))[:limit]
