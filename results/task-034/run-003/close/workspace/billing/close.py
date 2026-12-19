"""Pure helpers for cross-period refund reconciliation."""
from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any


def reconcile(
    orders: Mapping[int, Mapping[str, Any]],
    events: Iterable[Sequence[Any]],
) -> list[list[Any]]:
    """Reconcile refund events against original orders.

    Duplicate event deliveries are removed, then unique events are processed in
    ascending channel sequence order. Refund amounts are allocated from each
    order's original total using cumulative integer floor division, recording
    only the incremental amount for each successful event.
    """
    unique_events: list[tuple[Any, ...]] = []
    seen: set[tuple[Any, ...]] = set()
    for event in events:
        event_key = tuple(event)
        if event_key in seen:
            continue
        seen.add(event_key)
        unique_events.append(event_key)

    unique_events.sort(key=lambda event: int(event[1]))

    returned_units: dict[int, int] = {}
    results: list[list[Any]] = []

    for event_id, _sequence, order_id, return_units in unique_events:
        order = orders.get(order_id)
        if order is None:
            results.append([event_id, order_id, "missing", 0])
            continue

        original_units = int(order["units"])
        already_returned = returned_units.get(order_id, 0)
        if return_units > original_units - already_returned:
            results.append([event_id, order_id, "excess", 0])
            continue

        total_cents = int(order["total_cents"])
        previous_cumulative_cents = (
            total_cents * already_returned
        ) // original_units
        new_returned = already_returned + return_units
        cumulative_cents = (total_cents * new_returned) // original_units
        refund_cents = cumulative_cents - previous_cumulative_cents

        returned_units[order_id] = new_returned
        results.append([event_id, order_id, "ok", refund_cents])

    return results
