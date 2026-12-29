"""SQLite transactions and immutable ticket history."""
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from domain import change, text


class Conflict(Exception):
    pass


class Missing(Exception):
    pass


class Store:
    def __init__(self, path, clock=None):
        self.path = str(path)
        self.clock = clock or (lambda: datetime.now(timezone.utc).isoformat())
        with self.connection() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS tickets (
              id INTEGER PRIMARY KEY, submission TEXT NOT NULL UNIQUE,
              subject TEXT NOT NULL, customer TEXT NOT NULL,
              status TEXT NOT NULL CHECK(status IN ('new','open','waiting_customer','resolved','closed')),
              priority TEXT NOT NULL CHECK(priority IN ('low','normal','high','urgent')),
              level INTEGER NOT NULL CHECK(level BETWEEN 0 AND 2),
              version INTEGER NOT NULL CHECK(version > 0),
              CHECK(level = 0 OR priority IN ('high','urgent'))
            );
            CREATE TABLE IF NOT EXISTS events (
              id INTEGER PRIMARY KEY, ticket_id INTEGER NOT NULL REFERENCES tickets(id),
              version INTEGER NOT NULL, kind TEXT NOT NULL, actor TEXT NOT NULL,
              visibility TEXT NOT NULL CHECK(visibility IN ('public','internal')),
              before_value TEXT NOT NULL, after_value TEXT NOT NULL,
              body TEXT NOT NULL, created_at TEXT NOT NULL
            );
            CREATE TRIGGER IF NOT EXISTS events_no_update BEFORE UPDATE ON events
              BEGIN SELECT RAISE(ABORT, 'History is immutable'); END;
            CREATE TRIGGER IF NOT EXISTS events_no_delete BEFORE DELETE ON events
              BEGIN SELECT RAISE(ABORT, 'History is immutable'); END;
            """)

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def event(self, db, tid, version, kind, actor, visibility, before, after, body):
        db.execute("INSERT INTO events(ticket_id,version,kind,actor,visibility,before_value,after_value,body,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                   (tid, version, kind, actor, visibility, before, after, body, self.clock()))

    def create(self, submission, subject, customer, body):
        submission = text(submission, "Submission", 100)
        subject = text(subject, "Subject", 120)
        customer = text(customer, "Customer", 80)
        body = text(body, "Description")
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT id, subject, customer FROM tickets WHERE submission=?", (submission,)).fetchone()
            if existing:
                initial = db.execute("SELECT body FROM events WHERE ticket_id=? AND kind='created'", (existing["id"],)).fetchone()
                if (existing["subject"], existing["customer"], initial["body"]) != (subject, customer, body):
                    raise Conflict("Submission already used for a different ticket")
                return existing["id"]
            cur = db.execute("INSERT INTO tickets(submission,subject,customer,status,priority,level,version) VALUES(?,?,?,'new','normal',0,1)", (submission, subject, customer))
            tid = cur.lastrowid
            self.event(db, tid, 1, "created", "customer", "public", "", "new", body)
            return tid

    def mutate(self, tid, version, action, value="", reason="", actor="agent"):
        if actor not in ("agent", "customer") or (actor == "customer" and action != "reply") or (actor == "agent" and action == "reply"):
            raise ValueError("Action unavailable in this view")
        if action in ("note", "reply", "level") or reason:
            reason = text(reason, "Message or reason")
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM tickets WHERE id=?", (tid,)).fetchone()
            if not row:
                raise Missing("Ticket not found")
            if row["version"] != version:
                raise Conflict("This ticket changed. Review the current version before retrying.")
            changes = change(row, action, value, reason)
            fields = {key: after for key, before, after, visibility in changes if key in ("status", "priority", "level")}
            db.execute("UPDATE tickets SET status=?, priority=?, level=?, version=version+1 WHERE id=?",
                       (fields.get("status", row["status"]), fields.get("priority", row["priority"]),
                        fields.get("level", row["level"]), tid))
            for kind, before, after, visibility in changes:
                self.event(db, tid, version + 1, kind, actor, visibility, before, after, reason)
            return version + 1

    def get(self, tid, public=False):
        with self.connection() as db:
            row = db.execute("SELECT * FROM tickets WHERE id=?", (tid,)).fetchone()
            if not row:
                raise Missing("Ticket not found")
            query = "SELECT * FROM events WHERE ticket_id=?" + (" AND visibility='public'" if public else "") + " ORDER BY id"
            return dict(row), [dict(e) for e in db.execute(query, (tid,))]

    def list(self):
        with self.connection() as db:
            return [dict(r) for r in db.execute("SELECT * FROM tickets ORDER BY id DESC")]

    def seed(self):
        if self.list():
            return
        # Seed before serving requests, using a stable clock for reproducible examples.
        fixture = Store(self.path, clock=lambda: "2026-12-01T09:00:00+00:00")
        fixture._seed_cases()

    def _seed_cases(self):
        cases = [
            ("Booking confirmation delayed", "Northstar Studio", "open", "high"),
            ("Invoice download fails", "Harbour Works", "waiting_customer", "normal"),
            ("Update account contact", "Cedar House", "resolved", "low"),
            ("Portal unavailable", "Juniper Office", "open", "urgent"),
            ("Report export question", "Atlas Garden", "new", "normal"),
            ("Duplicate reminder", "Willow Workshop", "closed", "normal"),
            ("Multiple sites cannot sign in", "Maple Group", "open", "urgent"),
            ("Export needs a new filter", "River Design", "open", "normal"),
            ("Booking moved twice", "Beacon Office", "open", "high"),
            ("Receipt wording question", "Elm Studio", "waiting_customer", "low"),
            ("Schedule sync restored", "Oak Partners", "resolved", "normal"),
            ("Archived booking request", "Blue Workshop", "closed", "low"),
        ]
        for n, (subject, customer, status, priority) in enumerate(cases):
            tid = self.create(f"seed-{n}", subject, customer, f"Fictional report: {subject.lower()}.")
            version = 1
            if status != "new":
                version = self.mutate(tid, version, "status", "open")
            if priority != "normal":
                version = self.mutate(tid, version, "priority", priority)
            if n == 0:
                version = self.mutate(tid, version, "level", "1", "Multiple bookings affected")
            if status in ("waiting_customer", "resolved", "closed"):
                version = self.mutate(tid, version, "status", "waiting_customer" if status == "waiting_customer" else "resolved", "Guidance provided")
            if status == "closed":
                self.mutate(tid, version, "status", "closed")
            if n == 6:
                version = self.mutate(tid, version, "level", "1", "Several sites affected")
                self.mutate(tid, version, "level", "2", "Incident owner needed")
            if n == 7:
                version = self.mutate(tid, version, "status", "resolved", "Filter explained")
                self.mutate(tid, version, "status", "open", "Customer needs further help")
            if n == 8:
                for message in ("Checking the original booking reference.", "Comparing the two schedule entries.",
                                "Reviewing the customer's reproduction steps."):
                    version = self.mutate(tid, version, "note", reason=message)
                self.mutate(tid, version, "reply", reason="The second booking still appears.", actor="customer")
