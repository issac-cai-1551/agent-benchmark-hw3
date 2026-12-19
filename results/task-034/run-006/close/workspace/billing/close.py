"""Cross-period refund reconciliation utilities."""
from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any


def reconcile(
    orders: Mapping[int, Mapping[str, Any]],
    events: Iterable[Sequence[Any]],
) -> list[list[Any]]:
    """Reconcile refund events against archived orders.

    Events are deduplicated by event id, ordered by channel sequence, and
    processed against per-order remaining quantities.  Refund cents are
    allocated from each order's original total cents using the cumulative
    successful returned units and recorded incrementally.
    """
    # Duplicate deliveries are exact copies of the same event id; retain one.
    deduped: dict[str, tuple[Any, int, int]] = {}
    for event in events:
        event_id, seq, order_id, units = event
        if event_id not in deduped:
            deduped[event_id] = (seq, order_id, units)

    ordered_events = sorted(
        (
            (event_id, seq, order_id, units)
            for event_id, (seq, order_id, units) in deduped.items()
        ),
        key=lambda item: (item[1], item[0]),
    )

    returned_units: dict[int, int] = {}
    refunded_cents: dict[int, int] = {}
    results: list[list[Any]] = []

    for event_id, _seq, order_id, units in ordered_events:
        order = orders.get(order_id)
        if order is None:
            results.append([event_id, order_id, "missing", 0])
            continue

        original_units = int(order["units"])
        previously_returned = returned_units.get(order_id, 0)
        remaining_units = original_units - previously_returned
        if units > remaining_units:
            results.append([event_id, order_id, "excess", 0])
            continue

        cumulative_units = previously_returned + units
        cumulative_cents = (
            int(order["total_cents"]) * cumulative_units // original_units
        )
        incremental_cents = cumulative_cents - refunded_cents.get(order_id, 0)

        returned_units[order_id] = cumulative_units
        refunded_cents[order_id] = cumulative_cents
        results.append([event_id, order_id, "ok", incremental_cents])

    return results
