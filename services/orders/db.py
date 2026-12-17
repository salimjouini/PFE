import os
from pathlib import Path
from decimal import Decimal
from dotenv import load_dotenv
from services.products.catalogue import parse_price, demo_price, parse_stock
from .models import OrderCreate, OrderReceipt

# Shared root .env is preferred; optional service-local .env is a fallback.
load_dotenv(Path(__file__).resolve().parents[2] / ".env")
load_dotenv(Path(__file__).resolve().parent / ".env")

class OrderRejected(Exception):
    """Safe, customer-facing validation failure."""

def connect():
    import psycopg
    from psycopg.rows import dict_row
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise RuntimeError("DATABASE_URL is not configured")
    return psycopg.connect(database_url, connect_timeout=8, row_factory=dict_row)

def create_order(data: OrderCreate) -> OrderReceipt:
    """All writes commit together; errors roll back the entire order."""
    ids = sorted(item.product_id for item in data.items)
    with connect() as conn:
        with conn.cursor() as cur:
            # Lock rows in a consistent order to avoid conflicting stock updates.
            cur.execute("""
                SELECT p.product_id, to_jsonb(p)->>'price' AS price,
                       to_jsonb(p)->>'stock_quantity' AS stock_quantity
                FROM public.simulated_grocery_products p
                WHERE p.product_id = ANY(%s)
                ORDER BY p.product_id
                FOR UPDATE
                """, (ids,))
            products = {row["product_id"]: row for row in cur.fetchall()}
            lines = []
            subtotal = Decimal("0.00")
            for item in data.items:
                row = products.get(item.product_id)
                if row is None:
                    raise OrderRejected(f"Product {item.product_id} is no longer available.")
                unit_price = parse_price(row["price"])
                if unit_price is None:
                    unit_price = demo_price(item.product_id)
                stock = parse_stock(row["stock_quantity"])
                if row["stock_quantity"] is not None and stock is None:
                    raise OrderRejected(f"Stock for product {item.product_id} is unavailable.")
                if stock is not None and item.quantity > stock:
                    raise OrderRejected(f"Not enough stock for product {item.product_id}.")
                lines.append((item.product_id, item.quantity, unit_price, stock))
                subtotal += unit_price * item.quantity

            # For legacy schema, omit pickup_time when absent.
            if data.pickup_time is None:
                cur.execute("""
                    INSERT INTO public.orders (customer_name, customer_email, status)
                    VALUES (%s, %s, 'PENDING') RETURNING id
                    """, (data.customer.name, data.customer.email))
            else:
                cur.execute("""
                    INSERT INTO public.orders (customer_name, customer_email, status, pickup_time)
                    VALUES (%s, %s, 'PENDING', %s) RETURNING id
                    """, (data.customer.name, data.customer.email, data.pickup_time))
            order_id = cur.fetchone()["id"]
            for product_id, quantity, unit_price, stock in lines:
                cur.execute("""
                    INSERT INTO public.order_items (order_id, product_id, quantity, unit_price)
                    VALUES (%s, %s, %s, %s)
                    """, (order_id, product_id, quantity, unit_price))
                # Only reserve stock when an actual stock_quantity is present.
                if stock is not None:
                    cur.execute("""
                        UPDATE public.simulated_grocery_products
                        SET stock_quantity = stock_quantity - %s
                        WHERE product_id = %s
                        """, (quantity, product_id))
            receipt = OrderReceipt(order_id=order_id, status="PENDING",
                                   subtotal=float(subtotal),
                                   item_count=sum(q for _,q,_,_ in lines),
                                   pickup_time=data.pickup_time)
    # Returning only after exiting the connection context guarantees commit first.
    return receipt
