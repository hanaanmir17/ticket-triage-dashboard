"""Tests for the dashboard queue view: filtering, search, and SLA counts."""
from datetime import datetime, timedelta

from app import db
from app.models import Ticket
from app.routes import compute_open_queue_counts


def make_ticket(subject="Test ticket", description="Test description", category="Network",
                 status="New", priority="Medium", created_at=None, requester_name="Req Name",
                 requester_email="req@example.com"):
    ticket = Ticket(
        subject=subject,
        description=description,
        requester_name=requester_name,
        requester_email=requester_email,
        category=category,
        status=status,
        priority=priority,
        created_at=created_at or datetime.utcnow(),
        updated_at=created_at or datetime.utcnow(),
    )
    db.session.add(ticket)
    db.session.commit()
    return ticket


def test_dashboard_default_shows_only_open_tickets(client, app):
    with app.app_context():
        make_ticket(subject="Open one", status="New")
        make_ticket(subject="Closed one", status="Closed")

    resp = client.get("/")
    assert b"Open one" in resp.data
    assert b"Closed one" not in resp.data


def test_dashboard_status_all_shows_closed_tickets_too(client, app):
    with app.app_context():
        make_ticket(subject="Open two", status="New")
        make_ticket(subject="Closed two", status="Closed")

    resp = client.get("/?status=All")
    assert b"Open two" in resp.data
    assert b"Closed two" in resp.data


def test_dashboard_filter_by_specific_status(client, app):
    with app.app_context():
        make_ticket(subject="In progress ticket", status="In Progress")
        make_ticket(subject="Waiting ticket", status="Waiting on Customer")

    resp = client.get("/?status=In Progress")
    assert b"In progress ticket" in resp.data
    assert b"Waiting ticket" not in resp.data


def test_dashboard_filter_by_priority(client, app):
    with app.app_context():
        make_ticket(subject="Critical priority ticket", priority="Critical")
        make_ticket(subject="Low priority ticket", priority="Low")

    resp = client.get("/?priority=Critical")
    assert b"Critical priority ticket" in resp.data
    assert b"Low priority ticket" not in resp.data


def test_dashboard_filter_by_category(client, app):
    with app.app_context():
        make_ticket(subject="Billing category ticket", category="Billing")
        make_ticket(subject="Network category ticket", category="Network")

    resp = client.get("/?category=Billing")
    assert b"Billing category ticket" in resp.data
    assert b"Network category ticket" not in resp.data


def test_dashboard_search_matches_subject(client, app):
    with app.app_context():
        make_ticket(subject="VPN connectivity failure", description="unrelated text")
        make_ticket(subject="Something else entirely", description="other text")

    resp = client.get("/?q=VPN")
    assert b"VPN connectivity failure" in resp.data
    assert b"Something else entirely" not in resp.data


def test_dashboard_search_matches_description(client, app):
    with app.app_context():
        make_ticket(subject="Generic subject one", description="mentions the payment gateway explicitly")
        make_ticket(subject="Generic subject two", description="completely unrelated content")

    resp = client.get("/?q=payment gateway")
    assert b"Generic subject one" in resp.data
    assert b"Generic subject two" not in resp.data


def test_dashboard_filter_by_sla_state_breached(client, app):
    with app.app_context():
        # Critical target is 1h -- created 2h ago is breached.
        make_ticket(subject="Breached critical", priority="Critical", created_at=datetime.utcnow() - timedelta(hours=2))
        # Fresh Critical ticket is on_track.
        make_ticket(subject="Fresh critical", priority="Critical", created_at=datetime.utcnow())

    resp = client.get("/?sla_state=breached")
    assert b"Breached critical" in resp.data
    assert b"Fresh critical" not in resp.data


def test_dashboard_counts_reflect_open_queue_regardless_of_filters(client, app):
    with app.app_context():
        make_ticket(subject="Breached one", priority="Critical", created_at=datetime.utcnow() - timedelta(hours=2))
        make_ticket(subject="At risk one", priority="Critical", created_at=datetime.utcnow() - timedelta(minutes=55))
        make_ticket(subject="On track one", priority="Critical", created_at=datetime.utcnow())
        # Closed tickets should not affect open-queue counts even if aged past SLA.
        make_ticket(subject="Closed breached", priority="Critical", status="Closed",
                    created_at=datetime.utcnow() - timedelta(hours=10))

        counts = compute_open_queue_counts()
        assert counts == {"breached": 1, "at_risk": 1, "on_track": 1}

    # Filtering the visible table to Low priority (matches none of the seeded
    # tickets) should not change the top summary counts, since those always
    # reflect the whole open queue.
    resp = client.get("/?priority=Low")
    assert resp.status_code == 200
    assert b"1 breached, 1 at-risk, 1 on-track" in resp.data


def test_dashboard_no_matches_shows_empty_state(client, app):
    with app.app_context():
        make_ticket(subject="Some ticket", category="Network")

    resp = client.get("/?category=Billing")
    assert b"No tickets match these filters." in resp.data


def test_dashboard_combines_multiple_filters(client, app):
    with app.app_context():
        make_ticket(subject="Matches both filters", category="Billing", priority="High")
        make_ticket(subject="Wrong category", category="Network", priority="High")
        make_ticket(subject="Wrong priority", category="Billing", priority="Low")

    resp = client.get("/?category=Billing&priority=High")
    assert b"Matches both filters" in resp.data
    assert b"Wrong category" not in resp.data
    assert b"Wrong priority" not in resp.data


def test_resolved_ticket_keeps_its_sla_result_on_the_dashboard(client, app):
    created = datetime.utcnow() - timedelta(days=2)
    with app.app_context():
        ticket = make_ticket(subject="Fixed in time", status="Resolved", priority="High", created_at=created)
        ticket.resolved_at = created + timedelta(hours=1)
        db.session.commit()

    assert b"Fixed in time" in client.get("/?status=Resolved&sla_state=on_track").data
    assert b"Fixed in time" not in client.get("/?status=Resolved&sla_state=breached").data
