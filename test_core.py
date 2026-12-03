import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import URLError

from agent import choose_trace, rule
from execution import run
from ollama_client import ModelError, ask
from runner import MAX_EVENTS, MAX_OUTPUT, trace


class CoreTests(unittest.TestCase):
    def test_loop(self):
        result = trace("a=[1,2]\ns=0\nfor n in a:\n s+=n\nprint(s)")
        self.assertEqual(result["output"], "3\n")
        self.assertTrue(any(rule(event) == "array" for event in result["events"]))
        self.assertTrue(any("s" in event["changed"] for event in result["events"]))

    def test_nested_frames_and_returns(self):
        result = trace("def f(x):\n return x+1\nprint(f(2))")
        self.assertTrue(any(rule(event) == "stack" for event in result["events"]))
        call = next(e for e in result["events"] if e["event"] == "call" and e["stack"][0] == "f")
        returned = next(e for e in result["events"] if e["event"] == "return" and e["stack"][0] == "f")
        module = next(e for e in result["events"] if e["event"] == "call" and e["stack"][0] == "<module>")
        self.assertIsNone(module["caller_id"])
        self.assertEqual(call["caller_id"], module["frame_id"])
        self.assertEqual(call["frame_id"], returned["frame_id"])
        self.assertEqual(returned["detail"], 3)

    def test_line_snapshots_preserve_old_values_and_deletion(self):
        result = trace("a=[1,2]\na[0]=9\nb='x'\ndel b\nprint(a)")
        values = [e["variables"]["a"] for e in result["events"] if "a" in e["variables"]]
        self.assertIn([1, 2], values)
        self.assertIn([9, 2], values)
        self.assertTrue(any("b" in event["removed"] for event in result["events"]))

    def test_incremental_unicode_output(self):
        result = run("print('😀')\nprint('second')")
        self.assertEqual(result["output"], "😀\nsecond\n")
        self.assertIn(2, [event["output_offset"] for event in result["events"]])

    def test_exception_event_and_syntax_error(self):
        handled = trace("try:\n 1/0\nexcept ZeroDivisionError:\n pass")
        self.assertIsNone(handled["error"])
        self.assertIn("ZeroDivisionError", [e.get("detail") for e in handled["events"]])
        self.assertIn("ZeroDivisionError", trace("1/0")["error"])
        syntax = run("def bad(")
        self.assertFalse(syntax["events"])
        self.assertIn("SyntaxError", syntax["error"])

    def test_trace_limit_and_output_cap(self):
        limited = trace("while True:\n pass")
        self.assertEqual(len(limited["events"]), MAX_EVENTS)
        self.assertTrue(limited["truncated"])
        output = trace("print('a'*10000, end='')")
        self.assertEqual(len(output["output"]), MAX_OUTPUT)

    def test_timeout_and_large_nonfinite_values(self):
        with self.assertRaisesRegex(ValueError, "exceeded"):
            run("import time; time.sleep(4)", timeout=.2)
        result = run("a=float('nan')\nb=2**100000")
        names = result["events"][-1]["variables"]
        self.assertEqual(names["a"], "nan")
        self.assertEqual(names["b"], "<large int>")

    def test_single_agent_decision_and_rule_fallback(self):
        events = trace("values = [1,2]\nprint(values)")["events"]
        with patch("agent.ask", return_value=({"view": "array"}, {"seconds": .1})) as model:
            self.assertEqual(choose_trace(events)["source"], "model")
        model.assert_called_once()
        with patch("agent.ask", return_value=({"view": "stack"}, {})):
            decision = choose_trace(events)
        self.assertEqual(decision["view"], "array")
        self.assertIn("reason", decision)


    def test_rule_exec_flag_skips_the_model_only_when_set(self):
        events = trace("total = 0\nfor n in [1, 2]:\n    total += n")["events"]
        with patch("agent.ask", return_value=({"view": "variables"}, {})) as model, \
                patch.dict("os.environ", {"CODELENS_RULE_EXEC": "1"}):
            decision = choose_trace(events)
        model.assert_not_called()
        self.assertEqual(decision, {"view": choose_trace(events, use_model=False)["view"], "source": "rules"})
        with patch("agent.ask", return_value=({"view": "variables"}, {})) as model, \
                patch.dict("os.environ", {}, clear=False) as env:
            env.pop("CODELENS_RULE_EXEC", None)
            self.assertEqual(choose_trace(events)["source"], "model")
        model.assert_called_once()

class OllamaTests(unittest.TestCase):
    def test_native_payload_and_metrics(self):
        raw = {"message": {"content": "{\"view\":\"stack\"}"}, "load_duration": 2_000_000_000}
        with patch.dict(os.environ, {"OLLAMA_URL": "http://localhost:11434", "MODEL_NAME": "qwen3.5:4b"}):
            with patch("ollama_client.build_opener") as build:
                opened = build.return_value.open
                opened.return_value.__enter__.return_value = SimpleNamespace(read=lambda _: json.dumps(raw))
                decision, timing = ask("Choose", {"test": 1}, {"type": "object"})
        req = opened.call_args.args[0]
        payload = json.loads(req.data)
        self.assertEqual(req.full_url, "http://localhost:11434/api/chat")
        self.assertFalse(payload["think"])
        self.assertFalse(payload["stream"])
        self.assertEqual(payload["options"]["num_ctx"], 4096)
        self.assertEqual(timing["load_seconds"], 2.0)
        self.assertEqual(decision["view"], "stack")

    def test_reject_remote_and_handle_unavailable(self):
        with patch.dict(os.environ, {"OLLAMA_URL": "https://example.com"}):
            with self.assertRaisesRegex(ModelError, "loopback"):
                ask("a", {}, {})
        with patch.dict(os.environ, {"OLLAMA_URL": "http://127.0.0.1"}):
            with patch("ollama_client.build_opener") as build:
                build.return_value.open.side_effect = URLError("missing")
                with self.assertRaisesRegex(ModelError, "unreachable"):
                    ask("a", {}, {})


if __name__ == "__main__":
    unittest.main()
