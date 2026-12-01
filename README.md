# CodeLens

CodeLens is a local workspace for exploring repository structure and studying small Python executions. It was built for CS 5390 by Andi Scarola, Jonathan Kim, Mash Momoh, and Bryan Amato.

## Repositories

Index a local directory or a public GitHub repository. Search indexed paths, declarations, and import names, or ask local Qwen to choose a starting file, a view, and related files. Switch between individual file imports, weighted folder connections, and an animated **Walkthrough** that reveals one import hop at a time. Hover or tab to a node to highlight its imports, or select it to refocus the graph. Change direction or depth to trace where a file imports code or where it is imported. Open **Symbols** to inspect declarations or **Source** to jump to a declaration or line.

## What the agent decides

When you click **Ask Qwen**, weighted search supplies up to ten candidates. In one request, Qwen sees their paths, symbols, and imports and chooses a starting file and view. CodeLens validates the choice and opens it. If Ollama is unavailable or the response is invalid, the app uses weighted search and a deterministic view rule.

CodeLens uses the small `qwen3.5:4b` model because it has a focused ranking task and runs on the same machine as the repository. It can work offline after setup. On 20 labeled questions across four repositories, Qwen put the correct file first 15 times, compared with 11 for weighted search. Weighted search was faster and matched the preferred view more often. [See the benchmark and its limitations](RESULTS.md#repository-navigation).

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

Open [CodeLens on localhost](http://127.0.0.1:8502). The deterministic features work offline after installation. Start Ollama with the installed `qwen3.5:4b` model for Qwen-assisted views.

- [Setup, tests, and benchmark commands](SETUP.md)
- [Indexing, graph semantics, and known limitations](REPOSITORIES.md)
- [Measured evaluation and test evidence](RESULTS.md)
- [Open-source credits](CREDITS.md)
- [Frontend design system](DESIGN.md)
- [Five-minute demo script and recording cues](DEMO.md)
