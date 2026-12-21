import argparse
import json
import sys
from pathlib import Path


def _slot_allowed(job: dict, slot: int, pauses_by_user: dict[str, list[dict]]) -> bool:
    covering_pauses = [
        pause
        for pause in pauses_by_user.get(job["user"], ())
        if pause["start"] <= slot < pause["end"]
    ]

    if not covering_pauses:
        return True
    if not job["urgent"]:
        return False
    return all(pause["urgent_bypass"] for pause in covering_pauses)


def schedule_jobs(
    capacity: list[int],
    jobs: list[dict],
    pauses: list[dict] | None = None,
) -> dict:
    remaining = list(capacity)
    schedule = []

    pauses_by_user: dict[str, list[dict]] = {}
    for pause in pauses or []:
        pauses_by_user.setdefault(pause["user"], []).append(pause)

    for job in jobs:
        assigned_slot = None
        for slot in range(job["ready"], job["due"] + 1):
            if remaining[slot] <= 0:
                continue
            if not _slot_allowed(job, slot, pauses_by_user):
                continue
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

    result = schedule_jobs(
        data["capacity"],
        data["jobs"],
        data.get("pauses") or [],
    )
    output = json.dumps(result, ensure_ascii=False) + "\n"
    sys.stdout.buffer.write(output.encode("utf-8"))


if __name__ == "__main__":
    main()
