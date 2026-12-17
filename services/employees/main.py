import logging
import os
import secrets
import time
from threading import Lock

from fastapi import FastAPI, HTTPException, Request, Response, Depends
from pydantic import BaseModel, ConfigDict, Field
from . import db
from .security import hash_password, verify_password

app = FastAPI(title="SmartPick Employees and Picking Service")
logger = logging.getLogger(__name__)
COOKIE_NAME = "smartpick_employee_session"
TTL = 8 * 60 * 60
SECURE_COOKIE = os.getenv("COOKIE_SECURE", "false").lower() == "true"
sessions = {}
session_lock = Lock()
DUMMY_HASH = hash_password(secrets.token_hex(16))

class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=256)

def database_action(fn, *args):
    try:
        return fn(*args)
    except db.PickConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except Exception as exc:
        # Log type/SQLSTATE without exposing credentials or customer information.
        logger.error("Employee database operation failed: %s SQLSTATE=%s", type(exc).__name__, getattr(exc,"sqlstate",None))
        raise HTTPException(status_code=503, detail="Employee service temporarily unavailable.")

def employee_session(request: Request):
    token = request.cookies.get(COOKIE_NAME)
    with session_lock:
        session = sessions.get(token)
        if not session or session["expires"] <= time.time():
            sessions.pop(token, None)
            raise HTTPException(status_code=401, detail="Please sign in.")
        return {"id":session["id"], "username":session["username"]}

@app.get("/api/employee/health")
def health():
    return {"status":"ok","service":"employees"}

@app.post("/api/employee/login")
def login(data: Login, request: Request, response: Response):
    row = database_action(db.find_employee, data.username.strip())
    valid = verify_password(data.password, row["password"] if row else DUMMY_HASH)
    if not row or not valid:
        raise HTTPException(status_code=401, detail="Incorrect username or password.")
    token = secrets.token_urlsafe(32)
    with session_lock:
        now=time.time()
        for key in list(sessions):
            if sessions[key]["expires"]<=now:
                del sessions[key]
        sessions.pop(request.cookies.get(COOKIE_NAME),None)
        sessions[token] = {"id":row["id"],"username":row["username"],"expires":now+TTL}
    response.set_cookie(COOKIE_NAME,token,httponly=True,secure=SECURE_COOKIE,samesite="strict",path="/api/employee",max_age=TTL)
    return {"id":row["id"],"username":row["username"]}

@app.get("/api/employee/me")
def me(employee=Depends(employee_session)):
    return employee

@app.post("/api/employee/logout", status_code=204)
def logout(request: Request):
    with session_lock:
        sessions.pop(request.cookies.get(COOKIE_NAME),None)
    response=Response(status_code=204)
    response.delete_cookie(COOKIE_NAME,path="/api/employee",httponly=True,secure=SECURE_COOKIE,samesite="strict")
    return response

@app.get("/api/employee/queue")
def get_queue(employee=Depends(employee_session)):
    return database_action(db.queue, employee["id"])

@app.post("/api/employee/orders/{order_id}/claim")
def claim(order_id: int, employee=Depends(employee_session)):
    return database_action(db.claim, employee["id"], order_id)

@app.post("/api/employee/orders/{order_id}/finish")
def finish(order_id: int, employee=Depends(employee_session)):
    return database_action(db.finish, employee["id"], order_id)


from typing import Literal

class ItemResolution(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["PICKED", "UNAVAILABLE"]
    displayed_product_id: int = Field(gt=0)
    expected_remaining: int = Field(gt=0)
    picked_quantity: int | None = Field(default=None, gt=0)

@app.post("/api/employee/orders/{order_id}/items/{line_id}/resolve")
def resolve_item(order_id: int, line_id: int, data: ItemResolution, employee=Depends(employee_session)):
    return database_action(db.resolve, employee["id"], order_id, line_id,
                           data.action, data.displayed_product_id, data.picked_quantity, data.expected_remaining)



@app.get("/api/employee/performance")
def get_performance(employee=Depends(employee_session)):
    return database_action(db.performance, employee["id"])
