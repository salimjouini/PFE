import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from .main import app
from .catalogue import customer_product

BREAD = {"product_id": 1, "product_name": "White sandwich bread", "category": "Bread",
         "storage_type": "AMBIENT", "aisle": "B1"}
FROZEN = {"product_id": 321, "product_name": "Frozen pizza", "category": "Frozen pizza",
          "storage_type": "FROZEN", "aisle": "B11"}

class ProductsTest(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
    def test_list(self):
        with patch("services.products.db.fetch_products", return_value=[BREAD, FROZEN]):
            response = self.client.get("/products")
        self.assertEqual(response.status_code, 200)
        items = response.json()
        self.assertEqual([p["category"] for p in items], ["Bakery", "Frozen foods"])
        self.assertTrue(items[0]["price_is_simulated"])
        self.assertNotIn("aisle", items[0])
        self.assertNotIn("storage_type", items[0])
    def test_existing_price(self):
        row = dict(BREAD, price="2.99", stock_quantity="7", image_url="https://example.org/bread.jpg")
        product = customer_product(row)
        self.assertEqual(product["price"], 2.99)
        self.assertEqual(product["stock_quantity"], 7)
        self.assertFalse(product["price_is_simulated"])
    def test_product_detail_and_404(self):
        with patch("services.products.db.fetch_products", return_value=[BREAD]) as fetch:
            self.assertEqual(self.client.get("/products/1").json()["id"], 1)
            fetch.assert_called_once_with(1)
        with patch("services.products.db.fetch_products", return_value=[]):
            self.assertEqual(self.client.get("/products/9999").status_code,404)
    def test_unavailable_database(self):
        with patch("services.products.db.fetch_products", side_effect=RuntimeError("secret")):
            response = self.client.get("/products")
        self.assertEqual(response.status_code,503)
        self.assertNotIn("secret", response.text)
    def test_health_and_validation(self):
        self.assertEqual(self.client.get("/health").status_code,200)
        self.assertEqual(self.client.get("/products/0").status_code,422)

if __name__ == "__main__":
    unittest.main()
