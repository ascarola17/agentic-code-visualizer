"""Bounded, structured calls to the local Ollama service."""
import json
import os
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

DEFAULT_MODEL = "qwen3.5:4b"


class ModelError(Exception):
    """A short, user-facing inference failure."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ModelError("Ollama unexpectedly redirected the local request.")


def model_name():
    return os.getenv("MODEL_NAME") or DEFAULT_MODEL


def ask(system, context, schema, *, model=None):
    endpoint = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/") + "/api/chat"
    try:
        url = urlsplit(endpoint)
    except ValueError as exc:
        raise ModelError("OLLAMA_URL is not a valid loopback URL.") from exc
    if url.scheme != "http" or url.hostname not in {"127.0.0.1", "localhost", "::1"} or url.username:
        raise ModelError("Ollama must use a loopback address.")
    model = model or model_name()
    try:
        timeout = min(120, max(1, float(os.getenv("OLLAMA_TIMEOUT", "65"))))
    except ValueError as exc:
        raise ModelError("OLLAMA_TIMEOUT must be a number of seconds.") from exc

    payload = {
        "model": model,
        "stream": False,
        "keep_alive": "10m",
        "format": schema,
        "options": {"temperature": 0, "seed": 42, "num_ctx": 4096, "num_predict": 100},
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": json.dumps(context, ensure_ascii=False, separators=(",", ":"))},
        ],
    }
    if model.startswith("qwen3"):
        payload["think"] = False
    request = Request(endpoint, json.dumps(payload).encode(), {"Content-Type": "application/json"})
    start = time.perf_counter()
    try:
        with build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=timeout) as response:
            raw = json.loads(response.read(65536))
        decision = json.loads(raw["message"]["content"])
        if not isinstance(decision, dict):
            raise ValueError("Expected object")
    except HTTPError as exc:
        if exc.code == 404:
            raise ModelError(f"{model} is unavailable in Ollama. Check ollama list.") from exc
        raise ModelError(f"Ollama returned HTTP {exc.code}.") from exc
    except TimeoutError as exc:
        raise ModelError(f"Ollama timed out after {timeout:g} seconds.") from exc
    except (URLError, OSError) as exc:
        raise ModelError("Ollama is unreachable on the configured loopback address.") from exc
    except (KeyError, ValueError, TypeError) as exc:
        raise ModelError("Ollama returned an invalid decision.") from exc
    return decision, {
        "model": model,
        "seconds": round(time.perf_counter() - start, 3),
        "load_seconds": round((raw.get("load_duration") or 0) / 1e9, 3),
        "generated_tokens": raw.get("eval_count"),
    }
