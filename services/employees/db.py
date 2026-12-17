import os
from pathlib import Path
from dotenv import load_dotenv
from .routing import START_NODE, node_for, select_next, rank_substitutes

load_dotenv(Path(__file__).resolve().parents[2] / ".env")
load_dotenv(Path(__file__).resolve().parent / ".env")

def connect():
    import psycopg
    from psycopg.rows import dict_row
    url = os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not configured")
    return psycopg.connect(url, connect_timeout=8, row_factory=dict_row)

def find_employee(username):
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, username, password FROM public.employee WHERE username = %s", (username,))
            return cur.fetchone()

# The same transaction-level advisory lock is used by claim and finish.
# This serializes the priority decision; a second employee cannot race a pick.
QUEUE_LOCK = 73122104

class PickConflict(Exception):
    pass

def lock_queue(cur):
    cur.execute("SELECT pg_advisory_xact_lock(%s)", (QUEUE_LOCK,))

def queue(employee_id):
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT o.id, o.customer_name, o.status, o.pickup_time, o.created_at,
                       o.employee_id, o.picking_current_node, e.username AS assigned_username,
                       COALESCE(items.units, 0) AS item_count
                FROM public.orders o
                LEFT JOIN public.employee e ON e.id = o.employee_id
                LEFT JOIN LATERAL (
                    SELECT SUM(quantity) AS units
                    FROM public.order_items WHERE order_id = o.id
                ) items ON TRUE
                WHERE o.status IN ('PENDING', 'PICKING')
                ORDER BY o.pickup_time ASC NULLS LAST, o.created_at ASC NULLS LAST, o.id ASC
            """)
            orders = cur.fetchall()
            current = next((o for o in orders if o["status"] == "PICKING" and o["employee_id"] == employee_id), None)
            first = next((o for o in orders if o["status"] == "PENDING"), None)
            # Active order items are visible only to the assigned employee.
            if current:
                items = load_lines(cur, current["id"])
                node = current["picking_current_node"] or START_NODE
                current = {**current, "items": items, "current_node": node,
                           "next_item": select_next(items, node),
                           "resolved_count": sum(i["pick_status"] != "PENDING" for i in items)}
            return {"orders": orders, "active_order": current,
                    "next_order_id": first["id"] if first and not current else None}

def claim(employee_id, order_id):
    with connect() as conn:
        with conn.cursor() as cur:
            lock_queue(cur)
            cur.execute("""
                SELECT id FROM public.orders
                WHERE employee_id = %s AND status = 'PICKING'
                LIMIT 1 FOR UPDATE
            """, (employee_id,))
            if cur.fetchone():
                raise PickConflict("Finish your current order before starting another one.")
            cur.execute("""
                SELECT id FROM public.orders
                WHERE status = 'PENDING'
                ORDER BY pickup_time ASC NULLS LAST, created_at ASC NULLS LAST, id ASC
                LIMIT 1 FOR UPDATE
            """)
            first = cur.fetchone()
            if first is None:
                raise PickConflict("No orders are available.")
            if first["id"] != order_id:
                raise PickConflict("Order unavailable or out of priority. Take the next available order.")
            cur.execute("""
                UPDATE public.orders
                SET employee_id = %s, status = 'PICKING',
                    picking_started_at = CURRENT_TIMESTAMP, picking_current_node = %s
                WHERE id = %s AND status = 'PENDING'
                RETURNING id
            """, (employee_id, START_NODE, order_id))
            if not cur.fetchone():
                raise PickConflict("Another employee already claimed this order.")
    return {"order_id": order_id, "status": "PICKING"}

def finish(employee_id, order_id):
    with connect() as conn:
        with conn.cursor() as cur:
            lock_queue(cur)
            cur.execute("""
                UPDATE public.orders
                SET status = 'READY', picking_finished_at = CURRENT_TIMESTAMP
                WHERE id = %s AND employee_id = %s AND status = 'PICKING'
                  AND NOT EXISTS (SELECT 1 FROM public.order_items
                                  WHERE order_id = orders.id AND pick_status = 'PENDING')
                RETURNING id
            """, (order_id, employee_id))
            if not cur.fetchone():
                raise PickConflict("Only the assigned employee can finish an order with no pending items.")
    return {"order_id": order_id, "status": "READY"}


PRODUCT_FIELDS = """
    p.product_id, p.product_name, p.category, p.storage_type, p.aisle,
    p.section, p.shelf, p.location_code,
    to_jsonb(p)->>'image_url' AS image_url,
    to_jsonb(p)->>'stock_quantity' AS stock_quantity
"""

def load_lines(cur, order_id):
    cur.execute(f"""
        SELECT oi.id AS line_id, oi.quantity, oi.pick_status, oi.substitute_product_id,
               oi.attempted_product_ids, to_jsonb(s) AS active_substitute,
               {PRODUCT_FIELDS}
        FROM public.order_items oi
        JOIN public.simulated_grocery_products p ON p.product_id = oi.product_id
        LEFT JOIN public.simulated_grocery_products s ON s.product_id = oi.active_substitute_product_id
        WHERE oi.order_id = %s ORDER BY oi.id
    """, (order_id,))
    return cur.fetchall()

def current_item(cur, employee_id, order_id, line_id):
    lock_queue(cur)
    cur.execute("""
        SELECT picking_current_node FROM public.orders
        WHERE id = %s AND employee_id = %s AND status = 'PICKING'
        FOR UPDATE
    """, (order_id, employee_id))
    order = cur.fetchone()
    if not order:
        raise PickConflict("This order is not assigned to you.")
    current = select_next(load_lines(cur, order_id), order["picking_current_node"] or START_NODE)
    if current is None or current["line_id"] != line_id:
        raise PickConflict("This is not the next item. Refresh the picking screen.")
    return current

MAX_SUBSTITUTES = 3

def next_substitute(cur, current, destination, attempted):
    # The original is counted as one attempted product, not a substitute.
    if len(attempted) > MAX_SUBSTITUTES:
        return None
    cur.execute(f"""
        SELECT {PRODUCT_FIELDS}
        FROM public.simulated_grocery_products p
        WHERE p.category = %s AND p.storage_type = %s AND p.product_id <> %s
    """, (current["category"], current["storage_type"], current["product_id"]))
    ranked = rank_substitutes(current, cur.fetchall(), limit=1,
                              current_node=destination, excluded_ids=attempted)
    return ranked[0] if ranked else None

def resolve(employee_id, order_id, line_id, action, displayed_product_id):
    with connect() as conn:
        with conn.cursor() as cur:
            current = current_item(cur, employee_id, order_id, line_id)
            target = current.get("active_substitute") or current
            if action not in ("PICKED", "UNAVAILABLE"):
                raise PickConflict("Invalid item outcome.")
            if target["product_id"] != displayed_product_id:
                raise PickConflict("The displayed product changed. Refresh before confirming.")
            destination = node_for(target)
            attempted = list(current.get("attempted_product_ids") or [])
            replacement = None
            substituted_id = None
            if action == "UNAVAILABLE":
                attempted.append(target["product_id"])
                replacement = next_substitute(cur, current, destination, attempted)
                outcome = "PENDING" if replacement else "UNAVAILABLE"
            elif current.get("active_substitute"):
                outcome = "SUBSTITUTED"
                substituted_id = target["product_id"]
            else:
                outcome = "PICKED"

            # A failed product is remembered, even when the employee reloads.
            # Only the server may assign the next substitute.
            cur.execute("""
                UPDATE public.order_items
                SET pick_status = %s, substitute_product_id = %s,
                    active_substitute_product_id = %s, attempted_product_ids = %s,
                    resolved_at = CASE WHEN %s = 'PENDING' THEN NULL ELSE CURRENT_TIMESTAMP END
                WHERE id = %s AND order_id = %s AND pick_status = 'PENDING'
                RETURNING id
            """, (outcome, substituted_id, replacement["product_id"] if replacement else None,
                  attempted, outcome, line_id, order_id))
            if not cur.fetchone():
                raise PickConflict("This item has already been resolved.")
            cur.execute("UPDATE public.orders SET picking_current_node = %s WHERE id = %s",
                        (destination, order_id))
    return {"line_id": line_id, "pick_status": outcome, "current_node": destination,
            "next_substitute_product_id": replacement["product_id"] if replacement else None}
