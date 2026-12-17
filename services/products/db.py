import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")
load_dotenv(Path(__file__).resolve().parent / ".env")

# JSON field extraction lets the existing table work without a price, stock,
# or image_url migration. These fields are included if added to Neon later.
PRODUCT_COLUMNS = """
    p.product_id, p.product_name, p.category,
    p.storage_type, p.aisle,
    to_jsonb(p)->>'price' AS price,
    to_jsonb(p)->>'image_url' AS image_url,
    to_jsonb(p)->>'stock_quantity' AS stock_quantity,
    to_jsonb(p)->>'description' AS description
"""

def fetch_products(product_id: int | None = None) -> list[dict]:
    import psycopg
    from psycopg.rows import dict_row

    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise RuntimeError("DATABASE_URL is not configured")

    query = f"SELECT {PRODUCT_COLUMNS} FROM public.simulated_grocery_products p"
    params = ()
    if product_id is not None:
        query += " WHERE p.product_id = %s"
        params = (product_id,)
    query += " ORDER BY p.product_id"

    with psycopg.connect(database_url, connect_timeout=8, row_factory=dict_row) as conn:
        with conn.cursor() as cursor:
            cursor.execute(query, params)
            return cursor.fetchall()
