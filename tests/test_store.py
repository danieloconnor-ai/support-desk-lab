import sqlite3
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from store import Store, Conflict


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "test.sqlite3"
        self.store = Store(self.path, clock=lambda: "2026-01-01T00:00:00+00:00")
        self.tid = self.store.create("one", "Booking issue", "Example", "Cannot book")

    def test_duplicate_and_conflicting_payload(self):
        self.assertEqual(self.store.create("one", "Booking issue", "Example", "Cannot book"), self.tid)
        with self.assertRaises(Conflict):
            self.store.create("one", "Other", "Example", "Cannot book")
        self.assertEqual(len(self.store.list()), 1)

    def test_simultaneous_edits(self):
        barrier = threading.Barrier(2)
        def edit():
            barrier.wait(timeout=5)
            try:
                self.store.mutate(self.tid, 1, "status", "open")
                return "ok"
            except Conflict:
                return "conflict"
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: edit(), range(2)))
        self.assertCountEqual(results, ["ok", "conflict"])
        ticket, events = self.store.get(self.tid)
        self.assertEqual((ticket["version"], len(events)), (2, 2))

    def test_rollback_on_event_failure(self):
        with self.store.connection() as db:
            db.execute("CREATE TRIGGER fail_event BEFORE INSERT ON events BEGIN SELECT RAISE(ABORT, 'fault'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.mutate(self.tid, 1, "status", "open")
        ticket, events = self.store.get(self.tid)
        self.assertEqual((ticket["status"], ticket["version"], len(events)), ("new", 1, 1))

    def test_visibility_and_immutable_history(self):
        self.store.mutate(self.tid, 1, "note", reason="Internal marker")
        self.assertNotIn("Internal marker", str(self.store.get(self.tid, public=True)[1]))
        with self.store.connection() as db:
            for statement in ("UPDATE events SET body='x'", "DELETE FROM events"):
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute(statement)

    def test_restart_and_seed_idempotence(self):
        other = Store(self.path)
        self.assertEqual(other.get(self.tid)[0]["subject"], "Booking issue")
        other.seed()
        self.assertEqual(len(other.list()), 1)
        fresh = Store(Path(self.tmp.name) / "seed.sqlite3")
        fresh.seed()
        before = fresh.list()
        fresh.seed()
        self.assertEqual(fresh.list(), before)
        self.assertEqual(len(before), 12)

    def test_seed_is_reproducible_and_history_replays(self):
        first = Store(Path(self.tmp.name) / "first.sqlite3")
        second = Store(Path(self.tmp.name) / "second.sqlite3")
        first.seed()
        second.seed()
        self.assertEqual(first.list(), second.list())
        for ticket in first.list():
            tid = ticket["id"]
            _, events = first.get(tid)
            self.assertEqual(events, second.get(tid)[1])
            state = dict(status="new", priority="normal", level=0)
            for event in events:
                if event["kind"] in state:
                    field = event["kind"]
                    state[field] = int(event["after_value"]) if field == "level" else event["after_value"]
            self.assertEqual(state, {key: ticket[key] for key in state})
