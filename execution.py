"""Launch the trusted snippet tracer with bounded waiting."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

EXAMPLES = {
    "Running total": "values = [2, 4, 6]\ntotal = 0\nfor n in values:\n    total += n\n    print(total)",
    "Recursive factorial": "def factorial(n):\n    if n <= 1:\n        return 1\n    return n * factorial(n - 1)\n\nprint(factorial(4))",
    "Bubble sort": "a = [3, 1, 2]\nfor i in range(len(a)):\n    for j in range(len(a) - i - 1):\n        if a[j] > a[j + 1]:\n            a[j], a[j + 1] = a[j + 1], a[j]\nprint(a)",
    "Handled exception": "for value in [2, 0, 4]:\n    try:\n        print(12 // value)\n    except ZeroDivisionError:\n        print('Skipped zero')",
    "Unit conversion": "celsius = 28\nfahrenheit = celsius * 9 / 5 + 32\nprint(fahrenheit)",
    "Sum positive values": "def positive(value):\n    return value > 0\n\nvalues = [-3, 4, 8, -1]\ntotal = 0\nfor value in values:\n    if positive(value):\n        total += value\nprint(total)",
}


def run(code, *, timeout=5):
    if len(code) > 12_000:
        raise ValueError("Keep the snippet under 12,000 characters.")
    try:
        with tempfile.TemporaryDirectory(prefix="codelens-trace-") as cwd:
            result = subprocess.run(
                [sys.executable, "-I", str(Path(__file__).with_name("runner.py").resolve())],
                input=code.encode("utf-8"), cwd=cwd, capture_output=True, timeout=timeout,
            )
    except subprocess.TimeoutExpired as exc:
        raise ValueError(f"Execution exceeded {timeout:g} seconds.") from exc
    if result.returncode:
        raise ValueError(f"The trace process exited with status {result.returncode}.")
    try:
        return json.loads(result.stdout)
    except (UnicodeError, ValueError) as exc:
        raise ValueError("The trace process did not return a readable trace.") from exc
