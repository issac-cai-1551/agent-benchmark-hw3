"""List Python traceback signals in public tool output, without changing scores."""
import csv
import json
from pathlib import Path
import sys


def signals(path):
    for line, raw in enumerate(path.read_text().splitlines(), 1):
        event = json.loads(raw)
        message = event["message"]
        if message["role"] != "tool":
            continue
        data = json.loads(message["content"])
        output = data.get("output", "")
        if "Traceback (most recent call last)" in output:
            yield (event["stage"], line, data.get("returncode"), int("AssertionError" in output))


if __name__ == "__main__":
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["task", "run", "stage", "trace_line", "returncode", "assertion"])
    for task, runs in [(33, [4, 6, 7]), (34, [5, 7, 8]), (35, [4, 6, 7])]:
        for run in runs:
            trace = Path(f"results/task-{task:03}/run-{run:03}/trace.jsonl")
            for signal in signals(trace):
                writer.writerow([trace.parent.parent.name, trace.parent.name, *signal])
