import unittest
import json
from unittest.mock import patch, Mock
from fastapi.testclient import TestClient
from . import db
from .main import app
from .routing import START_NODE, dijkstra, select_next, rank_substitutes
from .test_employees import FakeConnection
from .security import hash_password


def product(line, aisle, section=1, storage="AMBIENT", name="White bread", category="Bread", **kwargs):
    return {"line_id": line, "order_id": 1, "batch_id": 1, "product_id": line, "product_name": name,
            "aisle": aisle, "section": section, "storage_type": storage,
            "category": category, "pick_status": "PENDING", "quantity": 2,
            "picked_units": 0, "substituted_units": 0, "pick_allocations": [], **kwargs}


class RouteTests(unittest.TestCase):
    def test_start_and_two_corridors(self):
        dist, _ = dijkstra(START_NODE)
        self.assertEqual(dist["B1-1"], 2)
        self.assertEqual(dist["B2-1"], 6)
        dist, _ = dijkstra("B1-5")
        self.assertEqual(dist["B2-5"], 8)

    def test_cold_chain_and_recalculate(self):
        items = [product(1, "B12", storage="FROZEN"), product(2, "B9", storage="FRIDGE"),
                 product(3, "B3"), product(4, "B1"), product(5, "B2")]
        self.assertEqual(select_next(items)["line_id"], 4)
        items[3]["pick_status"] = "PICKED"
        self.assertEqual(select_next(items, "B1-1")["line_id"], 5)
        items[4]["pick_status"] = "UNAVAILABLE"
        items[2]["pick_status"] = "SUBSTITUTED"
        self.assertEqual(select_next(items, "B3-1")["line_id"], 2)
        items[1]["pick_status"] = "PICKED"
        self.assertEqual(select_next(items, "B9-1")["line_id"], 1)
        items[0]["pick_status"] = "PICKED"
        self.assertIsNone(select_next(items))

    def test_new_position_changes_choice(self):
        items = [product(1, "B1"), product(2, "B8")]
        self.assertEqual(select_next(items)["line_id"], 1)
        self.assertEqual(select_next(items, "B9-1")["line_id"], 2)

    def test_substitute_filters_and_ranking(self):
        original = product(1, "B1")
        candidates = [
            original, product(2, "B1", name="Wheat loaf"), product(3, "B1", name="White bread 600 g"),
            product(4, "B1", category="Buns"), product(5, "B9", storage="FRIDGE"),
            product(6, "B1", stock_quantity="1"),
            product(7, "B2", name="White bread 675 g", stock_quantity=None)]
        self.assertEqual([c["product_id"] for c in rank_substitutes(original, candidates)], [3, 7, 2])

    def test_wrong_line_and_wrong_employee(self):
        for responses in ([None], [{"picking_current_node": START_NODE,"picking_batch_id":1}]):
            conn = FakeConnection(responses)
            with patch.object(db, "connect", return_value=conn), patch.object(db, "load_lines", return_value=[product(1, "B1")]):
                with self.assertRaises(db.PickConflict):
                    db.resolve(1, 1, 2, "PICKED", 2, 2, 2)
            self.assertTrue(conn.rolled_back)

    def run_resolution(self, line, action, displayed, qty=None, expected=None, replacement=None):
        conn = FakeConnection([{"picking_current_node": START_NODE,"picking_batch_id":1}, {"id": line["line_id"]}])
        with patch.object(db, "connect", return_value=conn), patch.object(db, "load_lines", return_value=[line]), patch.object(db, "next_substitute", return_value=replacement) as choose:
            result = db.resolve(1, line["order_id"], line["line_id"], action, displayed, qty, expected)
        self.assertTrue(conn.committed)
        return result, conn, choose

    def test_partial_then_unavailable_then_substitute_remaining(self):
        line = product(3,"B2",quantity=10)
        result, conn, choose = self.run_resolution(line,"PICKED",3,7,10)
        self.assertEqual((result["pick_status"],result["remaining_quantity"]),("PENDING",3))
        self.assertEqual(conn.cur.queries[-2][1][4:6],(7,0))
        choose.assert_not_called()
        line.update(picked_units=7,pick_allocations=[{"product_id":3,"quantity":7,"substituted":False}])
        self.assertEqual(select_next([product(1,"B2"),line],"B2-1")["line_id"],3)
        result, conn, choose = self.run_resolution(line,"UNAVAILABLE",3,None,3,product(7,"B4"))
        self.assertEqual(result["next_substitute_product_id"],7)
        self.assertEqual(choose.call_args.args[1]["quantity"],3)
        line.update(active_substitute=product(7,"B4"),attempted_product_ids=[3])
        result, conn, choose = self.run_resolution(line,"PICKED",7,3,3)
        self.assertEqual((result["pick_status"],result["remaining_quantity"]),("SUBSTITUTED",0))
        params=conn.cur.queries[-2][1]
        self.assertEqual(params[4:6],(10,3))
        self.assertEqual(json.loads(params[6]),[{"product_id":3,"quantity":7,"substituted":False},{"product_id":7,"quantity":3,"substituted":True}])
        self.assertEqual(conn.cur.queries[-1][1],("B4-1",1))

    def test_partial_substitute_can_be_picked_before_retry(self):
        line=product(3,"B2",quantity=10,picked_units=7,active_substitute=product(7,"B4"),attempted_product_ids=[3])
        result,conn,_=self.run_resolution(line,"PICKED",7,1,3)
        self.assertEqual((result["pick_status"],result["remaining_quantity"],result["next_substitute_product_id"]),("PENDING",2,7))
        self.assertEqual(conn.cur.queries[-2][1][4:6],(8,1))

    def test_stale_quantity_and_overpick_rejected(self):
        line=product(3,"B2",quantity=10,picked_units=7)
        for displayed,qty,expected in [(3,7,10),(3,4,3),(100,1,3)]:
            conn=FakeConnection([{"picking_current_node": START_NODE,"picking_batch_id":1}])
            with patch.object(db,"connect",return_value=conn),patch.object(db,"load_lines",return_value=[line]):
                with self.assertRaises(db.PickConflict):
                    db.resolve(1,1,3,"PICKED",displayed,qty,expected)
            self.assertTrue(conn.rolled_back)

    def test_batch_next_item_cannot_be_skipped(self):
        conn=FakeConnection([{"picking_current_node": START_NODE,"picking_batch_id":1}])
        lines=[product(1,"B1",order_id=2),product(3,"B8")]
        with patch.object(db,"connect",return_value=conn),patch.object(db,"load_lines",return_value=lines):
            with self.assertRaises(db.PickConflict):
                db.resolve(1,1,3,"PICKED",3,2,2)

    def test_batch_route_keeps_correct_order_and_shared_node(self):
        line=product(3,"B2",order_id=2)
        result,conn,_=self.run_resolution(line,"PICKED",3,2,2)
        self.assertEqual(result["pick_status"],"PICKED")
        self.assertEqual(conn.cur.queries[-2][1][-2:],(3,2))
        self.assertEqual(conn.cur.queries[-1][1],("B2-1",1))

    def test_active_substitute_pins_line_after_reloading(self):
        line = product(3, "B2", active_substitute=product(7, "B4"), attempted_product_ids=[3])
        result = select_next([line, product(1, "B1")], "B1-1")
        self.assertEqual(result["line_id"], 3)
        self.assertEqual(result["active_substitute"]["product_id"], 7)
        self.assertEqual(result["route_nodes"][-1], "B4-1")

    def test_retry_uses_original_and_excludes_failed_products(self):
        original = product(3, "B2", active_substitute=product(7, "B4"), attempted_product_ids=[3])
        cur = Mock()
        cur.fetchall.return_value = [product(7, "B4"), product(9, "B5"), product(8, "B4")]
        self.assertEqual(db.next_substitute(cur, original, "B4-1", [3,7])["product_id"], 8)
        cur.reset_mock()
        self.assertIsNone(db.next_substitute(cur, original, "B4-1", [3,7,8,9]))
        cur.execute.assert_not_called()

    def test_exhausted_substitutes_retains_partial_quantities(self):
        line=product(3,"B2",quantity=10,picked_units=7,active_substitute=product(9,"B5"),attempted_product_ids=[3,7,8])
        result,conn,_=self.run_resolution(line,"UNAVAILABLE",9,None,3)
        self.assertEqual((result["pick_status"],result["remaining_quantity"]),("UNAVAILABLE",3))
        self.assertEqual(conn.cur.queries[-2][1][4],7)

    def test_finish_guards_pending_items(self):
        conn = FakeConnection([[]])
        with patch.object(db, "connect", return_value=conn):
            with self.assertRaises(db.PickConflict):
                db.finish(1, 1)
        self.assertIn("i.pick_status='PENDING'", conn.cur.queries[1][0])

    def test_claim_two_small_orders_without_skipping(self):
        orders=[{"id":1,"item_count":5},{"id":2,"item_count":7},{"id":3,"item_count":2}]
        self.assertEqual(db.choose_batch(orders),orders[:2])
        self.assertEqual(db.choose_batch([orders[0],{"id":2,"item_count":8},orders[2]]),orders[:1])
        conn=FakeConnection([None,orders[:2],[{"id":1},{"id":2}]])
        with patch.object(db,"connect",return_value=conn):
            self.assertEqual(db.claim(1,1)["order_ids"],[1,2])
        self.assertEqual(conn.cur.queries[-1][1][-1],[1,2])

    def test_performance_counts_batch_time_once(self):
        conn=FakeConnection([{"elapsed_seconds":360,"picked_units":12,"substituted_units":3,"missing_units":1,"completed_orders":2,"completed_batches":1}])
        with patch.object(db,"connect",return_value=conn):
            result=db.performance(1)
        self.assertEqual(result["units_per_hour"],120)
        self.assertEqual(result["average_minutes_per_order"],3)
        self.assertEqual(conn.cur.queries[0][1],(1,))

    def test_api_auth_and_validation(self):
        client = TestClient(app)
        path = "/api/employee/orders/1/items/2/resolve"
        self.assertEqual(client.post(path, json={"action": "PICKED", "displayed_product_id": 2}).status_code, 401)
        with patch.object(db, "find_employee", return_value={"id": 1, "username": "employee1", "password": hash_password("demo")}):
            client.post("/api/employee/login", json={"username": "employee1", "password": "demo"})
        self.assertEqual(client.post(path, json={"action": "SKIP", "displayed_product_id": 2}).status_code, 422)
        self.assertEqual(client.post(path, json={"action": "SUBSTITUTED", "displayed_product_id": 2}).status_code, 422)
        self.assertEqual(client.post(path, json={"action": "PICKED", "displayed_product_id": 2, "substitute_product_id": 100}).status_code, 422)
        with patch.object(db, "resolve", return_value={"pick_status": "PICKED"}) as resolve:
            self.assertEqual(client.post(path, json={"action": "PICKED", "displayed_product_id": 2, "picked_quantity": 2, "expected_remaining": 2}).status_code, 200)
            resolve.assert_called_once_with(1, 1, 2, "PICKED", 2, 2, 2)


