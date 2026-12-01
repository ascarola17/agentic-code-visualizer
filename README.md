# CodeLens

CodeLens is a local workspace for exploring repository structure and studying small Python executions. It was built for CS 5390 by Andi Scarola, Jonathan Kim, Mash Momoh, and Bryan Amato.

## Repositories

Index a local directory or a public GitHub repository. The page opens on a **Start here** overview: the top-level folders, the files most others import, where the project starts, and example questions. Search indexed paths, declarations, and import names, or ask local Qwen to choose a starting file, a view, and related files. Each file shows the description its author wrote, taken from its module docstring or opening comment, wherever it has one. Switch between individual file imports, weighted folder connections, and an animated **Walkthrough** that reveals one import hop at a time. A sentence above the graph says in plain words what the focus file uses and what uses it. Hover or tab to a node to highlight its imports, or select it to refocus the graph. Change direction or depth to trace where a file imports code or where it is imported. Open **Symbols** to inspect declarations or **Source** to jump to a declaration or line.

## Execution

Pick a classroom example or enter trusted Python. Run it once and step, scrub, or play the captured trace at different speeds. The source highlight, changed variables, arrays, the live call stack, a call tree of recorded invocations, and console output follow the current step. Qwen can recommend an initial view. You can change it during playback.

The execution subprocess runs with your account permissions. Use trusted snippets on a loopback-only instance. Repository indexing performs static analysis and never runs imported code.

## Getting started

From the checkout root on Windows with Python 3.12:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run dashboard.py
```

From the checkout root on macOS or Linux with Python 3.12:

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m streamlit run dashboard.py
```

Open [CodeLens on localhost](http://127.0.0.1:8502). The deterministic features work offline after installation. Start Ollama with the installed `qwen3.5:4b` model for Qwen-assisted views.

- [Setup, tests, and benchmark commands](SETUP.md)
- [Indexing, graph semantics, and known limitations](REPOSITORIES.md)
- [Measured evaluation and test evidence](RESULTS.md)
- [Open-source credits](CREDITS.md)
- [Frontend design system](DESIGN.md)
- [Five-minute demo script and recording cues](DEMO.md)
