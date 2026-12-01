# Measured results

Measured on November 29, 2026, on Windows 11 with Python 3.12.2, an RTX 4060 with 8 GB of VRAM, and Ollama 0.40.17. The scored model was `qwen3.5:4b`, an installed Q4_K_M build with digest `2a654d98e6fba55d452b7043684e9b57a947e393bbffa62485a7aac05ee4eefd`. [Per-case results and timings](benchmarks/results.json)

## Repository navigation

The evaluation used 20 hand-labeled questions covering Click, Express, Django, and CPython. Each case specifies a target file, a source anchor checked by the evaluator, and a preferred view. All methods used the same index. Alphabetical ordering uses the first three paths as a fixed baseline. Legacy lexical reproduces the original substring ranking. Weighted lexical uses the new search index and a deterministic view rule. Qwen reorders up to ten weighted lexical candidates and chooses a view.

| Method | First file correct | Target in first three | MRR@3 | Preferred view | Median per question |
| --- | ---: | ---: | ---: | ---: | ---: |
| Alphabetical | 0/20 | 0/20 | 0.000 | 6/20 | Fixed list |
| Legacy lexical | 7/20 | 12/20 | 0.467 | 6/20 | 5.7 ms |
| Weighted lexical | 11/20 | 12/20 | 0.575 | 15/20 | 0.4 ms |
| Qwen | 15/20 | 17/20 | 0.792 | 9/20 | 0.634 s |

MRR@3 averages the reciprocal rank of the target when it appears in the first three results, assigning zero when it is absent. All 20 Qwen navigation responses were valid and used the model. The target appeared in 18 out of 20 shortlists. Qwen improved file ranking on these tasks, while the deterministic rules matched the preferred views more often. The measured median reflects a warmed model. Initial model loading can add tens of seconds and varies with GPU memory and disk state.

| Repository | Pinned tag | Source files | Local import edges | Scanned source | Index time |
| --- | --- | ---: | ---: | ---: | ---: |
| Click | 8.1.8 | 70 | 114 | 0.58 MB | 0.16 s |
| Express | v5.1.0 | 142 | 56 | 0.56 MB | 0.11 s |
| Django | 5.2 | 2,864 | 9,584 | 18.59 MB | 5.04 s |
| CPython | v3.12.0 | 2,804 | 10,116 | 55.75 MB | 7.71 s |

These four indexes stayed within the overall file and byte budgets. Django recorded one parser failure. CPython recorded six parser failures and skipped four oversized files. Edges count resolved local Python and JavaScript or TypeScript imports. Other source languages contribute inventory and searchable paths. Times cover local indexing through construction of the search index and adjacency lists. [Pinned cases and source anchors](benchmarks/cases.json)

## Bounded agent loop follow-up

On December 1, 2026, the default local `qwen3.5:4b` loop was run once on the same 20 labeled questions and four pinned checkouts using `python evaluate.py --repos <checkout-directory> --output loop-results.json`. All 20 returned valid model routes with no fallback. The model finished immediately on two cases and used at least one tool on 18, totaling 28 bounded source inspections and one refined search.

| Method | First file correct | Target in first three | MRR@3 | Preferred view | Median per question |
| --- | ---: | ---: | ---: | ---: | ---: |
| Weighted lexical (same run) | 11/20 | 12/20 | 0.575 | 15/20 | 0.5 ms |
| Bounded Qwen loop | 14/20 | 14/20 | 0.700 | 9/20 | 1.777 s |

The loop exposes auditable search and source-inspection steps in Replay. On this small repeat benchmark it was slower and did not improve accuracy over the earlier single-call Qwen run (15/20 first, 17/20 in the first three); it did find the correct first file more often than lexical search alone. The six separate execution-view cases were 5/6 for rules and 4/6 for the model in the follow-up run. These results are illustrative, not a generalization claim.

## Large-repository scale check

A pinned TypeScript v5.8.3 sparse checkout containing the compiler and test cases yielded **19,670 indexed source files** and **2,014 local imports**. The first index scanned 27.15 MB in **173.35 s**. Searching that in-memory index for the exact identifier `createScanner` returned `src/compiler/scanner.ts` first in 0.81 ms. Building its two-hop dependency neighborhood took 0.09 ms and returned 45 nodes and 91 edges. The index stayed within the overall cap. The neighborhood reached its rendering cap, which the interface reports.

This run covers the sparse checkout described in the setup instructions. It excludes checkout time and browser rendering time. Large first-time Windows scans can take several minutes. The browser separately verified indexing and navigation through the full pinned Django checkout. [Raw scale measurements](benchmarks/scale-results.json)

## Execution view selection

Across six classroom traces, a fixed Variables view matched 2/6 reference labels. The deterministic rules and Qwen each matched 5/6. Both chose Call stack for **Sum positive values**, whose label was Arrays. All six scored execution decisions came from the model. The browser uses the chosen view as a starting point and lets the learner switch views. The model never generates trace values or program output.

## Installed model smoke test

Each installed Qwen tag selected the Click shell-completion implementation first on the same navigation question. Request time included model loading during these sequential tag switches.

| Installed model | Request time | Ollama load time |
| --- | ---: | ---: |
| qwen2.5-coder:7b | 8.415 s | 7.664 s |
| qwen3.5:4b-16k | 7.202 s | 6.318 s |
| qwen3.5:4b | 7.683 s | 6.766 s |

Ollama reported 100% GPU placement and 4,096 context tokens for the default model after the test. [Smoke test responses](benchmarks/model-smoke.json)

## Software verification

- **28 unit tests** (`test_core`, `test_repo`, `test_repo_replay`) covered Python and JavaScript or TypeScript resolution, exact symbol search, index caps and deep Windows paths, source windows, folder aggregation, graph direction and cycles, decision validation and fallback, the bounded agent loop's tool validation and step budget, replay provenance, trace state changes, exceptions, Unicode output, runtime timeout, and trace limits.
- **Nine Chromium workflows** covered local and public GitHub indexing, real Django navigation, graph refocusing, Fit all, weighted folder highlighting and drill-down, dependency walkthrough playback, source and symbol views, the model route and fallback through an HTTP fixture, playback controls and changes, the recursive runtime call tree, and repository replacement at mobile width.
- **Two live-model Chromium checks** repeated repository routing and execution playback against the installed Ollama instance.
- The 3,601-file generated unit fixture also exercised search beyond the original 3,000-file boundary.

The benchmark uses a small hand-labeled set, a single hardware configuration, and one run of the scored model. Its timings and scores characterize this setup. View labels are subjective, and the run does not measure learning outcomes, complete import-graph recall, or generalization across models. [Reproduction instructions](SETUP.md)
