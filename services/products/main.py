import logging
from fastapi import FastAPI, HTTPException, Path
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from . import db
from .catalogue import customer_product

logger = logging.getLogger(__name__)
app = FastAPI(title="SmartPick Products Service", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5174", "http://localhost:5174"],
    allow_methods=["GET"],
    allow_headers=["*"],
)

class ProductResponse(BaseModel):
    id: int
    name: str
    category: str
    description: str
    price: float
    price_is_simulated: bool
    image_url: str | None
    stock_quantity: int | None

def load_products(product_id: int | None = None) -> list[ProductResponse]:
    try:
        return [ProductResponse(**customer_product(row)) for row in db.fetch_products(product_id)]
    except Exception:
        # Keep database connection details and query errors out of API responses.
        logger.error("Products database request failed")
        raise HTTPException(status_code=503, detail="Products are temporarily unavailable.")

@app.get("/health")
def health():
    return {"status": "ok", "service": "products"}

@app.get("/products", response_model=list[ProductResponse])
def products():
    return load_products()

@app.get("/products/{product_id}", response_model=ProductResponse)
def product(product_id: int = Path(gt=0)):
    rows = load_products(product_id)
    if not rows:
        raise HTTPException(status_code=404, detail="Product not found.")
    return rows[0]
