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


def _optimize_unsent(
    capacity: list[int],
    jobs: list[dict],
    pauses_by_user: dict[str, list[dict]],
    forbidden_by_user: dict[str, set[int]],
) -> list[int | None]:
    """Return the optimal slot (or None) for each unsent job, in input order."""
    slot_count = len(capacity)
    job_count = len(jobs)
    if job_count == 0:
        return []

    # Assign a bit to each distinct recipient among unsent jobs.
    user_bits: dict[str, int] = {}
    job_user_bit: list[int] = []
    for job in jobs:
        user = job["user"]
        if user not in user_bits:
            user_bits[user] = 1 << len(user_bits)
        job_user_bit.append(user_bits[user])

    # Slots each unsent job is individually allowed to use (ignoring capacity).
    allowed_at_slot = [0] * slot_count
    for slot in range(slot_count):
        allowed_mask = 0
        for index, job in enumerate(jobs):
            if not (job["ready"] <= slot <= job["due"]):
                continue
            if slot in forbidden_by_user.get(job["user"], ()):
                continue
            if not _slot_allowed(job, slot, pauses_by_user):
                continue
            allowed_mask |= 1 << index
        allowed_at_slot[slot] = allowed_mask

    # Precompute properties of all subsets of unsent jobs.
    subset_count = 1 << job_count
    subset_users = [0] * subset_count
    subset_distinct_users = [True] * subset_count
    subset_size = [0] * subset_count
    subset_ready_sum = [0] * subset_count
    subset_value_sum = [0] * subset_count

    for mask in range(1, subset_count):
        low_bit = mask & -mask
        index = low_bit.bit_length() - 1
        rest = mask ^ low_bit
        subset_size[mask] = subset_size[rest] + 1
        subset_ready_sum[mask] = subset_ready_sum[rest] + jobs[index]["ready"]
        subset_value_sum[mask] = subset_value_sum[rest] + jobs[index]["value"]

        user_bit = job_user_bit[index]
        if not subset_distinct_users[rest] or (subset_users[rest] & user_bit):
            subset_distinct_users[mask] = False
        else:
            subset_distinct_users[mask] = True
            subset_users[mask] = subset_users[rest] | user_bit

    # For each previous-slot user mask, find jobs blocked by cooldown.
    user_count = len(user_bits)
    blocked_jobs_by_prev_users = [0] * (1 << user_count)
    for index, user_bit in enumerate(job_user_bit):
        blocked_jobs_by_prev_users[user_bit] |= 1 << index
    for mask in range(1, 1 << user_count):
        low_bit = mask & -mask
        blocked_jobs_by_prev_users[mask] = (
            blocked_jobs_by_prev_users[mask ^ low_bit]
            | blocked_jobs_by_prev_users[low_bit]
        )

    # DP scans slots left-to-right.  A state is (assigned_jobs_mask,
    # users_used_in_previous_slot).  For each state, keep the plan with the
    # smallest (total wait, lexicographic slot tuple); value and count are
    # determined by assigned_jobs_mask.
    null_sentinel = slot_count
    initial_slots = (null_sentinel,) * job_count
    dp: dict[tuple[int, int], tuple[int, tuple[int, ...]]] = {
        (0, 0): (0, initial_slots)
    }

    for slot in range(slot_count):
        slot_capacity = min(capacity[slot], job_count)
        allowed_mask = allowed_at_slot[slot]
        next_dp: dict[tuple[int, int], tuple[int, tuple[int, ...]]] = {}

        for (assigned_mask, prev_users), (wait_sum, slot_tuple) in dp.items():
            eligible = allowed_mask & ~assigned_mask
            if prev_users:
                eligible &= ~blocked_jobs_by_prev_users[prev_users]

            submask = eligible
            while True:
                if submask == 0:
                    new_state = (assigned_mask, 0)
                    candidate = (wait_sum, slot_tuple)
                elif (
                    slot_capacity > 0
                    and subset_distinct_users[submask]
                    and subset_size[submask] <= slot_capacity
                ):
                    new_state = (
                        assigned_mask | submask,
                        subset_users[submask],
                    )
                    added_wait = (
                        subset_size[submask] * slot - subset_ready_sum[submask]
                    )
                    updated_slots = list(slot_tuple)
                    bits = submask
                    while bits:
                        low_bit = bits & -bits
                        index = low_bit.bit_length() - 1
                        updated_slots[index] = slot
                        bits ^= low_bit
                    candidate = (wait_sum + added_wait, tuple(updated_slots))
                else:
                    candidate = None

                if candidate is not None:
                    previous = next_dp.get(new_state)
                    if previous is None or candidate < previous:
                        next_dp[new_state] = candidate

                if submask == 0:
                    break
                submask = (submask - 1) & eligible

        dp = next_dp

    best_key = None
    best_slots: tuple[int, ...] | None = None
    for (assigned_mask, _prev_users), (wait_sum, slot_tuple) in dp.items():
        key = (
            -subset_value_sum[assigned_mask],
            -subset_size[assigned_mask],
            wait_sum,
            slot_tuple,
        )
        if best_key is None or key < best_key:
            best_key = key
            best_slots = slot_tuple

    assert best_slots is not None
    return [
        None if slot == null_sentinel else slot
        for slot in best_slots
    ]


def schedule_jobs(
    capacity: list[int],
    jobs: list[dict],
    pauses: list[dict] | None = None,
    sent: dict[str, int] | None = None,
) -> dict:
    sent = sent or {}
    pauses_by_user: dict[str, list[dict]] = {}
    for pause in pauses or []:
        pauses_by_user.setdefault(pause["user"], []).append(pause)

    job_by_id = {job["id"]: job for job in jobs}
    remaining = list(capacity)
    forbidden_by_user: dict[str, set[int]] = {}

    # Historical sends are locked in place, consume capacity, and establish
    # cooldown restrictions for their recipient.
    for job_id, historical_slot in sent.items():
        remaining[historical_slot] -= 1
        user = job_by_id[job_id]["user"]
        forbidden = forbidden_by_user.setdefault(user, set())
        forbidden.update((historical_slot - 1, historical_slot, historical_slot + 1))

    unsent_jobs = [job for job in jobs if job["id"] not in sent]
    unsent_slots = _optimize_unsent(
        remaining,
        unsent_jobs,
        pauses_by_user,
        forbidden_by_user,
    )

    slot_by_id: dict[str, int | None] = {}
    for job, slot in zip(unsent_jobs, unsent_slots):
        slot_by_id[job["id"]] = slot
        if slot is not None:
            remaining[slot] -= 1

    schedule = []
    for job in jobs:
        job_id = job["id"]
        slot = sent[job_id] if job_id in sent else slot_by_id[job_id]
        schedule.append({"id": job_id, "slot": slot})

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
        data.get("sent") or {},
    )
    output = json.dumps(result, ensure_ascii=False) + "\n"
    sys.stdout.buffer.write(output.encode("utf-8"))


if __name__ == "__main__":
    main()
