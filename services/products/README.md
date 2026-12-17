# Products microservice

Read-only FastAPI service on port 8002. It reads the existing `public.simulated_grocery_products` table in Neon, maps internal storage and aisle data to public grocery departments, and serves the customer catalogue.

## Setup (from PFE repository root, PowerShell)

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r services/products/requirements.txt
Copy-Item services/products/.env.example services/products/.env
```

Open `services/products/.env` and replace DATABASE_URL with your Neon PostgreSQL connection string. Keep it private. Run from the repository root:

```powershell
.venv\Scripts\python.exe -m uvicorn services.products.main:app --port 8002 --reload
```

- Product list: http://127.0.0.1:8002/products
- Product detail: http://127.0.0.1:8002/products/1
- API docs: http://127.0.0.1:8002/docs
- Process health (does not check DB): http://127.0.0.1:8002/health

No schema change required. If price is absent, a deterministic simulated CAD price is generated; it is marked in the response as `price_is_simulated`. Stock and images are null until provided. If the table later has price, stock_quantity, image_url or description columns, the service reads them automatically. Real production pricing/availability and checkout must be implemented and validated server-side.

Run tests from the repository root:
```powershell
.venv\Scripts\python.exe -m unittest services.products.test_products
```

The tests mock database reads; live Neon access requires your credentials.
