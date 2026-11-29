# Agentic Code Visualization for Interactive Learning

CS 5390 — Andi Scarola, Jonathan Kim, Mash Momoh, Bryan Amato.

## Goal
Turn actual Python execution traces into interactive educational visualizations. A local Qwen model selects a view from validated options; the trace, not the model, supplies values.

## Planned architecture
- Isolated, resource-limited Python execution; no host execution of untrusted code.
- Structured line/call/return events and variable snapshots.
- Local llama.cpp model endpoint, validated visualization choices, deterministic fallback.
- Interactive playback, arrays, variables and call stacks.

## Evaluation
Compare fixed variable view, deterministic rules and model-selected views on labeled examples. Report accuracy, invalid choices, fallback frequency and latency. No results yet.

## Status
Initial project specification only; implementation and setup instructions pending.

## References and credits
Python Tutor (https://pythontutor.com/) and https://github.com/topics/codebase-visualization are candidate references. No third-party project code incorporated yet. AI assistance: ChatGPT helped draft this initial scaffold. Record exact licenses and attribution for any reused snippets.

## Submission
December 2, 2026, 5:59 PM: source ZIP with reproducibility instructions and evidence, editable three-slide deck, PDF, five-minute MP4. Each member submits all materials individually.
