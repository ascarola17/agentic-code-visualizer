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

## Results: app defaults, 3 trials (December 2, 2026)

Run by Bryan Amato on his own machine: Windows 10, Python 3.12.16, Ollama 0.40.19, `qwen3.5:4b` (digest `d8b0f5e9760c`, Q4_K_M). Raw files are in `benchmarks/trials/20261202T223844Z-app-defaults/`. This is an independent rerun of the loop. It is not the December 1 run behind RESULTS.md, and its model digest differs from the one recorded there. Every number below comes from that folder's `summary.json`.

| Method | First file (of 20) | In first 3 | MRR@3 | Preferred view | Median seconds | Fallbacks |
| --- | --- | --- | --- | --- | --- | --- |
| Alphabetical | 0 | 0 | 0.000 | 6 | 0.0 | 0 |
| Legacy lexical | 7 | 12 | 0.467 | 6 | 0.008 to 0.010 | 0 |
| Weighted lexical | 11 | 12 | 0.575 | 15 | 0.0005 | 0 |
| Bounded loop, Qwen | 14 | 14 | 0.700 | 9 | 1.13, 0.96, 0.95 | 0 |

Execution examples (6): fixed default 2, trace rules 5, Qwen 4 in every trial.

All four criteria were met in every trial: 20 of 20 valid model routes (threshold 19), 3 more first-file hits than weighted lexical (threshold 2), warmed median under 1.2 s (threshold 5 s), and at most 3 model calls per case. Across the 60 case runs in `decisions.jsonl`, 6 used one call, 21 used two, and 33 used three, 147 calls in total.

What the runs show, and what they do not:

- **Repeatable, not shown robust.** All three trials returned identical routes for all 20 cases. That is expected at temperature 0 with seed 42, so three trials measure repeatability only. A spread needs the `--temperature` and `--seed-per-trial` options.
- **The loop beats weighted lexical on 4 cases and loses on 1.** It won on the context-passing decorator, the middleware handler, the management entry point, and the per-view cache decorator. It lost on the ETag helper. The shortlist ceiling is 18 of 20, so 14 leaves 4 reachable cases missed.
- **It does not beat the single-call version on this benchmark.** The November 29 single call scored 15 of 20 first file at a 0.634 s median (`benchmarks/results.json`). The loop scored 14 of 20 at about 1 s. Those runs were on different days with different model digests, so the comparison is indicative only.
- **The loop mostly inspects.** Of 147 navigation calls, 84 chose inspect, 60 chose finish, and 3 chose search, one case per trial.
- **The loop barely chooses a view.** It returned `source` in 19 of 20 cases and `dependencies` once. A constant `source` answer would score 8 of 20 on preferred view, against the loop's 9 of 20 and the weighted rules' 15 of 20.
- **Qwen is not better than the rules on execution.** It scored 4 of 6 against 5 of 6 for the rules.
- **The criteria were written after the December 1 run.** They are not pre-registered, and this run does not change that.
