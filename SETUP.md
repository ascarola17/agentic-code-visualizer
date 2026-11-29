# Prototype setup
Python 3.10+ recommended. Install with `python -m pip install -r requirements.txt`. Run `python -m streamlit run app.py` from the repository root. Run tests with `python -m unittest test_core` and smoke evaluation with `python evaluate.py`.

Optional local Qwen: start llama.cpp's OpenAI-compatible server with a Qwen instruct GGUF obtained from its official model distribution; set MODEL_URL to the full chat completions endpoint (e.g. http://127.0.0.1:8080/v1/chat/completions) and MODEL_NAME to the server's model alias. Without it, the application explicitly labels rule-based fallback.

Only execute trusted classroom examples locally. Subprocess timeout and trace limit are not isolation. Do not expose this prototype to untrusted users. No external visualizer source copied. Tests and model results have not yet been run or verified.
