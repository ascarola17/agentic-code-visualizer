# CodeLens

CodeLens is a local workspace for exploring repository structure and studying small Python executions. It was built for CS 4390/5390 by Andi Scarola, Jonathan Kim, Mashiyach Momoh, and Bryan Amato.

## Repositories

1. In **Repositories**, choose **Local directory** or **Public GitHub URL**, fill in **Directory or GitHub URL**, and click **Index repository**. **Start here** shows key files, entry points, and example questions.
2. Use **Find files or ask about the code**. Click **Find files** for weighted search or **Ask Qwen** for the local agent’s file and view selection. **Focus file** lets you open another indexed file.
3. Under **File view**, choose **Dependencies**, **Symbols**, **Source**, or **Replay**. In **Dependencies**, **Files** shows individual imports, **Folders** groups cross-folder imports, and **Walkthrough** reveals one hop at a time. Set **Direction** and **Depth**, then click a node to refocus. In **Source**, jump to a declaration or set **First source line**.

### Try it on CodeLens itself

Index your local CodeLens checkout and ask:

> How does CodeLens decide which file and view to open when I ask a question about a repository?

In a verified local run, weighted search ranked `repo_agent.py` sixth. Qwen inspected lines 11–22 and chose that file first in **Source**. Open **Replay**, select **Inspect 1**, and click **Open inspected lines** to see those lines highlighted in **Source**. The exact route can vary with the model and checkout.

## What the agent decides

When you click **Ask Qwen**, weighted search supplies up to ten candidates. Qwen can finish immediately or request a narrower index search or a short source excerpt from a candidate. CodeLens validates each action, allows at most three model turns (two tool actions), and opens the validated file and view. If Ollama is unavailable, the decision is invalid, or the agent runs out of steps, the app uses the original weighted search and a deterministic view rule.

CodeLens uses the small `qwen3.5:4b` model because it has a focused ranking task and runs on the same machine as the repository. It can work offline after setup. In the original single-call benchmark, on 20 labeled questions across four repositories, Qwen put the correct file first 15 times, compared with 11 for weighted search. Weighted search was faster and matched the preferred view more often. [See the original benchmark](RESULTS.md#repository-navigation). The bounded loop picked the correct first file in 14 of 20 on the same cases and was slower than the original single call. [See the loop results](RESULTS.md#bounded-agent-loop-follow-up).

### Replay a file’s navigation

After **Find files** or **Ask Qwen**, select any indexed file and switch its view to **Replay**. Play or scrub through the file’s search rank, shortlist evidence, any recorded search refinements or inspections, and final route. On an inspection step, click **Open inspected lines** to highlight the recorded range in **Source**, even if Qwen inspected a different file. Replay uses the existing index and makes no additional model request. **Execution** remains the separate trusted-snippet trace.

## Execution

In **Execution**, choose a **Classroom example** or enter trusted Python, then click **Run trace**. Use the playback controls or the **Execution step** slider to step through the captured run. The source highlight, variable changes, arrays, call stack, call tree, and console output follow the current step. Check **Let Qwen recommend a view** if you want the local model to pick the starting view. You can switch views during playback.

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
