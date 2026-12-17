import unittest
from unittest.mock import patch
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
                    db.resolve(1, 1, 2, "PICKED")
            self.assertTrue(conn.rolled_back)

    def test_resolve_updates_position_in_same_transaction(self):
        conn = FakeConnection([{"picking_current_node": START_NODE}, {"id": 3}])
        with patch.object(db, "connect", return_value=conn), patch.object(db, "load_lines", return_value=[product(3, "B2")]):
            self.assertEqual(db.resolve(1, 1, 3, "PICKED")["current_node"], "B2-1")
        self.assertTrue(conn.committed)
        self.assertEqual(conn.cur.queries[-1][1], ("B2-1", 1))

    def test_substitute_updates_correct_position_and_keeps_original(self):
        conn = FakeConnection([{"picking_current_node": START_NODE}, {"id": 3}])
        with patch.object(db, "connect", return_value=conn), patch.object(db, "load_lines", return_value=[product(3, "B2")]), patch.object(db, "candidates_for", return_value=[product(7, "B4")]):
            self.assertEqual(db.resolve(1, 1, 3, "SUBSTITUTED", 7)["current_node"], "B4-1")
        self.assertEqual(conn.cur.queries[-2][1], ("SUBSTITUTED", 7, 3, 1))
        self.assertNotIn("SET product_id", conn.cur.queries[-2][0])

    def test_invalid_substitute_rejected(self):
        conn = FakeConnection([{"picking_current_node": START_NODE}])
        with patch.object(db, "connect", return_value=conn), patch.object(db, "load_lines", return_value=[product(3, "B2")]), patch.object(db, "candidates_for", return_value=[]):
            with self.assertRaises(db.PickConflict):
                db.resolve(1, 1, 3, "SUBSTITUTED", 100)
        self.assertTrue(conn.rolled_back)

    def test_finish_guards_pending_items(self):
        conn = FakeConnection([None])
        with patch.object(db, "connect", return_value=conn):
            with self.assertRaises(db.PickConflict):
                db.finish(1, 1)
        self.assertIn("pick_status = 'PENDING'", conn.cur.queries[1][0])

    def test_api_auth_and_validation(self):
        client = TestClient(app)
        path = "/api/employee/orders/1/items/2/resolve"
        self.assertEqual(client.post(path, json={"action": "PICKED"}).status_code, 401)
        with patch.object(db, "find_employee", return_value={"id": 1, "username": "employee1", "password": hash_password("demo")}):
            client.post("/api/employee/login", json={"username": "employee1", "password": "demo"})
        self.assertEqual(client.post(path, json={"action": "SKIP"}).status_code, 422)
        with patch.object(db, "resolve", return_value={"pick_status": "PICKED"}) as resolve:
            self.assertEqual(client.post(path, json={"action": "PICKED"}).status_code, 200)
            resolve.assert_called_once_with(1, 1, 2, "PICKED", None)
