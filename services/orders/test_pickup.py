import unittest
from datetime import datetime
from .pickup import validate_pickup_slot
class PickupTests(unittest.TestCase):
    def test_valid_windows(self):
        now=datetime.fromisoformat("2026-12-17T18:30:00+00:00")
        for value in ("2026-12-17T19:00:00+00:00","2026-12-18T13:00:00+00:00","2026-12-18T01:00:00+00:00"):
            self.assertEqual(validate_pickup_slot(datetime.fromisoformat(value),now),datetime.fromisoformat(value))
    def test_invalid_windows(self):
        now=datetime.fromisoformat("2026-12-17T18:30:00+00:00")
        for value in ("2026-12-17T18:00:00+00:00","2026-12-18T02:00:00+00:00","2026-12-19T13:00:00+00:00","2026-12-17T19:30:00+00:00"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_pickup_slot(datetime.fromisoformat(value),now)
