# CodeLens five-minute demo

Use this as the shot list for the **5:00 MP4** and as the script your team reads live while it plays. The clock starts when the video starts, after the three slides. Record the app footage first. Read the narration against the finished edit, and hold each result on screen until its next cue.

## Before recording

1. Open CodeLens with local Ollama running and `qwen3.5:4b` installed. Follow the [setup instructions](SETUP.md). The team preview uses [port 8503](http://127.0.0.1:8503).
2. Use the benchmark checkout of Click tag `8.1.8`. If it isn't already available, run this from the CodeLens checkout.

   ```powershell
   git clone --depth 1 --branch 8.1.8 https://github.com/pallets/click.git ../click-demo
   ```

   The same command works in a macOS or Linux shell. To print the absolute path to paste into the app, run `(cd ../click-demo && pwd)`.

   In **Repositories**, select **Local directory**, enter the absolute path to the Click checkout in **Directory or GitHub URL**, then click **Index repository**. Record at a readable desktop size with notifications off.
3. Warm up the model once using the question below. Confirm the live take displays **Qwen route**, starts with `src/click/shell_completion.py`, and opens **Source**. Reload the main tab and index Click again so the recorded take starts on the **Start here** overview with an empty question box. Use the same question in both takes.

   > Which module implements startup dispatch for shell completion across Bash, Zsh and Fish?
4. Open [Measured results](RESULTS.md#repository-navigation) in a separate tab. Zoom until the **First file correct** and **Median per question** columns are readable. Preload the failure-demo tab using the setup below. Keep the regular working app open throughout.
5. Trim preparation before the video starts. Label any waits or footage you skip or speed up inside the demo. Adjust the holds during editing so the exported MP4 ends at **5:00**. One person can cue the video while teammates narrate live.

## 0:00–0:30 · The problem

**Record.** Start on **Repositories** with Click just indexed and the **Start here** overview showing. Hold on the repository name with its source-file count, then point at **Core files**, the files most of Click imports. At **0:23**, move the pointer up to **Find files or ask about the code**.

**Say.** “When you’re new to a codebase, it’s hard to know which file to open first. And when you’re learning Python, a printed answer tells you very little about the steps that produced it. We built CodeLens to make both of those things easier to inspect. I’ll start with Click, a real Python library. CodeLens opens on its core files, and I’ll ask where shell completion starts.”

## 0:30–1:45 · Qwen chooses a file and view

**Record.**

- **0:30** Paste the exact Click question above into **Find files or ask about the code**. At about **0:42**, click **Ask Qwen**. Hold the screen until the live response appears.
- **0:55** Point at the **Qwen route** panel on the left, which shows the model, its response time and the route files, then at **Focus file** and the selected **Source** view. If a wait was removed, label the cut and leave the app’s actual reported response time visible.
- **1:15** Open **Jump to a declaration** and select **shell_complete · line 17**. Hold on the function in the source panel until **1:45**.

**Say.** “Click supports shell completion across Bash, Zsh, and Fish. I’m asking which module handles that dispatch. CodeLens searches the index first and gives local Qwen a bounded list of candidate files. Qwen ranks those candidates and picks a view. Watch what changes when its response comes back. The route starts at shell completion, and CodeLens opens that file in Source. That is the action the model selected. I can jump to the shell complete declaration and read the implementation. We check the model’s answer against the indexed candidates and the allowed views before the app uses it. That keeps the route tied to code we actually found.”

## 1:45–2:45 · Follow the imports

**Record.**

- **1:45** Under **File view**, click **Dependencies**. Under **Graph level**, select **Walkthrough**. Set **Direction** to **Imports** and confirm **Depth** is **2**.
- **2:02** Click **Next** once. Hold on **Hop 1 of 2** and point at `core.py`, one of the three direct dependencies in the column beside the focus file.
- **2:22** Click **Play** to advance to **Hop 2 of 2**. Hold on the completed graph. At **2:40**, move to the top navigation and prepare to click **Execution**.

**Say.** “Once I have the right file, the next question is what it depends on. I switch to the walkthrough and set the direction to Imports. It starts at the selected file. One step reveals three direct dependencies: core, parser, and utils. An arrow from shell completion to core means the source file declares an import that resolves to core. When I play the next hop, the graph reveals the next layer of local imports. The gold motion helps me see which connections appeared at that step.”

## 2:45–3:45 · Follow a real Python trace

**Record.**

- **2:45** Click **Execution**. Under **Classroom example**, select **Recursive factorial**. Leave **Let Qwen recommend a view** unchecked for this segment. Click **Run trace**.
- **3:02** In the playback panel, set **View** to **Call tree**. Click the **Execution step** slider, press **Home**, then press **Right Arrow six times**. Hold at **7 / 20** so the first recursive call is visible under its caller.
- **3:25** With the slider focused, press **End**. Hold on the expanded tree and the program output **24** until **3:45**.

**Say.** “The second workspace is for running a trusted classroom example. I’ll run factorial of four and open the call tree. At step seven, the first recursive call appears directly beneath the call that made it. As I move through the trace, the highlighted source line and active call change together. At the end, we can see all four factorial calls and the printed result, twenty-four. The tree comes from the actual calls Python recorded during this run.”

## 3:45–4:25 · Show the measured comparison

**Record.** Switch to the **Repository navigation** section of Measured results. Point first at **Qwen 15/20**, then **Weighted lexical 11/20**, both in **First file correct**. Move to **Median per question**. At **4:20**, prepare to switch to the failure-demo tab.

**Say.** “We tested twenty hand-labeled navigation questions across Click, Express, Django, and CPython. Qwen put the correct file first fifteen times. Weighted search did that eleven times. There’s a real speed trade-off: the warmed Qwen median was about six tenths of a second, while weighted search took less than a millisecond on this setup. Local Qwen can work offline once installed and keeps the indexed repository data on the same machine.”

## 4:25–5:00 · Show a real failure and recovery

**Record.**

- **4:25** Switch to the prepared fallback tab on **port 8510** with Click indexed and the same question already pasted. Click **Ask Qwen** around **4:32**.
- **4:40** Hold on **Ollama is unreachable on the configured loopback address. Using weighted lexical search.** in the left column, above the panel that is now titled **Route**. Point at the recovered **Focus file**, `src/click/shell_completion.py`, and the open **Source** view. At **4:48**, select **shell_complete · line 17** under **Jump to a declaration**.
- **4:55** Hold on the open source file. End the MP4 at **5:00**.

**Say.** “For this last take, this copy of the app points at a local Ollama endpoint that’s unavailable. It shows the connection failure and tells me it switched to weighted lexical search. On this question, weighted search still finds the shell completion file and opens Source. I can jump to the same declaration. That means the learner can keep exploring the repository even when the model is unavailable.”

## Set up the failure-demo tab

Open a **separate PowerShell window** in the CodeLens checkout. The main demo keeps using its running Ollama instance. The separate window keeps these settings away from the main app.

```powershell
if (Get-NetTCPConnection -LocalPort 8510,11435 -State Listen -ErrorAction SilentlyContinue) {
    throw "Port 8510 or 11435 is already in use. Use unused local ports for this demo."
}
$env:OLLAMA_URL = 'http://127.0.0.1:11435'
$env:OLLAMA_TIMEOUT = '5'
.\.venv\Scripts\python.exe -m streamlit run dashboard.py --server.port 8510 --server.headless true
```

On macOS or Linux, open a separate terminal in the CodeLens checkout. The first command lists anything already listening on the two ports and should print nothing. The settings in front of the second command apply to that instance only.

```bash
lsof -nP -iTCP:8510 -iTCP:11435 -sTCP:LISTEN
OLLAMA_URL=http://127.0.0.1:11435 OLLAMA_TIMEOUT=5 .venv/bin/python -m streamlit run dashboard.py --server.port 8510 --server.headless true
```

Open [the fallback instance](http://127.0.0.1:8510) in a fresh browser tab. Index the same Click checkout and paste the same question. Leave it before the **Ask Qwen** click. Check the warning on a rehearsal take, then reload the fallback tab and index again to reset for recording. After capturing the segment, press **Ctrl+C** in the separate PowerShell window.

Before submission, play the whole MP4 at normal speed to check the **5:00** duration, readable text, and the handoffs for live narration. Keep it separate from the slides and source ZIP.
