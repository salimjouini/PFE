import unittest
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from unittest.mock import patch
from decimal import Decimal
from fastapi.testclient import TestClient
from .main import app
from .models import OrderCreate, OrderReceipt
from .db import create_order, OrderRejected

PAYLOAD = {"customer":{"name":"Test Customer","email":"test@example.com"},"items":[{"product_id":"1","quantity":2},{"product_id":2,"quantity":1}]}
ROWS = [{"product_id":1,"price":"2.50","stock_quantity":"4"},{"product_id":2,"price":None,"stock_quantity":None}]

class FakeCursor:
    def __init__(self, rows, fail=False):
        self.rows, self.fail = rows, fail
        self.queries = []
    def __enter__(self): return self
    def __exit__(self,*args): return False
    def execute(self, sql, params=()):
        self.queries.append((" ".join(sql.split()), params))
        if self.fail and "INSERT INTO public.order_items" in sql:
            raise RuntimeError("insert failure")
    def fetchall(self): return self.rows
    def fetchone(self): return {"id":42}

class FakeConnection:
    def __init__(self, rows=ROWS, fail=False):
        self.cur = FakeCursor(rows, fail)
        self.committed=False
        self.rolled_back=False
    def __enter__(self): return self
    def __exit__(self, typ, value, trace):
        self.committed = typ is None
        self.rolled_back = typ is not None
        return False
    def cursor(self): return self.cur

class OrdersTest(unittest.TestCase):
    def setUp(self): self.client = TestClient(app)
    def test_post_order(self):
        receipt=OrderReceipt(order_id=42,status="PENDING",subtotal=9.74,item_count=3)
        with patch("services.orders.db.create_order",return_value=receipt) as call:
            response=self.client.post("/orders",json=PAYLOAD)
            self.assertEqual(response.status_code,201)
            self.assertEqual(response.json()["order_id"],42)
            self.assertEqual(response.json()["order_number"],"SP-000042")
            self.assertEqual(call.call_args.args[0].items[0].product_id,1)
    def test_invalid_payloads(self):
        for bad in [
            {**PAYLOAD,"items":[]},
            {**PAYLOAD,"items":[{"product_id":1,"quantity":0}]},
            {**PAYLOAD,"items":[{"product_id":1,"quantity":1,"unit_price":0}]},
            {**PAYLOAD,"items":[{"product_id":1,"quantity":1},{"product_id":1,"quantity":2}]},
            {**PAYLOAD,"customer":{"name":"Test","email":"bad"}},
            {**PAYLOAD,"pickup_time":"2020-01-01T12:00:00Z"},
        ]:
            self.assertEqual(self.client.post("/orders",json=bad).status_code,422)
    def test_transaction(self):
        con=FakeConnection()
        with patch("services.orders.db.connect",return_value=con):
            receipt=create_order(OrderCreate.model_validate(PAYLOAD))
        self.assertTrue(con.committed)
        self.assertEqual(receipt.subtotal,8.74)
        inserts=[p for q,p in con.cur.queries if "INSERT INTO public.order_items" in q]
        self.assertEqual(inserts,[(42,1,2,Decimal("2.50")),(42,2,1,Decimal("3.74"))])
        self.assertEqual(len([q for q,p in con.cur.queries if "UPDATE public.simulated" in q]),1)
    def test_failed_line_rolls_back(self):
        con=FakeConnection(fail=True)
        with patch("services.orders.db.connect",return_value=con):
            with self.assertRaises(RuntimeError):
                create_order(OrderCreate.model_validate(PAYLOAD))
        self.assertTrue(con.rolled_back)
        self.assertFalse(con.committed)
    def test_missing_or_low_stock(self):
        for rows in ([ROWS[0]], [{**ROWS[0],"stock_quantity":"1"},ROWS[1]]):
            con=FakeConnection(rows)
            with patch("services.orders.db.connect",return_value=con):
                with self.assertRaises(OrderRejected):
                    create_order(OrderCreate.model_validate(PAYLOAD))
            self.assertTrue(con.rolled_back)
            self.assertFalse(any("INSERT" in q for q,p in con.cur.queries))
    def test_future_pickup_and_errors(self):
        future=(datetime.now(ZoneInfo('America/Toronto'))+timedelta(days=1)).replace(hour=8,minute=0,second=0,microsecond=0).isoformat()
        con=FakeConnection()
        with patch("services.orders.db.connect",return_value=con):
            receipt=create_order(OrderCreate.model_validate({**PAYLOAD,"pickup_time":future}))
        self.assertIsNotNone(receipt.pickup_time)
        self.assertTrue(any("pickup_time)" in q for q,p in con.cur.queries))
        with patch("services.orders.db.create_order",side_effect=OrderRejected("Not enough stock.")):
            self.assertEqual(self.client.post("/orders",json=PAYLOAD).status_code,409)
        with patch("services.orders.db.create_order",side_effect=RuntimeError("secret")):
            r=self.client.post("/orders",json=PAYLOAD)
            self.assertEqual(r.status_code,503)
            self.assertNotIn("secret",r.text)

