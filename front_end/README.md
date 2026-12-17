# SmartPick Market — customer React frontend

Customer-facing grocery store. Product records are loaded from the Products microservice, which reads Neon. No database credentials are stored in the frontend.

## Start

```powershell
npm install
npm run dev
```

Visit http://127.0.0.1:5174. The employee portal can continue running on 5173.

## Connect the products service

Start the products service as described in [its README](../services/products/README.md). Vite automatically proxies /api/products to localhost:8002/products. To use another API, copy .env.example to .env, set VITE_PRODUCTS_URL and restart Vite. It may return a JSON array or an object containing a products array. Each customer product should include id (or product_id), name (or product_name), category, price (CAD), optional image_url, description and stock_quantity. Example shape, not a stored product:

```json
{"id":1,"name":"Example product","category":"Bakery","price":2.99,"image_url":"https://your-server.example/image.jpg","stock_quantity":10}
```

Start the [Orders microservice](../services/orders/README.md) on port 8003. Checkout uses /api/orders through the local Vite proxy by default; VITE_ORDERS_URL can override that endpoint. The frontend sends customer contact info and an items array with product_id and quantity. The server must revalidate prices, quantities and stock and handle checkout, taxes and order creation. No card details are collected or payment processed by this frontend. Checkout submits a prototype order and displays the returned order identifier. No taxes or payments are processed in this sprint. Backend CORS must allow the frontend origin if it runs on a separate port or domain.

Your database table currently has product_name/product_id/category but lacks price and image_url. The service maps departments for you. It uses labelled demo prices until the database has price values; optional images and stock are read when provided. Never expose Neon DATABASE_URL in Vite variables. The UI does not display aisle, shelf, barcode or storage type.

Run npm test for the catalog and cart helper tests. Cart is local in-memory state, so a page reload clears it.
