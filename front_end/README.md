# SmartPick Market — customer React frontend

A standalone customer-facing grocery store. No product records are bundled, no prices are invented, and no database credentials or backend are included.

## Start

```powershell
npm install
npm run dev
```

Visit http://127.0.0.1:5174. The employee portal can continue running on 5173.

## Connect your future backend

Create .env by copying .env.example. Set VITE_PRODUCTS_URL to a public GET products endpoint, then restart Vite. It may return a JSON array or an object containing a products array. Each customer product should include id (or product_id), name (or product_name), category, price (CAD), optional image_url, description and stock_quantity. Example shape, not a stored product:

```json
{"id":1,"name":"Example product","category":"Bakery","price":2.99,"image_url":"https://your-server.example/image.jpg","stock_quantity":10}
```

Set VITE_ORDERS_URL when your POST order API is ready. The frontend sends customer contact info and an items array with product_id and quantity. The server must revalidate prices, quantities and stock and handle checkout, taxes and order creation. No card details are collected or payment processed by this frontend. Until that API is configured, the checkout button is disabled. Backend CORS must allow the frontend origin if it runs on a separate port or domain.

Your database table currently has product_name/product_id/category but lacks price and image_url. Add or provide those fields through your backend, and map internal categories to customer-friendly departments if needed. Never expose Neon DATABASE_URL in Vite variables. The UI does not display aisle, shelf, barcode or storage type.

Run npm test for the catalog and cart helper tests. Cart is local in-memory state, so a page reload clears it.
