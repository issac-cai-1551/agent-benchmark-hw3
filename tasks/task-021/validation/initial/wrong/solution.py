import json
import sys
from pathlib import Path


def schedule(payload):
    jobs = payload["jobs"]
    remaining = list(payload["capacity"])
    pauses = payload.get("pauses", [])[:0]
    sent = {}
    busy = set()
    for job in jobs:
        if job["id"] in sent:
            slot = sent[job["id"]]
            remaining[slot] -= 1
            busy.add((job["user"], slot))

    def allowed(job, slot):
        return remaining[slot] > 0 and not any(
            pause["user"] == job["user"] and pause["start"] <= slot < pause["end"]
            and not (job["urgent"] and pause["urgent_bypass"])
            for pause in pauses
        )

    def available(job):
        return (slot for slot in range(job["ready"], job["due"] + 1) if allowed(job, slot))

    chosen = []
    for job in jobs:
        slot = next(reversed(list(available(job))), None)
        if slot is not None:
            remaining[slot] -= 1
        chosen.append(slot)

    return {"schedule": [{"id": job["id"], "slot": slot}
                         for job, slot in zip(jobs, chosen, strict=True)],
            "remaining": remaining}


if __name__ == "__main__":
    print(json.dumps(schedule(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))))
