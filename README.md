# Support Desk Lab

A local support operations demonstration for customer-facing technology roles. Review a prioritised queue, investigate a ticket, escalate an incident and communicate with a customer while preserving a durable history.

**Highlights** · Responsive queue filters · SQLite transactions · Conflict detection · Customer-safe history

**Quick start** · `python3 -B web.py` · Open http://127.0.0.1:8765

![Support queue with prioritised fictional tickets](docs/support-queue.png)

## Explore

Open **Demo guide** in the app for a three-minute walkthrough. The queue supports urgent, open and waiting filters. Screenshots below show the local interface with fictional data.

## Start the demo

Requires Python 3.10+ and no third-party Python packages.

```sh
python3 -B web.py
```

Open http://127.0.0.1:8765. The first run creates `support-demo.sqlite3` with 12 fictional tickets. Use `--port 8766` to choose another port and `--db /path/to/new.sqlite3` for a separate database. Stop with Ctrl+C. To start with a fresh example, choose a new database path.

## Three-minute walkthrough

1. Select **Urgent** in the queue, then open **Portal unavailable**. Explain why the queue sorts active tickets by priority.
2. Add an internal note or change the escalation level. Explain who needs the information and why.
3. Preview the customer view. Internal notes and escalation details are excluded from its history query.
4. Add a customer reply in that view. Return to the agent view and inspect the history.
5. Open the same ticket in two tabs. Save one change, then submit the older form. The second submission receives a conflict and preserves the entered message.

### Ticket workspace

![Agent ticket workspace with history and actions](docs/ticket-workspace.png)

## Design

```mermaid
flowchart LR
    A[Agent or simulated customer] --> B[Local HTTP interface]
    B --> C[Ticket rules]
    C --> D[SQLite transaction]
    D --> E[Ticket and immutable history]
```

- `domain.py` defines allowed transitions and escalation rules.
- `store.py` owns SQLite transactions, version checks, duplicate creation protection and append-only events.
- `web.py` renders semantic HTML and handles local HTTP forms. `style.css` supplies the responsive layout.
- `tests/` covers domain rules, storage, HTTP journeys, security controls and local read performance.
- `browser_check.py` checks responsive pages and basic keyboard focus in isolated headless Chrome.

A write takes a SQLite write lock, checks the submitted version, applies the rule and records events in the same transaction. A stale version returns HTTP 409. Repeated ticket creation with the same submission identifier and payload returns the original ticket. Reusing that identifier with different content is rejected.

| Current status | Allowed next status |
| --- | --- |
| New | Open |
| Open | Waiting customer, Resolved |
| Waiting customer | Open, Resolved |
| Resolved | Open, Closed |
| Closed | None |

Escalation is a separate level from 0 to 2. Moving above level 0 raises a low or normal priority to high. A customer reply reopens a waiting or resolved ticket. Resolution and reopening require an explanation.

## Verify

```sh
python3 -B -m unittest discover -v
```

For the six-suite runner, if Test Agent is installed:

```sh
"$HOME/Desktop/Test Agent/test-agent" "$PWD" --report test-report.json
```

The optional browser check requires Chrome. Set `CHROME_BIN` to the Chrome executable if it differs from the macOS default.

```sh
python3 -B browser_check.py
```

Use `python3 -B browser_check.py --capture` to refresh the queue image. The browser check starts an isolated temporary server and Chrome profile and removes them after the run. See [verification notes](docs/verification.md) for recorded checks and limits.

## Security and scope

This is a loopback-only simulation with fictional data. Agent and customer views are selectable previews. There is no authentication, tenant isolation or real customer access control. Do not expose the server to a network or enter real customer information. The server checks Host and Origin, requires a per-process CSRF token on POST, limits request size, escapes HTML and uses parameterised SQL. A production service needs identity, authorisation, operational monitoring, backups and a security review.

## Interview discussion

Explain a customer issue in plain language, identify the affected users and the next update, then demonstrate the escalation. Describe the trade-off of SQLite's single-writer model and how version checks protect a colleague's edits. The example was developed with AI assistance. Reproduce and explain the behaviour in your own walkthrough.
