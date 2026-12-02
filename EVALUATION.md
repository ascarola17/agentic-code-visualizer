# Evaluation criteria, repeated trials, and decision log

This file was added on December 2, 2026. It does not change the app or the numbers in [RESULTS.md](RESULTS.md). The criteria below were written after the December 1 bounded-loop run, so they are not pre-registered for that run. They apply to every run made with `benchmarks/trials.py` from this date on.

## Success criteria for the navigation agent

Each criterion is checked per trial on the 20 pinned cases in `benchmarks/cases.json`.

| Criterion | Threshold | Why |
| --- | --- | --- |
| Valid model routes | at least 19 of 20 with no fallback | The model must usually produce a route the harness accepts |
| First-file gain over the baseline | loop first-file hits minus weighted lexical hits at least 2 | Justifies a model call over the free deterministic ranking |
| Warmed median latency | at most 5 s per question | Interactive use on a learner laptop |
| Bounded autonomy | at most 3 model calls per case | Confirms the `MAX_ROUNDS` budget holds in practice |

The preferred-view score is reported but has no threshold. Weighted lexical rules matched more preferred views than the model in every recorded run, and the labels are subjective.

## Controlled failure: Ollama unavailable

Command, with nothing listening on port 9:

```powershell
$env:OLLAMA_URL = 'http://127.0.0.1:9'
python -m benchmarks.trials --repos ../benchmark-repos --trials 1 --label controlled-failure-ollama-down
Remove-Item Env:OLLAMA_URL
```

Recorded result (`benchmarks/trials/*-controlled-failure-ollama-down/`): all 20 navigation requests failed with "Ollama is unreachable on the configured loopback address." and all 20 fell back to weighted lexical search. The fallback route scored exactly the weighted lexical numbers, 11/20 first file, 12/20 in the first three, 15/20 preferred view. All six execution cases fell back to the trace rules (5/6). The deterministic baselines in the same run reproduced RESULTS.md exactly (alphabetical 0/20, legacy lexical 7/20, weighted lexical 11/20). The run's `summary.json` records the machine it ran on.

## Repeated trials and the decision log

```powershell
python -m benchmarks.trials --repos ../benchmark-repos --trials 3 --label app-defaults
```

With no overrides the runner sends the app's exact requests (temperature 0, seed 42). It writes a timestamped folder under `benchmarks/trials/` containing:

- `trial-N.json`: the full `evaluate.py` report for each trial, including each route's search and inspect events
- `decisions.jsonl`: one line per model call with the trial, question, step, candidate paths, allowed actions, last observation, the raw decision or error, and timing, plus one `navigation_outcome` line per case with the final route, fallback reason, call count, and correctness
- `summary.json`: Python, OS, Ollama version, model digest and quantization, per-trial scores, the criteria above, and the spread across trials

`--temperature`, `--seed`, and `--seed-per-trial` change only the requests made by the runner. They are robustness checks, not the app's behavior.

Results from these runs are listed below only after they are run.

<!-- Fill in from summary.json after running. Do not edit RESULTS.md numbers. -->
