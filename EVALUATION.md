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

## Robustness check: sampling temperature

The app always runs at temperature 0. To see how much the 14 of 20 depends on that, the runner was rerun at temperature 0.7 and 1.0 with a different seed per trial (42, 43, 44), one run after another on the same machine so latency stays comparable. Folders: `benchmarks/trials/20261202T225637Z-temp-0.7/` and `benchmarks/trials/20261202T231559Z-temp-1.0/`. A run at 0.3 was planned and not made. These are robustness checks, not the behavior of the app.

| Temperature | First file per trial | Mean | Top 3 range | Preferred view range | Fallbacks | Median seconds | Trials meeting every criterion |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0 (app default) | 14, 14, 14 | 14.0 | 14 | 9 | 0 | 0.95 to 1.13 | 3 of 3 |
| 0.7 | 13, 15, 16 | 14.7 | 13 to 17 | 8 to 15 | 2 (one trial) | 0.73 to 0.95 | 2 of 3 |
| 1.0 | 13, 14, 12 | 13.0 | 12 to 15 | 6 to 9 | 1 (one trial) | 0.75 to 1.09 | 2 of 3 |

- **Sampling adds spread and no reliable gain.** The 0.7 mean is 0.7 above temperature 0, which is smaller than the 3-file range across its own trials. The 1.0 mean is 1.0 below. One 0.7 trial reached 16 of 20, above the single call's 15, and another scored 13.
- **Two criteria failed under sampling.** One 0.7 trial had 2 fallbacks (both "invalid navigation action"), leaving 18 of 20 valid routes against the threshold of 19. One 1.0 trial beat weighted lexical by only 1 file against the threshold of 2.
- **Cases split into stable and unstable.** Across the four runs at 0 and 0.7, 11 cases were always right, 2 always wrong, and 7 changed with sampling. Only 12 of 20 cases kept the same first file in every 0.7 trial, and 10 of 20 at 1.0.
- **Latency did not change meaningfully.** The medians stay near 1 s at every setting.
- **Temperature 0 is the setting with the most stable results here.** That does not show it is optimal, only that these runs found nothing better.

## Loop diagnosis (December 2, 2026, branch bryan/loop-diagnosis)

Offline numbers come from `python -m benchmarks.diagnose` on the pinned checkouts. No model arm was run for this section; every model cell is pending a `trials.py` run on a machine with Ollama.

| Measure | 20 cases | 10 held-out (`benchmarks/holdout.json`) |
| --- | --- | --- |
| Ranker first file | 11 | 1 |
| Ranker recall@3 | 12 | 5 |
| Ranker recall@10 (file reaches the chooser) | 18 | 5 |
| Rule view (`default_view`) matches | 15 | 7 |

Held-out labels were written from the pinned source before any variant was run.

| Arm | First file | Top 3 | Views | Fallbacks | Calls | Median |
| --- | --- | --- | --- | --- | --- | --- |
| Loop, app defaults | not run here | | | | | |
| (a) `CODELENS_RULE_VIEW=1` | same as loop by construction | same | 15/20 and 7/10 by construction | same | same | same |
| (b) retry on invalid action | not run | | | | | |
| (c) inspect window on best symbol | not implemented | | | | | |
| (d) more symbols per file | not implemented | | | | | |
| (e) instruction wording | not implemented | | | | | |

Arm (a) replaces only the model's view with `default_view(question)` after the route is validated. `default_view` reads only the question and the scorer checks views independently of the file, so its view score equals the rule baseline and its files, calls, fallbacks and latency equal the loop's. A `trials.py` run is still required before it counts as accepted.


### Loop diagnosis results (December 2, 2026)

One trial per row, temperature 0, all runs with 0 fallbacks and at most 3 model calls. Tuned = the 20 original cases. Held-out = 10 new cases written after the tuning (benchmarks/holdout.json). Every flag is off by default. Predictions were written before the runs.

| Arm (flag) | Set | First file | Top 3 | Views | Median s | Run folder | Accepted |
|---|---|---|---|---|---|---|---|
| App defaults | tuned | 14/20 | 14/20 | 9/20 | about 1.1 | 20261202T223844Z-app-defaults | baseline |
| App defaults | held-out | 3/10 | 3/10 | 8/10 | 1.15 | 20261203T000024Z-base-holdout | baseline |
| Weighted ranker, no model | tuned | 11/20 | 12/20 | 15/20 | 0.0005 | same runs | reference |
| Weighted ranker, no model | held-out | 1/10 | 5/10 | 7/10 | 0.0006 | same runs | reference |
| (a) rule view (`CODELENS_RULE_VIEW`) | tuned | 14 | 14 | 15 | 1.07 | 20261203T000101Z-ruleview-tuned | no |
| (a) rule view | held-out | 3 | 3 | 7 | 1.20 | 20261203T000143Z-ruleview-holdout | no, views 1 lower on held-out |
| (c) pad route (`CODELENS_PAD_ROUTE`) | tuned | 14 | 15 | 9 | 1.11 | 20261203T000325Z-pad-tuned | no, +1 top 3 only |
| (c) pad route | held-out | 3 | 4 | 8 | 1.16 | 20261203T000407Z-pad-holdout | no, +1 top 3 only |
| (d) inspect match (`CODELENS_INSPECT_MATCH`) | tuned | 14 | 14 | 9 | 0.83 | 20261203T000442Z-inspect-tuned | no |
| (d) inspect match | held-out | 4 | 4 | 8 | 1.12 | 20261203T000522Z-inspect-holdout | no, +1 question on 10 |
| (c)+(d) combined | tuned | 14 | 15 | 9 | 0.81 | 20261203T000631Z-combo-tuned | no |
| (c)+(d) combined | held-out | 4 | 4 | 8 | 1.14 | 20261203T000712Z-combo-holdout | no |

Not run: (b) retry on invalid action, (e) per-action schema (neither can change the default numbers, which had 0 fallbacks). (f) `CODELENS_VIEW_WORDS` was computed offline and changes the view for 0 of the 30 questions. (g) `CODELENS_RULE_EXEC` returns the rule's view, which scored 5/6 in all 9 recorded trials against 4/6 for Qwen; it is the rule replacing the model, not a model improvement.

What this shows:
- The loop beats the weighted ranker on first file on both sets (14 vs 11 tuned, 3 vs 1 held-out). It is worse on top 3 on held-out (3 vs 5) because it returns one file.
- On the 10 new questions the loop finds the right first file in 3 of 10, against 14 of 20 on the questions it was tuned on. The tuned number overstates how well it generalizes.
- Every flagged change moved at most one question per set, and the effects did not add up in the combined run. None is accepted.
- Rule view gives +6 views on the tuned set (9 to 15) and 1 fewer on the held-out set (8 to 7). Qwen's view choice is close to constant "source", which scores well when most labels are "source".
- The measured limit is the ranker: it puts the right file in the shortlist for 18 of 20 tuned cases but only 5 of 10 held-out cases. A file the ranker does not shortlist cannot be chosen by the model.
- Sample sizes are small (20 and 10 questions, one trial each at temperature 0), so one question is 5 to 10 points.
