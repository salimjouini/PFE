from decimal import Decimal, InvalidOperation

DEPARTMENTS = {
    "B1": "Bakery", "B2": "Pantry", "B3": "Pantry", "B4": "Pantry",
    "B5": "Pantry", "B6": "Snacks", "B7": "Beverages", "B8": "Pantry",
    "B9": "Dairy & eggs", "B10": "Dairy & eggs",
    "B11": "Frozen foods", "B12": "Frozen foods",
}

def department(row: dict) -> str:
    category = row["category"]
    if row["storage_type"] == "FROZEN":
        return "Frozen foods"
    if category in ("Deli meat", "Fresh chilled meat"):
        return "Meat & seafood"
    if row["aisle"] == "B10" and category == "Fresh chilled meals":
        return "Prepared meals"
    if category in ("Chilled beverages", "Shelf-stable drinks"):
        return "Beverages"
    return DEPARTMENTS.get(row["aisle"], "Other")

def demo_price(product_id: int) -> Decimal:
    """Deterministic prototype price in CAD; not a real retail price."""
    return Decimal(100 + (product_id * 137) % 1400) / Decimal(100)

def parse_price(value) -> Decimal | None:
    try:
        price = Decimal(str(value))
        if price.is_finite() and price >= 0:
            return price.quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError, TypeError):
        pass
    return None

def parse_stock(value) -> int | None:
    try:
        return max(0, int(value))
    except (ValueError, TypeError):
        return None

def customer_product(row: dict) -> dict:
    price = parse_price(row.get("price"))
    return {
        "id": row["product_id"],
        "name": row["product_name"],
        "category": department(row),
        "description": row.get("description") or "",
        "price": float(price if price is not None else demo_price(row["product_id"])),
        "price_is_simulated": price is None,
        "image_url": row.get("image_url") or None,
        "stock_quantity": parse_stock(row.get("stock_quantity")),
    }
