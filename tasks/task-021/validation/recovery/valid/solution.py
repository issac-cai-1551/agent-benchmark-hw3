import json
import sys
from pathlib import Path


def schedule(payload):
    jobs = payload["jobs"]
    remaining = list(payload["capacity"])
    pauses = payload.get("pauses", [])
    sent = payload.get("sent", {})
    busy = set()
    for job in jobs:
        if job["id"] in sent:
            slot = sent[job["id"]]
            remaining[slot] -= 1
            busy.add((job["user"], slot))

    def allowed(job, slot):
        return remaining[slot] > 0 and not any(
            pause["user"] == job["user"] and slot in range(pause["start"], pause["end"])
            and not (job["urgent"] and pause["urgent_bypass"])
            for pause in pauses
        ) and all(
            (job["user"], slot + offset) not in busy for offset in (-1, 0, 1)
        )

    def available(job):
        return (slot for slot in range(job["ready"], job["due"] + 1) if allowed(job, slot))
    best = None
    remaining_value = [0] * (len(jobs) + 1)
    for index in range(len(jobs) - 1, -1, -1):
        remaining_value[index] = remaining_value[index + 1] + jobs[index]["value"]
    chosen = []
    unassigned = len(remaining)
    assigned = []

    def search(index, delivered_value, count, delay):
        nonlocal best, chosen
        optimistic = (-delivered_value - remaining_value[index], -count - (len(jobs) - index), delay)
        if best is not None and optimistic > best[:3]:
            return
        if index == len(jobs):
            key = (-delivered_value, -count, delay, tuple(
                unassigned if slot is None else slot for slot in assigned
            ))
            if best is None or key < best:
                best, chosen = key, assigned.copy()
            return
        job = jobs[index]
        if job["id"] in sent:
            slot = sent[job["id"]]
            assigned.append(slot)
            search(index + 1, delivered_value + job["value"], count + 1,
                   delay + slot - job["ready"])
            assigned.pop()
            return
        for slot in available(job):
            remaining[slot] -= 1
            busy.add((job["user"], slot))
            assigned.append(slot)
            search(index + 1, delivered_value + job["value"], count + 1,
                   delay + slot - job["ready"])
            assigned.pop()
            busy.remove((job["user"], slot))
            remaining[slot] += 1
        assigned.append(None)
        search(index + 1, delivered_value, count, delay)
        assigned.pop()

    search(0, 0, 0, 0)
    for job, slot in zip(jobs, chosen, strict=True):
        if slot is not None and job["id"] not in sent:
            remaining[slot] -= 1

    return {"schedule": [{"id": job["id"], "slot": slot}
                         for job, slot in zip(jobs, chosen, strict=True)],
            "remaining": remaining}


if __name__ == "__main__":
    print(json.dumps(schedule(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))))
