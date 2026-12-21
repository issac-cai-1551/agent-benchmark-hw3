import argparse
import json
import sys
from pathlib import Path


def schedule_jobs(capacity: list[int], jobs: list[dict]) -> dict:
    remaining = list(capacity)
    schedule = []

    for job in jobs:
        assigned_slot = None
        for slot in range(job["ready"], job["due"] + 1):
            if remaining[slot] > 0:
                remaining[slot] -= 1
                assigned_slot = slot
                break
        schedule.append({"id": job["id"], "slot": assigned_slot})

    return {"schedule": schedule, "remaining": remaining}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    args = parser.parse_args()

    with args.input.open("r", encoding="utf-8") as input_file:
        data = json.load(input_file)

    result = schedule_jobs(data["capacity"], data["jobs"])
    output = json.dumps(result, ensure_ascii=False) + "\n"
    sys.stdout.buffer.write(output.encode("utf-8"))


if __name__ == "__main__":
    main()
