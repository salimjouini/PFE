import unittest
from unittest.mock import patch, Mock
from fastapi.testclient import TestClient
from . import db
from .main import app
from .routing import START_NODE, dijkstra, select_next, rank_substitutes
from .test_employees import FakeConnection
from .security import hash_password


def product(line, aisle, section=1, storage="AMBIENT", name="White bread", category="Bread", **kwargs):
    return {"line_id": line, "product_id": line, "product_name": name,
            "aisle": aisle, "section": section, "storage_type": storage,
            "category": category, "pick_status": "PENDING", "quantity": 2, **kwargs}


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
        for responses in ([None], [{"picking_current_node": START_NODE}]):
            conn = FakeConnection(responses)
            with patch.object(db, "connect", return_value=conn), patch.object(db, "load_lines", return_value=[product(1, "B1")]):
                with self.assertRaises(db.PickConflict):
                    db.resolve(1, 1, 2, "PICKED", 2)
            self.assertTrue(conn.rolled_back)

    def test_resolve_updates_position_in_same_transaction(self):
        conn = FakeConnection([{"picking_current_node": START_NODE}, {"id": 3}])
        with patch.object(db, "connect", return_value=conn), patch.object(db, "load_lines", return_value=[product(3, "B2")]):
            self.assertEqual(db.resolve(1, 1, 3, "PICKED", 3)["current_node"], "B2-1")
        self.assertTrue(conn.committed)
        self.assertEqual(conn.cur.queries[-1][1], ("B2-1", 1))

    def test_substitute_updates_correct_position_and_keeps_original(self):
        conn = FakeConnection([{"picking_current_node": START_NODE}, {"id": 3}])
        line = product(3, "B2", active_substitute=product(7, "B4"), attempted_product_ids=[3])
        with patch.object(db, "connect", return_value=conn), patch.object(db, "load_lines", return_value=[line]):
            self.assertEqual(db.resolve(1, 1, 3, "PICKED", 7)["current_node"], "B4-1")
        self.assertEqual(conn.cur.queries[-2][1], ("SUBSTITUTED", 7, None, [3], "SUBSTITUTED", 3, 1))
        self.assertNotIn("SET product_id", conn.cur.queries[-2][0])

    def test_stale_displayed_product_rejected(self):
        conn = FakeConnection([{"picking_current_node": START_NODE}])
        line = product(3, "B2", active_substitute=product(7, "B4"), attempted_product_ids=[3])
        with patch.object(db, "connect", return_value=conn), patch.object(db, "load_lines", return_value=[line]):
            with self.assertRaises(db.PickConflict):
                db.resolve(1, 1, 3, "UNAVAILABLE", 3)
        self.assertTrue(conn.rolled_back)
        self.assertFalse(any(q.startswith("UPDATE") for q,p in conn.cur.queries))

    def test_unavailable_persists_automatically_selected_substitute(self):
        conn = FakeConnection([{"picking_current_node": START_NODE}, {"id": 3}])
        with patch.object(db, "connect", return_value=conn), patch.object(db, "load_lines", return_value=[product(3, "B2")]), patch.object(db, "next_substitute", return_value=product(7, "B4")) as choose:
            result = db.resolve(1, 1, 3, "UNAVAILABLE", 3)
            self.assertEqual(result["pick_status"], "PENDING")
            self.assertEqual(result["next_substitute_product_id"], 7)
            self.assertEqual(choose.call_args.args[2:], ("B2-1", [3]))
        self.assertEqual(conn.cur.queries[-2][1], ("PENDING", None, 7, [3], "PENDING", 3, 1))
        self.assertEqual(conn.cur.queries[-1][1], ("B2-1", 1))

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

    def test_exhausted_substitutes_marks_original_unavailable(self):
        conn = FakeConnection([{"picking_current_node": START_NODE}, {"id": 3}])
        line = product(3, "B2", active_substitute=product(9, "B5"), attempted_product_ids=[3,7,8])
        with patch.object(db, "connect", return_value=conn), patch.object(db, "load_lines", return_value=[line]):
            result = db.resolve(1, 1, 3, "UNAVAILABLE", 9)
            self.assertEqual(result["pick_status"], "UNAVAILABLE")
        self.assertEqual(conn.cur.queries[-2][1], ("UNAVAILABLE", None, None, [3,7,8,9], "UNAVAILABLE", 3, 1))
        self.assertEqual(conn.cur.queries[-1][1], ("B5-1", 1))

    def test_missing_first_product_without_candidates(self):
        conn = FakeConnection([{"picking_current_node": START_NODE}, {"id": 3}])
        with patch.object(db, "connect", return_value=conn), patch.object(db, "load_lines", return_value=[product(3, "B2")]), patch.object(db, "next_substitute", return_value=None):
            self.assertEqual(db.resolve(1, 1, 3, "UNAVAILABLE", 3)["pick_status"], "UNAVAILABLE")
        self.assertTrue(conn.committed)

    def test_finish_guards_pending_items(self):
        conn = FakeConnection([None])
        with patch.object(db, "connect", return_value=conn):
            with self.assertRaises(db.PickConflict):
                db.finish(1, 1)
        self.assertIn("pick_status = 'PENDING'", conn.cur.queries[1][0])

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
            self.assertEqual(client.post(path, json={"action": "PICKED", "displayed_product_id": 2}).status_code, 200)
            resolve.assert_called_once_with(1, 1, 2, "PICKED", 2)

