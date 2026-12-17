"""Stable public references. They are identifiers, never authentication tokens."""

def order_number(order_id: int) -> str:
    return f"SP-{order_id:06d}"

def invoice_number(order_id: int) -> str:
    return f"INV-{order_id:06d}"
