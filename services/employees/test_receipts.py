import unittest
from datetime import datetime, timezone
from email import policy
from email.parser import BytesParser
from unittest.mock import patch
from fastapi.testclient import TestClient

from . import db, receipts
from .main import app
from .security import hash_password
from .test_employees import FakeConnection
from services.order_numbers import order_number

ORDER = {"id": 42, "customer_name": "Test Customer", "customer_email": "test@example.com",
         "pickup_time": datetime(2026,12,18,15,tzinfo=timezone.utc),
         "picking_finished_at": datetime(2026,12,18,14,tzinfo=timezone.utc)}
LINES = [{"product_id":1,"product_name":"Tomato cans","quantity":10,"unit_price":"1.50",
          "picked_units":9,"substituted_units":2,"pick_allocations":[
              {"product_id":1,"quantity":5,"substituted":False},
              {"product_id":1,"quantity":2,"substituted":False},
              {"product_id":2,"quantity":2,"substituted":True}]}]
CATALOGUE = {2:{"product_id":2,"product_name":"Alternative tomato cans","price":"2.25"}}


class ReceiptTests(unittest.TestCase):
    def test_partial_substitution_and_missing_pricing(self):
        s = receipts.make_snapshot(ORDER,LINES,CATALOGUE)
        self.assertEqual(s["order_number"],"SP-000042")
        self.assertEqual(s["invoice_number"],"INV-000042")
        self.assertEqual(s["estimated_subtotal"],"15.00")
        self.assertEqual(s["final_subtotal"],"15.00")
        self.assertEqual([(r["kind"],r["quantity"],r["line_total"]) for r in s["rows"]],
                         [("PICKED",7,"10.50"),("SUBSTITUTED",2,"4.50"),("UNAVAILABLE",1,"0.00")])
        self.assertEqual(s["rows"][1]["replaces"],"Tomato cans")
        self.assertEqual(s["delivery_status"],"PREVIEW_ONLY")

    def test_price_snapshot_does_not_change_when_catalogue_changes(self):
        cat = {2:{**CATALOGUE[2]}}
        s = receipts.make_snapshot(ORDER,LINES,cat)
        cat[2]["price"]="99.00"
        self.assertEqual(s["rows"][1]["unit_price"],"2.25")
        self.assertEqual(s["final_subtotal"],"15.00")

    def test_simulated_price_used_if_missing(self):
        cat={2:{**CATALOGUE[2],"price":None}}
        s=receipts.make_snapshot(ORDER,LINES,cat)
        self.assertEqual(s["rows"][1]["unit_price"],"3.74")
        self.assertEqual(s["final_subtotal"],"17.98")

    def test_missing_not_charged_and_quantity_mismatch_rejected(self):
        line={**LINES[0],"picked_units":0,"substituted_units":0,"pick_allocations":[]}
        s=receipts.make_snapshot(ORDER,[line],{})
        self.assertEqual(s["final_subtotal"],"0.00")
        with self.assertRaises(ValueError):
            receipts.make_snapshot(ORDER,[{**LINES[0],"picked_units":10}],CATALOGUE)

    def test_pdf_and_email_attachment(self):
        s=receipts.make_snapshot(ORDER,LINES,CATALOGUE)
        pdf=receipts.invoice_pdf(s)
        self.assertTrue(pdf.startswith(b"%PDF"))
        msg=BytesParser(policy=policy.default).parsebytes(receipts.email_file(s))
        self.assertEqual(str(msg["To"]),"test@example.com")
        self.assertIn("SP-000042",str(msg["Subject"]))
        self.assertIn("not charged", msg.get_body(preferencelist=("plain",)).get_content())
        attachments=list(msg.iter_attachments())
        self.assertEqual(attachments[0].get_filename(),"INV-000042.pdf")
        self.assertTrue(attachments[0].get_payload(decode=True).startswith(b"%PDF"))

    def test_numbers_stable_unique(self):
        self.assertNotEqual(order_number(1),order_number(2))
        self.assertEqual(order_number(1000001),"SP-1000001")

    def test_batch_finish_snapshots_each_order_inside_transaction(self):
        conn=FakeConnection([[{"id":42},{"id":43}]])
        with patch.object(db,"connect",return_value=conn), patch.object(db,"save_snapshot") as save:
            self.assertEqual(db.finish(1,42)["order_ids"],[42,43])
        self.assertEqual([c.args[1] for c in save.call_args_list],[42,43])
        self.assertTrue(conn.committed)

    def test_snapshot_failure_rolls_back_ready(self):
        conn=FakeConnection([[{"id":42}]])
        with patch.object(db,"connect",return_value=conn),patch.object(db,"save_snapshot",side_effect=ValueError("bad allocation")):
            with self.assertRaises(ValueError):
                db.finish(1,42)
        self.assertTrue(conn.rolled_back)

    def test_employee_only_endpoints(self):
        c=TestClient(app)
        base="/api/employee/ready-receipts/42"
        self.assertEqual(c.get(base).status_code,401)
        with patch.object(db,"find_employee",return_value={"id":2,"username":"employee2","password":hash_password("demo")}):
            c.post("/api/employee/login",json={"username":"employee2","password":"demo"})
        with patch.object(db,"ready_receipt",return_value=None) as repo:
            self.assertEqual(c.get(base).status_code,404)
            repo.assert_called_once_with(2,42)
        s=receipts.make_snapshot(ORDER,LINES,CATALOGUE)
        with patch.object(db,"ready_receipt",return_value=s):
            self.assertEqual(c.get(base).json()["invoice"]["final_subtotal"],"15.00")
            self.assertEqual(c.get(base+"/invoice").status_code,200)
            self.assertEqual(c.get(base+"/email").status_code,200)

    def test_receipt_db_scope_matches_employee(self):
        conn=FakeConnection([None])
        with patch.object(db,"connect",return_value=conn):
            self.assertIsNone(db.ready_receipt(2,42))
        self.assertIn("o.employee_id=%s",conn.cur.queries[0][0])
        self.assertEqual(conn.cur.queries[0][1],(2,42))
