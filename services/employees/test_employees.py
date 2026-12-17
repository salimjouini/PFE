import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from .main import app
from .security import hash_password, verify_password
from . import db

class FakeCursor:
    def __init__(self, responses):
        self.responses=iter(responses)
        self.queries=[]
    def __enter__(self): return self
    def __exit__(self,*args): return False
    def execute(self,query,params=()):
        self.queries.append((" ".join(query.split()),params))
    def fetchone(self): return next(self.responses)
    def fetchall(self): return next(self.responses)

class FakeConnection:
    def __init__(self,responses):
        self.cur=FakeCursor(responses);self.committed=False;self.rolled_back=False
    def cursor(self):return self.cur
    def __enter__(self): return self
    def __exit__(self,typ,*args):
        self.committed=typ is None;self.rolled_back=typ is not None;return False

class PickingTests(unittest.TestCase):
    def test_first_order_claim_and_lock(self):
        conn=FakeConnection([None,[{"id":3,"item_count":12}],[{"id":3}]])
        with patch("services.employees.db.connect",return_value=conn):
            self.assertEqual(db.claim(2,3)["status"],"PICKING")
        self.assertTrue(conn.committed)
        self.assertIn("pg_advisory_xact_lock",conn.cur.queries[0][0])
        self.assertIn("ORDER BY pickup_time ASC NULLS LAST",conn.cur.queries[2][0])
        self.assertIn("WHERE id = ANY(%s) AND status = 'PENDING'",conn.cur.queries[3][0])
    def test_no_skipping(self):
        conn=FakeConnection([None,[{"id":3,"item_count":12}]])
        with patch("services.employees.db.connect",return_value=conn):
            with self.assertRaises(db.PickConflict):db.claim(2,4)
        self.assertTrue(conn.rolled_back)
        self.assertFalse(any(q.startswith("UPDATE") for q,p in conn.cur.queries))
    def test_no_second_active_order(self):
        conn=FakeConnection([{"id":1}])
        with patch("services.employees.db.connect",return_value=conn):
            with self.assertRaises(db.PickConflict):db.claim(2,3)
        self.assertTrue(conn.rolled_back)
    def test_finish_only_assigned_employee(self):
        conn=FakeConnection([[]])
        with patch("services.employees.db.connect",return_value=conn):
            with self.assertRaises(db.PickConflict):db.finish(2,3)
        self.assertIn("o.employee_id = %s AND o.status = 'PICKING'",conn.cur.queries[1][0])
        valid=FakeConnection([[{"id":3}]])
        with patch("services.employees.db.connect",return_value=valid), patch.object(db,"save_snapshot") as snapshot:
            self.assertEqual(db.finish(1,3)["status"],"READY")
        snapshot.assert_called_once_with(valid.cur,3)
    def test_two_employees_auth_and_conflict(self):
        c1=TestClient(app);c2=TestClient(app)
        hashed=hash_password("demo")
        self.assertTrue(verify_password("demo",hashed))
        self.assertEqual(c1.get("/api/employee/queue").status_code,401)
        def employee(username):return {"id":1 if username=="employee1" else 2,"username":username,"password":hashed}
        assignments={}
        def simulated_claim(employee_id,order_id):
            if order_id in assignments:
                raise db.PickConflict("Already claimed.")
            if order_id!=next(i for i in [1,2] if i not in assignments):
                raise db.PickConflict("Out of priority.")
            assignments[order_id]=employee_id
            return {"order_id":order_id,"status":"PICKING"}
        with patch("services.employees.db.find_employee",side_effect=employee),patch("services.employees.db.claim",side_effect=simulated_claim):
            for client,name in ((c1,"employee1"),(c2,"employee2")):
                r=client.post("/api/employee/login",json={"username":name,"password":"demo"})
                self.assertEqual(r.status_code,200)
                self.assertNotIn("password",r.json())
            self.assertEqual(c2.post("/api/employee/orders/2/claim").status_code,409)
            self.assertEqual(c1.post("/api/employee/orders/1/claim").status_code,200)
            self.assertEqual(c2.post("/api/employee/orders/1/claim").status_code,409)
            self.assertEqual(c2.post("/api/employee/orders/2/claim").status_code,200)
            self.assertEqual(assignments,{1:1,2:2})
            self.assertEqual(c1.post("/api/employee/logout").status_code,204)
            self.assertEqual(c1.get("/api/employee/queue").status_code,401)


