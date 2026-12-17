import logging
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from . import db
from .models import OrderCreate, OrderReceipt

app = FastAPI(title="SmartPick Orders Service", version="1.0.0")
logger = logging.getLogger(__name__)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5174", "http://localhost:5174"],
    allow_methods=["POST", "GET"],
    allow_headers=["*"],
)

@app.get("/health")
def health():
    return {"status":"ok","service":"orders"}

@app.post("/orders", response_model=OrderReceipt, status_code=201)
def place_order(order: OrderCreate):
    try:
        return db.create_order(order)
    except db.OrderRejected as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except Exception:
        logger.error("Order database transaction failed")
        raise HTTPException(status_code=503, detail="Unable to create your order. Please try again.")
