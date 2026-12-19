"""Cross-period refund reconciliation."""
from __future__ import annotations


def _normalized_events(events: list) -> list[tuple]:
    """Deduplicate repeated event deliveries and sort by channel sequence."""
    unique_events: dict[str, tuple] = {}
    for event in events:
        event_id, seq, order_id, units = event
        if event_id not in unique_events:
            unique_events[event_id] = (event_id, seq, order_id, units)
    return sorted(unique_events.values(), key=lambda item: item[1])


def reconcile(orders: dict[int, dict], events: list) -> list[list]:
    """Allocate refunds for deduplicated, sequence-ordered return events.

    ``orders`` maps integer order IDs to dicts containing at least
    ``tenant_id``, ``units``, and ``total_cents``.  ``events`` contains
    ``[event_id, channel_seq, order_id, returned_units]`` entries.

    Refunds are apportioned from each order's original tax-inclusive total
    without recalculating discounts or taxes.  For an order, the cumulative
    refund after a successful return is::

        (original_total_cents * cumulative_returned_units) // original_units

    Only the incremental amount for the current event is recorded.
    """
    ordered_events = _normalized_events(events)

    remaining_units = {
        order_id: int(order["units"]) for order_id, order in orders.items()
    }
    returned_units = {order_id: 0 for order_id in orders}
    refunded_cents = {order_id: 0 for order_id in orders}

    results: list[list] = []
    for event_id, _seq, order_id, requested_units in ordered_events:
        if order_id not in orders:
            results.append([event_id, order_id, "missing", 0])
            continue

        if remaining_units[order_id] <= 0 or requested_units > remaining_units[order_id]:
            results.append([event_id, order_id, "excess", 0])
            continue

        original_units = int(orders[order_id]["units"])
        original_total = int(orders[order_id]["total_cents"])
        new_returned_units = returned_units[order_id] + requested_units
        cumulative_refund = (original_total * new_returned_units) // original_units
        incremental_refund = cumulative_refund - refunded_cents[order_id]

        returned_units[order_id] = new_returned_units
        refunded_cents[order_id] = cumulative_refund
        remaining_units[order_id] -= requested_units
        results.append([event_id, order_id, "ok", incremental_refund])

    return results
