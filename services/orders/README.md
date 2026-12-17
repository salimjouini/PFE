# Orders microservice

Customer checkout endpoint on port 8003. Uses the existing `public.orders`, `public.order_items`, and `public.simulated_grocery_products` tables. Run from the PFE project root.

```powershell
python -m pip install -r services/orders/requirements.txt
python -m uvicorn services.orders.main:app --port 8003 --reload
```

Uses the same root `.env` (DATABASE_URL) as the products service. Never commit credentials.

If the pickup_time column is not already present, run schema.sql in Neon before choosing a pickup date. The existing rows/tables are not deleted.

## Endpoints

- GET /health: process health, not a database check.
- POST /orders: customer data, product IDs, quantities and optional timezone-aware pickup time. Returns 201 and order ID, status, subtotal, item count and pickup time.
- Swagger: http://127.0.0.1:8003/docs.

Uses the products pricing function, validates stock if it exists, inserts a PENDING order and lines atomically, and reserves stock if the database provides stock_quantity. Unknown products, insufficient stock and invalid requests are rejected. There is no inventory decrement if the stock value does not exist. Prototype prices continue to be deterministic where absent.

The customer frontend automatically proxies /api/orders to port 8003. The storefront does not process any payments or compute taxes. The receipt shows the subtotal only. Employee assignment, private order management, request idempotency and production authentication/rate limits remain future work.

## Tests

```powershell
python -m unittest services.orders.test_orders
```

Tests use mock database access. To verify the real connection, start Products (8002), Orders (8003) and React (5174). Add a product to the cart, checkout with a test customer, then query Neon:

```sql
SELECT * FROM orders ORDER BY id DESC LIMIT 5;
SELECT * FROM order_items WHERE order_id = 1;
```

Use the actual receipt ID in the second query.

Customer checkout requires an hourly pickup window for Today or Tomorrow (Montréal local time), from 8 AM to 9 PM, with the last start at 8 PM. Only future starts are valid. Neon pickup_time stores the start instant; the displayed time window ends one hour later. The API still accepts an omitted pickup_time for legacy direct API tests. Install updated requirements to ensure tzdata is available on Windows. Capacity per window is not reserved in this prototype.


Checkout now exposes the stable customer-facing order_number (SP- followed by the database order ID padded to six digits). The order subtotal remains an estimate until picking is complete. Receipt and email-preview generation lives in the Employees service.
