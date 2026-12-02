# Setup and reproduction

## Run the app

Use Python 3.12, Git for public repository checkout, and a modern browser. Chromium is the verified test browser. The frontend ships as HTML, CSS, and JavaScript. Running it requires no Node build or hosted service. All commands below run from the checkout root. Each step shows PowerShell first, then the macOS and Linux shell equivalent where one has been verified.

```powershell
py -3.12 -m venv .venv
$python = '.\.venv\Scripts\python.exe'
& $python -m pip install -r requirements.txt
& $python -m streamlit run dashboard.py
```

On macOS or Linux:

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m streamlit run dashboard.py
```

The default is `http://127.0.0.1:8502`. Add `--server.port 8503` to the final command if the default port is in use. Use **Repositories** for local folders and public GitHub URLs. Use **Execution** for the trusted Python examples.

## Ollama

If Ollama is already running in the Windows tray, use that instance. Otherwise, run `ollama serve` in another terminal. Verify the model is installed with `ollama list`. If it is absent and a download is desired, run `ollama pull qwen3.5:4b`.

On macOS, Homebrew installs Ollama. Run `ollama serve` in its own terminal and leave it running, then pull and check the model from another. The model is a 4.0 GB download.

```bash
brew install ollama
ollama serve
ollama pull qwen3.5:4b
ollama list
```

On Linux, install Ollama with the installer from [ollama.com](https://ollama.com/download), then use the same `ollama` commands.

| Variable | Default | Purpose |
| --- | --- | --- |
| `OLLAMA_URL` | `http://127.0.0.1:11434` | Native Ollama base URL on loopback |
| `MODEL_NAME` | `qwen3.5:4b` | Exact installed tag. Set this to use a different installed model |
| `OLLAMA_TIMEOUT` | `65` | Socket timeout in seconds, clamped to 1–120 |

Set a variable before starting Streamlit, for example `$env:MODEL_NAME = 'qwen2.5-coder:7b'`. On macOS or Linux, put it in front of the command, as in `OLLAMA_TIMEOUT=5 .venv/bin/python -m streamlit run dashboard.py`. The earlier OpenAI-compatible `MODEL_URL` setting has been replaced by `OLLAMA_URL`. The app calls `/api/chat` with a JSON schema, a 4,096-token context, 100 output tokens, temperature zero, and ten minutes of model keep-alive. It disables thinking for Qwen 3-family models. Repository requests send a question and compact indexed metadata for at most ten files. Execution requests send only aggregate trace statistics and variable names. Playback issues no additional inference requests.

On a slow cold start, open `ollama ps` to check processor placement and `ollama list` to check the tag. Try the default 4B model before switching to a larger model. If inference is unavailable, the app displays the failure and uses local lexical ranking or trace rules. The browser can keep working with those deterministic controls.

## Test the app

```powershell
& $python -m unittest test_core test_repo test_repo_replay -v
& $python -m pip install -r requirements-test.txt
& $python -m playwright install chromium --only-shell
& $python -m playwright install webkit
& $python -m unittest test_browser -v
```

On macOS or Linux:

```bash
.venv/bin/python -m unittest test_core test_repo test_repo_replay -v
.venv/bin/python -m pip install -r requirements-test.txt
.venv/bin/python -m playwright install chromium webkit
.venv/bin/python -m unittest test_browser -v
```

The browser suite runs twice: in Chromium, and in WebKit, the engine behind Safari. The WebKit run is skipped when that browser is not installed. Each run starts a separate Streamlit process and a deterministic Ollama-compatible fixture on ephemeral loopback ports. The optional runs below use the real pinned Django checkout, public GitHub, and an installed local model.

```powershell
$env:CODELENS_DJANGO_PATH = (Resolve-Path ../benchmark-repos/django).Path
$env:CODELENS_REMOTE_BROWSER = '1'
& $python -m unittest test_browser -v
$env:CODELENS_BROWSER_LIVE = '1'
& $python -m unittest test_browser.BrowserTests.test_qwen_route_and_fallback test_browser.BrowserTests.test_execution_play_seek_restart_and_trace_error -v
```

## Reproduce the evaluation

The commands in this section and the next are written for PowerShell. They have not been run on macOS or Linux.

Use a separate directory for the upstream repositories. The following reads the pinned tags from the checked-in manifest. The evaluator checks each full commit SHA and verifies that the checkout is clean before scoring. These checkouts are inputs and are excluded from the submission archive.

```powershell
New-Item -ItemType Directory -Force ../benchmark-repos | Out-Null
$manifest = Get-Content benchmarks/cases.json -Raw | ConvertFrom-Json
foreach ($entry in $manifest.PSObject.Properties) {
    $name = $entry.Name
    $repo = $entry.Value
    git -c advice.detachedHead=false -c core.longpaths=true clone --depth 1 --branch $repo.tag $repo.url "../benchmark-repos/$name"
    if ($LASTEXITCODE -ne 0) { throw "Unable to clone $name" }
}
& $python evaluate.py --repos ../benchmark-repos --no-model --output baseline-reproduced.json
& $python evaluate.py --repos ../benchmark-repos --output qwen-reproduced.json
```

To evaluate another installed Ollama tag, add `--model <tag>`. For repeated trials, a per-call decision log, the written success criteria, and the controlled Ollama-down failure, see [EVALUATION.md](EVALUATION.md). An unloaded model includes its first-load cost in wall time. The JSON output keeps each candidate route, view, rank, latency, and fallback reason.

## Reproduce the TypeScript scale check

The scale check uses a sparse checkout of the pinned compiler and test sources.

```powershell
$ts = '../benchmark-repos/ts-scale'
git -c core.longpaths=true clone --depth 1 --branch v5.8.3 --no-checkout https://github.com/microsoft/TypeScript.git $ts
git -C $ts -c core.longpaths=true sparse-checkout set --cone src tests/cases
git -C $ts -c core.longpaths=true checkout --detach HEAD
& $python -m benchmarks.scale $ts --output scale-reproduced.json
```
