# Support Ticket Triage Dashboard

[![Portfolio Projects](https://img.shields.io/badge/Portfolio-Projects-2088FF?style=flat-square&logo=github&logoColor=white)](https://github.com/users/hanaanmir17/projects/2)
[![CI](https://github.com/hanaanmir17/ticket-triage-dashboard/actions/workflows/ci.yml/badge.svg)](https://github.com/hanaanmir17/ticket-triage-dashboard/actions/workflows/ci.yml)

A helpdesk-style support ticket triage tool built to mirror how a Technical
Support Engineer actually works a queue: intake tickets, get an automatic
urgency suggestion, track SLA countdowns against priority-based targets, and
keep a full activity timeline of every status change and note.

This is a portfolio project demonstrating real TSE/helpdesk workflows, not a
generic CRUD demo -- the priority scoring and SLA logic are the core of the
app and are both independently unit tested.

## Features

- **Ticket lifecycle management** -- create, view, update, and close tickets
  with subject, description, requester name/email, category (Network,
  Access/Auth, Application Bug, Billing, Other), status (New, In Progress,
  Waiting on Customer, Resolved, Closed), and priority (Low, Medium, High,
  Critical).
- **Auto-priority suggestion** -- a pure keyword-scoring function analyzes
  the subject + description text and suggests a priority (words like
  "down", "outage", "urgent", "cannot login", "production", "all users"
  push urgency up; routine/how-to language keeps it low). The suggestion is
  shown live while composing a new ticket and can always be overridden by
  the agent.
- **SLA countdowns** -- each priority has a target response time (Critical =
  1h, High = 4h, Medium = 1 business day, Low = 3 business days). Every open
  ticket shows a live, second-by-second countdown against its deadline, and
  is classified as on-track, at-risk (SLA window mostly used up), or
  breached (shown in red).
- **Activity timeline** -- every status change, priority override, and
  comment/note is timestamped and shown as an activity feed on the ticket
  detail page.
- **Dashboard / queue view** -- the open queue is sortable/filterable by
  status, priority, category, and SLA state, with a counts summary at the
  top (e.g. "3 breached, 5 at-risk, 12 on-track").
- **Search** -- simple keyword search across ticket subject and description.

## Tech stack

- Python 3.11
- Flask
- Flask-SQLAlchemy (SQLite)
- Tailwind CSS (via CDN) for the UI
- pytest for the test suite

## Project structure

```
ticket-triage-dashboard/
├── app/
│   ├── __init__.py          # application factory
│   ├── models.py             # Ticket / TimelineEntry models
│   ├── priority_scoring.py   # pure keyword-scoring function (no Flask/DB deps)
│   ├── sla.py                 # pure SLA deadline + breach-state calculations
│   ├── routes.py              # HTTP routes / views
│   └── templates/             # Jinja2 + Tailwind templates
├── tests/                     # pytest suite
├── seed.py                    # populates ~19 realistic example tickets
├── run.py                     # app entry point
├── requirements.txt
├── Dockerfile
└── .github/workflows/ci.yml   # runs pytest on push/PR
```

## Getting started

### 1. Set up a virtual environment and install dependencies

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 2. Seed the database with example tickets

```bash
python seed.py
```

This creates `tickets.db` with ~19 example tickets spanning every
status/priority/category combination, including tickets deliberately aged
so the dashboard shows breached, at-risk, and on-track SLA states as soon
as you open it.

### 3. Run the app

```bash
python run.py
```

Then open http://127.0.0.1:5000 in your browser.

### Running with Docker

```bash
docker build -t ticket-triage-dashboard .
docker run -p 5000:5000 ticket-triage-dashboard
```

## Running the tests

```bash
pytest -v
```

The suite covers:

- the priority-scoring function against critical-, high-, medium-, and
  low-sounding example ticket text
- the SLA deadline calculation for every priority level
- SLA breach / at-risk / on-track classification at explicit time offsets
  (no real-time waiting)
- ticket creation, status updates, and priority overrides via the Flask
  test client
- timeline recording for status changes and comments
- dashboard filtering, search, and SLA-count logic

## Design notes

- The priority scorer and SLA calculators live in their own modules with no
  Flask or database dependencies, so they can be tested (and reused) in
  complete isolation from the web layer.
- SLA "business day" targets (Medium = 1 business day, Low = 3 business
  days) are modeled as flat calendar-time windows (24h / 72h) rather than a
  full business calendar, keeping the math simple, pure, and fully
  testable with fixed datetimes.
- Once a ticket is Resolved or Closed, its SLA outcome is frozen at the
  moment it was resolved, so closing a ticket within SLA doesn't retroactively
  turn into a "breach" just because time keeps passing.

## Author

Hanaan Mir
