import os
from pathlib import Path
from dotenv import load_dotenv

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
                       o.employee_id, e.username AS assigned_username,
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
                cur.execute("""
                    SELECT oi.id AS line_id, oi.product_id, p.product_name,
                           p.aisle, p.storage_type, p.location_code, oi.quantity
                    FROM public.order_items oi
                    JOIN public.simulated_grocery_products p ON p.product_id = oi.product_id
                    WHERE oi.order_id = %s ORDER BY oi.id
                """, (current["id"],))
                current = {**current, "items": cur.fetchall()}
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
                    picking_started_at = CURRENT_TIMESTAMP
                WHERE id = %s AND status = 'PENDING'
                RETURNING id
            """, (employee_id, order_id))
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
                RETURNING id
            """, (order_id, employee_id))
            if not cur.fetchone():
                raise PickConflict("Only the assigned employee can finish this order.")
    return {"order_id": order_id, "status": "READY"}
