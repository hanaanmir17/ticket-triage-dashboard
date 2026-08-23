"""Ticket CRUD, status-change, and comment timeline tests via the Flask test client."""
import json

from app.models import Ticket, TimelineEntry


def create_ticket_via_form(client, **overrides):
    data = {
        "subject": "Cannot access shared drive",
        "description": "A user reports they cannot access the shared drive since this morning.",
        "requester_name": "Alex Rivera",
        "requester_email": "alex.rivera@example.com",
        "category": "Access/Auth",
        "priority": "",
    }
    data.update(overrides)
    return client.post("/tickets/new", data=data, follow_redirects=True)


def test_dashboard_loads(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert b"Support Ticket Triage Dashboard" in resp.data


def test_new_ticket_form_loads(client):
    resp = client.get("/tickets/new")
    assert resp.status_code == 200
    assert b"New Support Ticket" in resp.data


def test_create_ticket_via_form_persists_to_db(client, app):
    create_ticket_via_form(client)
    with app.app_context():
        ticket = Ticket.query.filter_by(subject="Cannot access shared drive").first()
        assert ticket is not None
        assert ticket.requester_name == "Alex Rivera"
        assert ticket.status == "New"


def test_create_ticket_missing_required_field_does_not_persist(client, app):
    resp = create_ticket_via_form(client, subject="")
    assert resp.status_code == 200
    with app.app_context():
        assert Ticket.query.count() == 0


def test_create_ticket_records_created_timeline_entry(client, app):
    create_ticket_via_form(client)
    with app.app_context():
        ticket = Ticket.query.first()
        entries = ticket.timeline_entries.all()
        assert len(entries) == 1
        assert entries[0].entry_type == "created"


def test_create_ticket_uses_auto_suggested_priority_when_not_overridden(client, app):
    create_ticket_via_form(
        client,
        subject="Production outage - all users affected",
        description="Production is completely down for all users, this is an emergency outage.",
    )
    with app.app_context():
        ticket = Ticket.query.filter_by(subject="Production outage - all users affected").first()
        assert ticket.priority == "Critical"
        assert ticket.suggested_priority == "Critical"


def test_create_ticket_respects_agent_priority_override(client, app):
    create_ticket_via_form(
        client,
        subject="How do I export a report",
        description="Just a routine question, no rush.",
        priority="High",
    )
    with app.app_context():
        ticket = Ticket.query.filter_by(subject="How do I export a report").first()
        assert ticket.suggested_priority == "Low"
        assert ticket.priority == "High"


def test_create_ticket_via_json_api(client, app):
    resp = client.post(
        "/api/tickets",
        data=json.dumps(
            {
                "subject": "All users cannot log in - production down",
                "description": "This is an emergency, complete outage affecting the entire company.",
                "requester_name": "Jamie Fox",
                "requester_email": "jamie.fox@example.com",
                "category": "Access/Auth",
            }
        ),
        content_type="application/json",
    )
    assert resp.status_code == 201
    payload = resp.get_json()
    assert payload["priority"] == "Critical"
    assert payload["suggested_priority"] == "Critical"

    with app.app_context():
        ticket = Ticket.query.get(payload["id"])
        assert ticket is not None
        assert ticket.requester_name == "Jamie Fox"


def test_create_ticket_via_json_api_missing_fields_returns_400(client):
    resp = client.post("/api/tickets", data=json.dumps({}), content_type="application/json")
    assert resp.status_code == 400


def test_priority_preview_endpoint(client):
    resp = client.post(
        "/api/priority-preview",
        data=json.dumps({"subject": "Urgent", "description": "Production is down for all users."}),
        content_type="application/json",
    )
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["priority"] == "Critical"
    assert "matches" in payload


def test_ticket_detail_page_loads(client):
    create_ticket_via_form(client)
    resp = client.get("/tickets/1")
    assert resp.status_code == 200
    assert b"Cannot access shared drive" in resp.data


def test_ticket_detail_404_for_missing_ticket(client):
    resp = client.get("/tickets/999")
    assert resp.status_code == 404


def test_update_status_changes_ticket_and_records_timeline(client, app):
    create_ticket_via_form(client)
    resp = client.post("/tickets/1/status", data={"status": "In Progress"}, follow_redirects=True)
    assert resp.status_code == 200

    with app.app_context():
        ticket = Ticket.query.get(1)
        assert ticket.status == "In Progress"
        entries = ticket.timeline_entries.filter_by(entry_type="status_change").all()
        assert len(entries) == 1
        assert "New to In Progress" in entries[0].content


def test_update_status_to_resolved_sets_resolved_at(client, app):
    create_ticket_via_form(client)
    client.post("/tickets/1/status", data={"status": "Resolved"}, follow_redirects=True)
    with app.app_context():
        ticket = Ticket.query.get(1)
        assert ticket.status == "Resolved"
        assert ticket.resolved_at is not None


def test_reopening_a_resolved_ticket_clears_resolved_at(client, app):
    create_ticket_via_form(client)
    client.post("/tickets/1/status", data={"status": "Resolved"}, follow_redirects=True)
    client.post("/tickets/1/status", data={"status": "In Progress"}, follow_redirects=True)
    with app.app_context():
        ticket = Ticket.query.get(1)
        assert ticket.resolved_at is None


def test_update_status_invalid_value_is_ignored(client, app):
    create_ticket_via_form(client)
    client.post("/tickets/1/status", data={"status": "Not A Real Status"}, follow_redirects=True)
    with app.app_context():
        ticket = Ticket.query.get(1)
        assert ticket.status == "New"


def test_update_priority_overrides_and_records_timeline(client, app):
    create_ticket_via_form(client)
    client.post("/tickets/1/priority", data={"priority": "Critical"}, follow_redirects=True)
    with app.app_context():
        ticket = Ticket.query.get(1)
        assert ticket.priority == "Critical"
        entries = ticket.timeline_entries.filter_by(entry_type="priority_change").all()
        assert len(entries) == 1


def test_add_comment_appears_in_timeline(client, app):
    create_ticket_via_form(client)
    resp = client.post(
        "/tickets/1/comment",
        data={"author": "Support Agent", "content": "Reached out to the user for more details."},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"Reached out to the user for more details." in resp.data

    with app.app_context():
        ticket = Ticket.query.get(1)
        comments = ticket.timeline_entries.filter_by(entry_type="comment").all()
        assert len(comments) == 1
        assert comments[0].author == "Support Agent"


def test_add_empty_comment_is_rejected(client, app):
    create_ticket_via_form(client)
    client.post("/tickets/1/comment", data={"author": "Agent", "content": "   "}, follow_redirects=True)
    with app.app_context():
        ticket = Ticket.query.get(1)
        comments = ticket.timeline_entries.filter_by(entry_type="comment").all()
        assert len(comments) == 0


def test_multiple_timeline_entries_are_ordered_by_time(client, app):
    create_ticket_via_form(client)
    client.post("/tickets/1/comment", data={"author": "Agent", "content": "First note"}, follow_redirects=True)
    client.post("/tickets/1/status", data={"status": "In Progress"}, follow_redirects=True)
    client.post("/tickets/1/comment", data={"author": "Agent", "content": "Second note"}, follow_redirects=True)

    with app.app_context():
        ticket = Ticket.query.get(1)
        entries = ticket.timeline_entries.order_by(TimelineEntry.created_at.asc(), TimelineEntry.id.asc()).all()
        types = [e.entry_type for e in entries]
        assert types == ["created", "comment", "status_change", "comment"]
