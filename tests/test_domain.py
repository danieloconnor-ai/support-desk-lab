import unittest
from domain import STATUSES, TRANSITIONS, change, text


class DomainTests(unittest.TestCase):
    def test_all_status_pairs(self):
        expected = {("new", "open"), ("open", "waiting_customer"), ("open", "resolved"),
                    ("waiting_customer", "open"), ("waiting_customer", "resolved"),
                    ("resolved", "open"), ("resolved", "closed")}
        self.assertEqual({(a, b) for a, targets in TRANSITIONS.items() for b in targets}, expected)
        for old in STATUSES:
            for new in STATUSES:
                with self.subTest(old=old, new=new):
                    ticket = dict(status=old, priority="normal", level=0)
                    if new in TRANSITIONS[old]:
                        self.assertEqual(change(ticket, "status", new, "Explanation")[0][:3], ("status", old, new))
                    else:
                        with self.assertRaises(ValueError):
                            change(ticket, "status", new, "Explanation")

    def test_escalation_and_priority(self):
        ticket = dict(status="open", priority="normal", level=0)
        self.assertEqual(len(change(ticket, "level", "1", "Reason")), 2)
        ticket.update(level=1, priority="high")
        with self.assertRaises(ValueError):
            change(ticket, "priority", "normal", "")
        with self.assertRaises(ValueError):
            change(ticket, "level", "2x", "")

    def test_reply_states(self):
        for status in STATUSES:
            ticket = dict(status=status, priority="normal", level=0)
            if status == "closed":
                with self.assertRaises(ValueError):
                    change(ticket, "reply", "", "Hello")
            else:
                changes = change(ticket, "reply", "", "Hello")
                self.assertEqual(len(changes), 2 if status in ("waiting_customer", "resolved") else 1)

    def test_required_summary_and_limits(self):
        with self.assertRaises(ValueError):
            change(dict(status="open", priority="normal", level=0), "status", "resolved", " ")
        for value in ("", " ", "x" * 11, None):
            with self.assertRaises(ValueError):
                text(value, "Example", 10)
