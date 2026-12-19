"""Pure reconciliation helpers for cross-period refund closing."""
from __future__ import annotations


def reconcile(orders: dict[int, dict], events: list[list]) -> list[list]:
    """Reconcile deduplicated refund events against archived orders.

    Events are [event_id, sequence, order_id, return_units]. Duplicate event
    deliveries are identical and are collapsed by event_id before processing
    in ascending sequence order. Refund cents are allocated cumulatively from
    each order's original total_cents using floor division, recording only the
    increment for each successful event.
    """
    deduped: dict[str, tuple] = {}
    for event in events:
        event_id = event[0]
        if event_id not in deduped:
            deduped[event_id] = tuple(event)

    ordered_events = sorted(deduped.values(), key=lambda event: event[1])

    remaining_units: dict[int, int] = {}
    refunded_units: dict[int, int] = {}
    refunded_cents: dict[int, int] = {}
    results: list[list] = []

    for event_id, _sequence, order_id, units in ordered_events:
        if order_id not in orders:
            results.append([event_id, order_id, "missing", 0])
            continue

        if order_id not in remaining_units:
            remaining_units[order_id] = orders[order_id]["units"]
            refunded_units[order_id] = 0
            refunded_cents[order_id] = 0

        if units > remaining_units[order_id]:
            results.append([event_id, order_id, "excess", 0])
            continue

        original_units = orders[order_id]["units"]
        original_total_cents = orders[order_id]["total_cents"]
        new_refunded_units = refunded_units[order_id] + units
        cumulative_refund_cents = (
            original_total_cents * new_refunded_units
        ) // original_units
        current_refund_cents = cumulative_refund_cents - refunded_cents[order_id]

        remaining_units[order_id] -= units
        refunded_units[order_id] = new_refunded_units
        refunded_cents[order_id] = cumulative_refund_cents
        results.append([event_id, order_id, "ok", current_refund_cents])

    return results
