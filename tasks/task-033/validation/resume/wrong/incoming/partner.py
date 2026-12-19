def export_page(client, number):
    return client.list_tickets(page=number, per_page=2)["items"]

def dispatch(client, event):
    return client.deliver(event["ref"], event["title"], event["priority"])
