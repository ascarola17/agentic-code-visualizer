"""Capture bounded execution traces for trusted Python snippets."""
import contextlib
import io
import json
import math
import sys
from itertools import islice

MAX_EVENTS = 500
MAX_OUTPUT = 8_000
MAX_ITEMS = 32
MAX_VARIABLES = 40
FILENAME = "<student>"


class TraceLimit(Exception):
    pass


class Output(io.StringIO):
    def write(self, value):
        remaining = max(0, MAX_OUTPUT - self.tell())
        super().write(value[:remaining])
        return len(value)


def snapshot(value, depth=0, budget=None):
    if budget is None:
        budget = [2_400]
    budget[0] -= 8
    kind = type(value)
    if budget[0] <= 0:
        return "<snapshot limit>"
    if value is None or kind is bool:
        return value
    if kind is int:
        budget[0] -= 78
        return value if value.bit_length() < 256 else "<large int>"
    if kind is float:
        budget[0] -= 25
        return value if math.isfinite(value) else str(value)
    if kind is str:
        text = value[:min(budget[0], 200)]
        budget[0] -= len(text)
        return text
    if depth >= 2:
        return f"<{kind.__name__}>"
    if kind in (list, tuple):
        result = []
        for item in value[:MAX_ITEMS]:
            if budget[0] <= 8:
                break
            result.append(snapshot(item, depth + 1, budget))
        if len(value) > len(result):
            result.append("<truncated>")
        return result
    if kind is dict:
        result = {}
        for key, item in islice(value.items(), MAX_ITEMS):
            if budget[0] <= 88:
                break
            name = (str(key)[:80] if type(key) in (str, int, float, bool) and
                    (type(key) is not int or key.bit_length() < 256) else f"<{type(key).__name__}>")
            budget[0] -= len(name)
            result[name] = snapshot(item, depth + 1, budget)
        return result
    return f"<{kind.__name__}>"


def trace(code):
    events, frame_ids, last_variables = [], {}, {}
    output = Output()
    error = None
    serial = 0

    def hook(frame, event, arg):
        nonlocal serial
        if frame.f_code.co_filename != FILENAME:
            return None
        if event not in {"line", "call", "return", "exception"}:
            return hook
        if len(events) >= MAX_EVENTS:
            raise TraceLimit(f"Stopped after {MAX_EVENTS} events.")
        if frame not in frame_ids:
            serial += 1
            frame_ids[frame] = serial
        identity = frame_ids[frame]
        stack = []
        active = frame
        while active and active.f_code.co_filename == FILENAME:
            stack.append(active.f_code.co_name)
            active = active.f_back
        variables = {}
        snapshot_budget = 12_000
        for key, value in frame.f_locals.items():
            if key.startswith("__"):
                continue
            budget = [min(snapshot_budget, 2_400)]
            before = budget[0]
            variables[key] = snapshot(value, budget=budget)
            snapshot_budget -= before - budget[0] + len(key)
            if len(variables) >= MAX_VARIABLES or snapshot_budget <= 8:
                break
        previous = last_variables.get(identity, {})
        item = {
            "line": max(1, frame.f_lineno), "event": event, "variables": variables, "stack": stack,
            "changed": [key for key in variables if key not in previous or variables[key] != previous[key]],
            "removed": [key for key in previous if key not in variables],
            "output_offset": output.tell(), "frame_id": identity,
        }
        if event == "call":
            item["caller_id"] = frame_ids.get(frame.f_back)
        elif event == "exception":
            item["detail"] = arg[0].__name__
        elif event == "return":
            item["detail"] = snapshot(arg)
        events.append(item)
        if event == "return":
            frame_ids.pop(frame)
            last_variables.pop(identity, None)
        else:
            last_variables[identity] = variables
        return hook

    previous_trace = sys.gettrace()
    try:
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            program = compile(code, FILENAME, "exec")
            sys.settrace(hook)
            exec(program, {"__name__": "__main__"})
    except (Exception, SystemExit, KeyboardInterrupt) as exc:
        error = f"{type(exc).__name__}: {str(exc)[:500]}"
    finally:
        sys.settrace(previous_trace)
    return {"events": events, "output": output.getvalue(), "error": error,
            "truncated": bool(error and error.startswith("TraceLimit:"))}


if __name__ == "__main__":
    sys.stdout.buffer.write(json.dumps(trace(sys.stdin.buffer.read().decode("utf-8")),
                                       ensure_ascii=True, allow_nan=False).encode("utf-8"))
