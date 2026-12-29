"""Loopback-only support desk demonstration."""
import argparse
import hmac
import secrets
from datetime import datetime, timezone
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from domain import TRANSITIONS, PRIORITIES
from store import Store, Conflict, Missing

CSS = Path(__file__).with_name("style.css")
TOKEN = secrets.token_urlsafe(32)


def e(value):
    return escape(str(value), quote=True)


def label(value):
    return str(value).replace("_", " ").title()


def page(title, body, view="agent"):
    queue_current = ' aria-current="page"' if title == "Support queue" else ""
    guide_current = ' aria-current="page"' if title == "Demo guide" else ""
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{e(title)} | Support Desk Lab</title><link rel="stylesheet" href="/style.css"></head>
    <body class="sd-root"><a class="skip" href="#main">Skip to content</a>
    <header><div class="bar"><a class="brand" href="/" aria-label="Support Desk Lab home">
    <svg class="brand-icon" viewBox="0 0 40 40" aria-hidden="true"><rect width="40" height="40" rx="11" fill="#307dd5"/>
    <path d="M10 12h20v13H19l-5 4v-4h-4z" fill="none" stroke="white" stroke-width="2.3" stroke-linejoin="round"/>
    <path d="M15 17h10m-10 4h7" stroke="white" stroke-width="2" stroke-linecap="round"/></svg>
    <span class="brand-name">Support Desk <b>Lab</b><small>Service operations</small></span></a>
    <nav class="top-nav" aria-label="Workspace navigation"><a href="/"{queue_current}>Queue</a>
    <a href="/guide"{guide_current}>Demo guide</a></nav><span class="tag">Local simulation</span></div></header>
    <main id="main">{body}</main><footer>Support Desk Lab · Fictional data · Simulated views</footer></body></html>"""


def display_time(value):
    try:
        return datetime.fromisoformat(value).astimezone(timezone.utc).strftime("%d %b %Y · %H:%M UTC")
    except ValueError:
        return value


def hidden(name, value):
    return f'<input type="hidden" name="{e(name)}" value="{e(value)}">'


def form(action, fields, button, version=None, kind=None, view="agent"):
    controls = hidden("csrf", TOKEN)
    if version is not None:
        controls += hidden("version", version)
    if kind:
        controls += hidden("action", kind)
    controls += hidden("view", view)
    return f'<form method="post" action="{e(action)}">{controls}{fields}<button>{e(button)}</button></form>'


def area(name, title, value="", limit=1000):
    return f'<label>{e(title)}<textarea name="{e(name)}" maxlength="{limit}" required>{e(value)}</textarea></label>'


def select(name, title, options):
    opts = "".join(f'<option value="{e(v)}">{e(label(v))}</option>' for v in options)
    return f'<label>{e(title)}<select name="{e(name)}" required>{opts}</select></label>'


def badge(value):
    return f'<span class="badge {e(value)}">{e(label(value))}</span>'


def dashboard(store, queue="all"):
    tickets = sorted(store.list(), key=lambda t: (
        t["status"] in ("resolved", "closed"),
        -PRIORITIES.index(t["priority"]), t["id"]))
    counts = [(s, sum(t["status"] == s for t in tickets)) for s in ("new", "open", "waiting_customer", "resolved", "closed")]
    metrics = "".join(f'<div class="metric"><strong>{n}</strong><span>{e(label(s))}</span></div>' for s, n in counts)
    filters = (("all", "All tickets"), ("urgent", "Urgent"), ("open", "Open"), ("waiting_customer", "Waiting"))
    if queue == "urgent":
        visible = [t for t in tickets if t["priority"] == "urgent" and t["status"] not in ("resolved", "closed")]
    elif queue in ("open", "waiting_customer"):
        visible = [t for t in tickets if t["status"] == queue]
    else:
        visible = tickets
    tabs = "".join(f'<a class="filter" href="/?queue={key}"'
                   + (' aria-current="page"' if queue == key else '')
                   + f'>{name}</a>' for key, name in filters)
    cards = "".join(f"""<li class="card {e(t['priority'])}"><div class="eyebrow">TICKET #{t['id']:03d} · {e(t['customer'])}</div>
        <h3><a href="/ticket/{t['id']}">{e(t['subject'])}</a></h3>
        <div class="badges">{badge(t['status'])}{badge(t['priority'])}</div></li>""" for t in visible)
    create = form("/create", '<label>Customer name<input name="customer" maxlength="80" required></label>'
                  '<label>Subject<input name="subject" maxlength="120" required></label>' + area("body", "Description")
                  + hidden("submission", secrets.token_urlsafe(24)), "Create ticket")
    return page("Support queue", f"""<div class="queue-intro"><div class="intro"><p class="hero-label">Customer operations / Agent view</p>
    <h1>Support queue</h1><p>Prioritise incoming issues, manage escalations and keep customers informed.</p></div>
    <a class="primary-link" href="#create-ticket">Create ticket <span aria-hidden="true">→</span></a></div>
    <section aria-label="Queue overview" class="metrics">{metrics}</section>
    <section><div class="queue-heading"><h2>Tickets</h2><span class="result-count">{len(visible)} shown</span></div>
    <nav class="filters" aria-label="Filter tickets">{tabs}</nav>
    <ul class="grid">{cards or '<li>No tickets match this filter.</li>'}</ul></section>
    <section class="panel" id="create-ticket"><h2>Create a fictional ticket</h2>{create}</section>""")


def guide():
    return page("Demo guide", """<div class="queue-intro"><div class="intro"><p class="hero-label">Portfolio walkthrough</p>
    <h1>Demo guide</h1><p>Explore a fictional support workflow in three minutes.</p></div>
    <a class="primary-link" href="/">Open queue <span aria-hidden="true">→</span></a></div>
    <section class="panel guide"><h2>Walk through a ticket</h2><ol>
    <li><strong>Prioritise.</strong> In the <a href="/?queue=urgent">urgent queue</a>, open Portal unavailable and explain the impact.</li>
    <li><strong>Escalate.</strong> Change the escalation level with a reason. The history records the change.</li>
    <li><strong>Communicate.</strong> Preview the customer view and compare its history with the agent view.</li>
    <li><strong>Handle a conflict.</strong> Open a ticket in two tabs. Save a change in one, then submit the older form in the other.</li>
    </ol></section><section class="panel guide"><h2>How it works</h2>
    <p>Local HTTP forms call shared ticket rules. SQLite stores the ticket and its immutable history in one transaction.</p>
    <p>Customer and agent views are simulated. This demo has no authentication or tenant access control.</p></section>""")


def detail(store, tid, view):
    t, events = store.get(tid, public=view == "customer")
    path = f"/ticket/{tid}"
    history = "".join(f"""<li><div class="eyebrow">{e(display_time(ev['created_at']))} · {e(ev['actor'])} · {e(ev['visibility'])}</div>
        <strong>{e({'created': 'Ticket created', 'level': 'Escalation'}.get(ev['kind'], label(ev['kind'])))}</strong>
        <p>{e(label(ev['before_value'])) + ' → ' if ev['before_value'] else ''}{e(label(ev['after_value'])) if ev['kind'] != 'created' else ''}</p>
        <p class="message">{e(ev['body'])}</p></li>""" for ev in events)
    actions = ""
    if t["status"] != "closed":
        if view == "customer":
            actions = form(path, area("reason", "Customer reply"), "Add reply", t["version"], "reply", view)
        else:
            opts = TRANSITIONS[t["status"]]
            if opts:
                actions += form(path, select("value", "Next status", opts) + area("reason", "Reason or resolution summary", limit=1000).replace(" required", ""),
                                "Change status", t["version"], "status")
            priorities = [p for p in PRIORITIES if p != t["priority"] and (not t["level"] or p in ("high", "urgent"))]
            if priorities:
                actions += form(path, select("value", "Priority", priorities), "Change priority", t["version"], "priority")
            if t["status"] in ("open", "waiting_customer"):
                levels = [str(x) for x in range(3) if abs(x - t["level"]) == 1]
                actions += form(path, select("value", "Escalation level", levels) + area("reason", "Escalation reason"),
                                "Update escalation", t["version"], "level")
            actions += form(path, area("reason", "Internal note"), "Add note", t["version"], "note")
    nav = f'<a href="{path}?view=customer">Preview customer view</a>' if view == "agent" else f'<a href="{path}">Return to agent view</a>'
    return page(t["subject"], f"""<nav><a href="/">← Support queue</a> · {nav}</nav>
    <div class="intro"><p class="eyebrow">Ticket #{tid:03d} · {e(view)} view</p><h1>{e(t['subject'])}</h1>
    <p>{e(t['customer'])}</p><div class="badges">{badge(t['status'])}
    {badge(t['priority']) if view == 'agent' else ''}</div></div>
    <div class="layout"><section class="panel"><h2>History</h2><ol class="history">{history}</ol></section>
    <section class="panel"><h2>{'Agent actions' if view == 'agent' else 'Customer reply'}</h2>
    {actions or '<p>This ticket is closed.</p>'}</section></div>""", view)


class Handler(BaseHTTPRequestHandler):
    server_version = "SupportDeskLab"
    timeout = 10

    def log_message(self, *args):
        pass

    def send(self, status, body, content_type="text/html; charset=utf-8", location=None):
        data = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        if location:
            self.send_header("Location", location)
        self.end_headers()
        self.wfile.write(data)

    def error_page(self, status, message, retained=""):
        self.send(status, page("Error", f'<section class="panel"><h1>Error</h1><p role="alert">{e(message)}</p>'
                               + (f'<p>Your entry</p><pre>{e(retained)}</pre>' if retained else '')
                               + '<p>Return to the ticket and reload before retrying.</p><a href="/">Support queue</a></section>'))

    def permitted(self):
        port = self.server.server_address[1]
        host = self.headers.get("Host", "")
        allowed = {f"127.0.0.1:{port}", f"localhost:{port}"}
        if host not in allowed or (self.headers.get("Origin") is not None and self.headers["Origin"] != "http://" + host):
            self.error_page(403, "Unexpected host or origin")
            return False
        return True

    def do_GET(self):
        if not self.permitted():
            return
        url = urlsplit(self.path)
        if url.path == "/style.css":
            self.send(200, CSS.read_text(), "text/css; charset=utf-8")
        elif url.path == "/guide":
            self.send(200, guide())
        elif url.path == "/":
            queue = parse_qs(url.query).get("queue", ["all"])[0]
            if queue not in ("all", "urgent", "open", "waiting_customer"):
                self.error_page(400, "Unknown queue filter")
                return
            self.send(200, dashboard(self.server.store, queue))
        elif url.path.startswith("/ticket/") and len(url.path[8:]) <= 10 and url.path[8:].isascii() and url.path[8:].isdigit():
            view = parse_qs(url.query).get("view", ["agent"])[0]
            if view not in ("agent", "customer"):
                self.error_page(400, "Unknown view")
                return
            try:
                self.send(200, detail(self.server.store, int(url.path[8:]), view))
            except Missing:
                self.error_page(404, "Ticket not found")
        else:
            self.error_page(404, "Page not found")

    def do_POST(self):
        if not self.permitted():
            return
        length = self.headers.get("Content-Length")
        if length is None:
            self.error_page(411, "Content-Length required")
            return
        if not length.isdigit() or len(length) > 8:
            self.error_page(400, "Invalid Content-Length")
            return
        if int(length) > 65536:
            self.error_page(413, "Request too large")
            return
        if self.headers.get_content_type() != "application/x-www-form-urlencoded":
            self.error_page(415, "Expected form data")
            return
        try:
            raw = self.rfile.read(int(length)).decode("utf-8")
            parsed = parse_qs(raw, keep_blank_values=True, max_num_fields=20)
            if any(len(v) != 1 for v in parsed.values()):
                raise ValueError("Duplicate form fields")
            f = {k: v[0] for k, v in parsed.items()}
            if not hmac.compare_digest(f.get("csrf", "").encode(), TOKEN.encode()):
                self.error_page(403, "Form expired. Reload the page.")
                return
            path = urlsplit(self.path).path
            if path == "/create":
                tid = self.server.store.create(f.get("submission"), f.get("subject"), f.get("customer"), f.get("body"))
                location = f"/ticket/{tid}"
            elif path.startswith("/ticket/") and len(path[8:]) <= 10 and path[8:].isascii() and path[8:].isdigit():
                tid = int(path[8:])
                view = f.get("view", "agent")
                if view not in ("agent", "customer"):
                    raise ValueError("Unknown view")
                self.server.store.mutate(tid, int(f.get("version", "")), f.get("action"), f.get("value", ""),
                                         f.get("reason", ""), view)
                location = f"/ticket/{tid}?view={view}"
            else:
                self.error_page(404, "Page not found")
                return
            self.send(303, "", location=location)
        except Conflict as exc:
            self.error_page(409, str(exc), f.get("reason", ""))
        except Missing:
            self.error_page(404, "Ticket not found")
        except (ValueError, UnicodeError) as exc:
            self.error_page(422, str(exc), f.get("reason", "") if "f" in locals() else "")


def make_server(path, port=0, seed=True):
    store = Store(path)
    if seed:
        store.seed()
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.store = store
    return server


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--db", default="support-demo.sqlite3")
    args = parser.parse_args()
    with make_server(args.db, args.port) as server:
        print(f"Support Desk Lab: http://127.0.0.1:{server.server_address[1]}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
