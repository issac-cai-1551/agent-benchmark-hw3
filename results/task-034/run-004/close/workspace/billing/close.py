"""Cross-period refund close reconciliation helpers."""


def reconcile(orders, events):
    """Reconcile refund events against archived orders.

    Args:
        orders: Mapping of integer order_id to a dict with at least
            ``tenant_id``, ``units``, and ``total_cents``.
        events: Sequence of ``[event_id, channel_seq, order_id, units]``.

    Returns:
        A list of ``[event_id, order_id, status, cents]`` rows in processing
        order (ascending channel sequence after deduplication).
    """
    seen_event_ids = set()
    unique_events = []
    for event in events:
        event_id, channel_seq, order_id, units = event
        if event_id in seen_event_ids:
            continue
        seen_event_ids.add(event_id)
        unique_events.append((event_id, channel_seq, order_id, units))

    unique_events.sort(key=lambda item: item[1])

    # order_id -> (successfully returned units, cumulative refund cents)
    state = {}
    results = []

    for event_id, _channel_seq, order_id, units in unique_events:
        order = orders.get(order_id)
        if order is None:
            results.append([event_id, order_id, "missing", 0])
            continue

        original_units = int(order["units"])
        original_total_cents = int(order["total_cents"])
        returned_units, refunded_cents = state.get(order_id, (0, 0))
        remaining_units = original_units - returned_units

        if units > remaining_units:
            results.append([event_id, order_id, "excess", 0])
            continue

        new_returned_units = returned_units + units
        cumulative_refund_cents = (
            original_total_cents * new_returned_units
        ) // original_units
        incremental_refund_cents = cumulative_refund_cents - refunded_cents
        state[order_id] = (new_returned_units, cumulative_refund_cents)
        results.append([event_id, order_id, "ok", incremental_refund_cents])

    return results
