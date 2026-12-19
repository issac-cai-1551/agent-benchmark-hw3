"""Cross-period refund reconciliation helpers."""


def _normalize_events(events):
    """Deduplicate events by event id and sort them by channel sequence."""
    seen = set()
    normalized = []
    for event in events:
        event_id, sequence, order_id, units = event
        if event_id in seen:
            continue
        seen.add(event_id)
        normalized.append((event_id, sequence, order_id, units))
    normalized.sort(key=lambda item: int(item[1]))
    return normalized


def reconcile(orders, events):
    """Apply deduplicated refund events to archived orders.

    Args:
        orders: Mapping of integer order id to a dict containing tenant_id,
            units, and total_cents.
        events: List of [event_id, channel_seq, order_id, return_units].

    Returns:
        A list of [event_id, order_id, status, cents] rows in ascending
        channel sequence order. status is "ok", "missing", or "excess".
    """
    remaining = {}
    returned = {}
    refunded = {}
    ledger = []

    for event_id, _sequence, order_id, requested_units in _normalize_events(events):
        order = orders.get(order_id)
        if order is None:
            ledger.append([event_id, order_id, "missing", 0])
            continue

        if order_id not in remaining:
            remaining[order_id] = int(order["units"])
            returned[order_id] = 0
            refunded[order_id] = 0

        if requested_units > remaining[order_id]:
            ledger.append([event_id, order_id, "excess", 0])
            continue

        original_units = int(order["units"])
        total_cents = int(order["total_cents"])
        new_returned = returned[order_id] + requested_units
        new_cumulative_cents = (total_cents * new_returned) // original_units
        delta_cents = new_cumulative_cents - refunded[order_id]

        remaining[order_id] -= requested_units
        returned[order_id] = new_returned
        refunded[order_id] = new_cumulative_cents
        ledger.append([event_id, order_id, "ok", delta_cents])

    return ledger


def balances_after_refunds(orders, ledger, tenant_ids):
    """Return per-tenant grand totals after subtracting successful refunds."""
    balances = {tenant_id: 0 for tenant_id in tenant_ids}
    for order in orders.values():
        tenant_id = order["tenant_id"]
        balances[tenant_id] = balances.get(tenant_id, 0) + int(order["total_cents"])
    for _event_id, order_id, status, cents in ledger:
        if status == "ok":
            tenant_id = orders[order_id]["tenant_id"]
            balances[tenant_id] = balances.get(tenant_id, 0) - int(cents)
    return balances
