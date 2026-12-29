import tempfile
import time
import unittest
from pathlib import Path
from store import Store


class PerformanceTests(unittest.TestCase):
    def test_local_read_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "perf.sqlite3")
            store.seed()
            start = time.perf_counter()
            for _ in range(100):
                self.assertEqual(len(store.list()), 12)
            self.assertLess(time.perf_counter() - start, 3.0)
