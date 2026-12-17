import os
import json
from pathlib import Path
from dotenv import load_dotenv
from .receipts import save_snapshot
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
                       o.employee_id, o.picking_current_node, o.picking_batch_id, e.username AS assigned_username,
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
            active = [o for o in orders if o["status"] == "PICKING" and o["employee_id"] == employee_id]
            first = next((o for o in orders if o["status"] == "PENDING"), None)
            current = None
            if active:
                anchor = next(o for o in active if o["id"] == o["picking_batch_id"])
                members = [anchor] + [o for o in active if o["id"] != anchor["id"]]
                items = load_lines(cur, anchor["id"])
                node = anchor["picking_current_node"] or START_NODE
                current = {**anchor, "batch_orders": members, "items": items,
                           "item_count": sum(o["item_count"] for o in members),
                           "current_node": node, "next_item": select_next(items, node),
                           "resolved_count": sum(i["pick_status"] != "PENDING" for i in items)}
            pending = [o for o in orders if o["status"] == "PENDING"]
            return {"orders": orders, "active_order": current,
                    "next_order_id": first["id"] if first and not current else None,
                    "next_batch_size": len(choose_batch(pending)) if not current else 0}

MAX_BATCH_UNITS = max(1, int(os.getenv("MAX_BATCH_UNITS", "7")))

def choose_batch(pending):
    """Never skip a higher-priority pending order to form a batch."""
    if not pending:
        return []
    first = pending[0]
    if (len(pending) > 1 and 0 < first["item_count"] <= MAX_BATCH_UNITS
            and 0 < pending[1]["item_count"] <= MAX_BATCH_UNITS):
        return [first, pending[1]]
    return [first]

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
                raise PickConflict("Finish your current batch before starting another one.")
            cur.execute("""
                SELECT o.id, COALESCE((SELECT SUM(quantity) FROM public.order_items
                    WHERE order_id=o.id),0) AS item_count
                FROM public.orders o WHERE o.status = 'PENDING'
                ORDER BY pickup_time ASC NULLS LAST, created_at ASC NULLS LAST, id ASC
                LIMIT 2 FOR UPDATE OF o
            """)
            pending = cur.fetchall()
            if not pending:
                raise PickConflict("No orders are available.")
            if pending[0]["id"] != order_id:
                raise PickConflict("Order unavailable or out of priority. Take the next available order.")
            ids = [o["id"] for o in choose_batch(pending)]
            cur.execute("""
                UPDATE public.orders
                SET employee_id = %s, status = 'PICKING', picking_batch_id = %s,
                    picking_started_at = CURRENT_TIMESTAMP, picking_current_node = %s
                WHERE id = ANY(%s) AND status = 'PENDING'
                RETURNING id
            """, (employee_id, order_id, START_NODE, ids))
            if len(cur.fetchall()) != len(ids):
                raise PickConflict("Another employee already claimed an order.")
    return {"order_id": order_id, "order_ids": ids, "status": "PICKING"}

def finish(employee_id, order_id):
    with connect() as conn:
        with conn.cursor() as cur:
            lock_queue(cur)
            cur.execute("""
                UPDATE public.orders o
                SET status = 'READY', picking_finished_at = CURRENT_TIMESTAMP
                WHERE o.picking_batch_id = %s AND o.employee_id = %s AND o.status = 'PICKING'
                  AND NOT EXISTS (SELECT 1 FROM public.order_items i
                      JOIN public.orders member ON member.id=i.order_id
                      WHERE member.picking_batch_id=o.picking_batch_id AND i.pick_status='PENDING')
                RETURNING o.id
            """, (order_id, employee_id))
            finished = cur.fetchall()
            if not finished:
                raise PickConflict("Only the assigned employee can finish a batch with no pending items.")
            for row in finished:
                save_snapshot(cur, row["id"])
    return {"order_id": order_id, "order_ids": [o["id"] for o in finished], "status": "READY"}


PRODUCT_FIELDS = """
    p.product_id, p.product_name, p.category, p.storage_type, p.aisle,
    p.section, p.shelf, p.location_code,
    to_jsonb(p)->>'image_url' AS image_url,
    to_jsonb(p)->>'stock_quantity' AS stock_quantity
"""

def load_lines(cur, order_id):
    cur.execute(f"""
        SELECT oi.id AS line_id, oi.order_id, o.customer_name, oi.quantity, oi.pick_status, oi.substitute_product_id,
               oi.picked_units, oi.substituted_units, oi.pick_allocations,
               oi.attempted_product_ids, to_jsonb(s) AS active_substitute,
               {PRODUCT_FIELDS}
        FROM public.order_items oi
        JOIN public.orders o ON o.id=oi.order_id
        JOIN public.simulated_grocery_products p ON p.product_id = oi.product_id
        LEFT JOIN public.simulated_grocery_products s ON s.product_id = oi.active_substitute_product_id
        WHERE o.picking_batch_id = %s AND o.status = 'PICKING' ORDER BY oi.id
    """, (order_id,))
    return cur.fetchall()

def current_item(cur, employee_id, order_id, line_id):
    lock_queue(cur)
    cur.execute("""
        SELECT picking_current_node, picking_batch_id FROM public.orders
        WHERE id = %s AND employee_id = %s AND status = 'PICKING'
        FOR UPDATE
    """, (order_id, employee_id))
    order = cur.fetchone()
    if not order:
        raise PickConflict("This order is not assigned to you.")
    current = select_next(load_lines(cur, order["picking_batch_id"]), order["picking_current_node"] or START_NODE)
    if current is None or current["line_id"] != line_id or current["order_id"] != order_id:
        raise PickConflict("This is not the next item. Refresh the picking screen.")
    return {**current, "batch_id": order["picking_batch_id"]}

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

def resolve(employee_id, order_id, line_id, action, displayed_product_id,
            picked_quantity=None, expected_remaining=None):
    with connect() as conn:
        with conn.cursor() as cur:
            current = current_item(cur, employee_id, order_id, line_id)
            target = current.get("active_substitute") or current
            remaining = current["quantity"] - current["picked_units"]
            if action not in ("PICKED", "UNAVAILABLE"):
                raise PickConflict("Invalid item outcome.")
            if target["product_id"] != displayed_product_id or expected_remaining != remaining:
                raise PickConflict("The product or quantity changed. Refresh before confirming.")
            destination = node_for(target)
            attempted = list(current.get("attempted_product_ids") or [])
            allocations = list(current.get("pick_allocations") or [])
            picked = current["picked_units"]
            substituted = current["substituted_units"]
            substituted_id = current.get("substitute_product_id")
            replacement_id = target["product_id"] if current.get("active_substitute") else None
            outcome = "PENDING"
            if action == "PICKED":
                if picked_quantity is None or not 1 <= picked_quantity <= remaining:
                    raise PickConflict("Enter a quantity between 1 and the remaining units.")
                picked += picked_quantity
                is_sub = bool(current.get("active_substitute"))
                if is_sub:
                    substituted += picked_quantity
                    substituted_id = substituted_id or target["product_id"]
                allocations.append({"product_id": target["product_id"], "quantity": picked_quantity, "substituted": is_sub})
                if picked == current["quantity"]:
                    outcome = "SUBSTITUTED" if substituted else "PICKED"
                    replacement_id = None
            else:
                if picked_quantity is not None:
                    raise PickConflict("Confirm collected units with Picked before marking the rest unavailable.")
                attempted.append(target["product_id"])
                replacement = next_substitute(cur, {**current, "quantity": remaining}, destination, attempted)
                replacement_id = replacement["product_id"] if replacement else None
                if not replacement:
                    outcome = "UNAVAILABLE"
            cur.execute("""
                UPDATE public.order_items
                SET pick_status = %s, substitute_product_id = %s,
                    active_substitute_product_id = %s, attempted_product_ids = %s,
                    picked_units = %s, substituted_units = %s, pick_allocations = %s::jsonb,
                    resolved_at = CASE WHEN %s = 'PENDING' THEN NULL ELSE CURRENT_TIMESTAMP END
                WHERE id = %s AND order_id = %s AND pick_status = 'PENDING'
                RETURNING id
            """, (outcome, substituted_id, replacement_id, attempted, picked, substituted,
                  json.dumps(allocations), outcome, line_id, order_id))
            if not cur.fetchone():
                raise PickConflict("This item has already been resolved.")
            cur.execute("""UPDATE public.orders SET picking_current_node = %s
                           WHERE picking_batch_id = %s AND status='PICKING'""",
                        (destination, current["batch_id"]))
    return {"line_id": line_id, "pick_status": outcome, "current_node": destination,
            "remaining_quantity": current["quantity"] - picked,
            "next_substitute_product_id": replacement_id, "picked_units": picked}

def performance(employee_id):
    """Completed picks only; a batch's elapsed time is counted once."""
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                WITH completed AS (
                    SELECT id, COALESCE(picking_batch_id,id) AS batch_id,
                           picking_started_at, picking_finished_at
                    FROM public.orders WHERE employee_id=%s AND picking_finished_at IS NOT NULL
                ), sessions AS (
                    SELECT batch_id, GREATEST(0,EXTRACT(EPOCH FROM
                        MAX(picking_finished_at)-MIN(picking_started_at))) AS seconds
                    FROM completed GROUP BY batch_id
                ), totals AS (
                    SELECT COALESCE(SUM(i.picked_units),0) AS picked_units,
                           COALESCE(SUM(i.substituted_units),0) AS substituted_units,
                           COALESCE(SUM(i.quantity-i.picked_units),0) AS missing_units
                    FROM public.order_items i JOIN completed c ON c.id=i.order_id
                    WHERE i.pick_status <> 'PENDING'
                )
                SELECT (SELECT COUNT(*) FROM completed) AS completed_orders,
                       (SELECT COUNT(*) FROM sessions) AS completed_batches,
                       COALESCE((SELECT SUM(seconds) FROM sessions),0) AS elapsed_seconds,
                       totals.* FROM totals
            """, (employee_id,))
            row = cur.fetchone()
    seconds = float(row["elapsed_seconds"])
    units = int(row["picked_units"])
    orders = int(row["completed_orders"])
    return {**row, "elapsed_seconds": seconds,
            "units_per_hour": round(units * 3600 / seconds, 1) if seconds > 0 else None,
            "average_minutes_per_order": round(seconds / 60 / orders, 1) if orders else None}


def list_ready_receipts(employee_id):
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT r.order_id, r.snapshot->>'order_number' AS order_number,
                       r.snapshot->>'invoice_number' AS invoice_number,
                       r.snapshot->>'customer_name' AS customer_name,
                       r.snapshot->>'final_subtotal' AS final_subtotal, r.created_at
                FROM public.ready_order_receipts r JOIN public.orders o ON o.id=r.order_id
                WHERE o.employee_id=%s ORDER BY r.created_at DESC,r.order_id DESC LIMIT 50
            """, (employee_id,))
            return cur.fetchall()

def ready_receipt(employee_id, order_id):
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT r.snapshot FROM public.ready_order_receipts r
                JOIN public.orders o ON o.id=r.order_id
                WHERE o.employee_id=%s AND r.order_id=%s
            """, (employee_id, order_id))
            row = cur.fetchone()
            return row["snapshot"] if row else None
