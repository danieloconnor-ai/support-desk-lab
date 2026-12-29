"""Ticket rules shared by storage and presentation."""
STATUSES = ("new", "open", "waiting_customer", "resolved", "closed")
PRIORITIES = ("low", "normal", "high", "urgent")
TRANSITIONS = {
    "new": ("open",),
    "open": ("waiting_customer", "resolved"),
    "waiting_customer": ("open", "resolved"),
    "resolved": ("open", "closed"),
    "closed": (),
}


def text(value, name, limit=1000):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > limit:
        raise ValueError(f"{name} must contain 1–{limit} characters")
    return value.strip()


def change(ticket, action, value, reason):
    """Return changed fields and their event visibility."""
    status, priority, level = ticket["status"], ticket["priority"], ticket["level"]
    if status == "closed":
        raise ValueError("Closed tickets cannot be changed")
    if action == "status":
        if value not in TRANSITIONS[status]:
            raise ValueError("That status transition is unavailable")
        if value == "resolved" or (status == "resolved" and value == "open"):
            text(reason, "Summary or reopening reason")
        return [("status", status, value, "public" if value == "resolved" else "internal")]
    if action == "priority":
        if value not in PRIORITIES or value == priority or (level and value in ("low", "normal")):
            raise ValueError("That priority is unavailable")
        return [("priority", priority, value, "internal")]
    if action == "level":
        if status not in ("open", "waiting_customer") or value not in ("0", "1", "2"):
            raise ValueError("Escalation is unavailable")
        new = int(value)
        if abs(new - level) != 1:
            raise ValueError("Change escalation one level at a time")
        changes = [("level", str(level), value, "internal")]
        if new and priority in ("low", "normal"):
            changes.append(("priority", priority, "high", "internal"))
        return changes
    if action in ("note", "reply"):
        changes = [(action, "", "", "internal" if action == "note" else "public")]
        if action == "reply" and status in ("waiting_customer", "resolved"):
            changes.append(("status", status, "open", "internal"))
        return changes
    raise ValueError("Unknown action")
