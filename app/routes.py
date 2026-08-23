"""HTTP routes for the Support Ticket Triage Dashboard."""
from datetime import datetime

from flask import Blueprint, flash, jsonify, redirect, render_template, request, url_for

from app import db
from app.models import (
    CATEGORIES,
    CLOSED_STATUSES,
    ENTRY_COMMENT,
    ENTRY_CREATED,
    ENTRY_PRIORITY_CHANGE,
    ENTRY_STATUS_CHANGE,
    PRIORITIES,
    STATUSES,
    Ticket,
    TimelineEntry,
)
from app.priority_scoring import score_priority
from app.sla import get_sla_deadline, get_sla_state, get_time_remaining

bp = Blueprint("main", __name__)

SLA_ORDER = {"breached": 0, "at_risk": 1, "on_track": 2}
PRIORITY_SEVERITY = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}


def _effective_now(ticket: Ticket) -> datetime:
    """The clock a ticket's SLA should be judged against.

    Open tickets are judged against wall-clock "now". Once a ticket is
    resolved/closed its SLA outcome is frozen at the moment it was
    resolved, so a ticket someone closed within SLA yesterday doesn't
    silently become "breached" today just because time kept moving.
    """
    if ticket.status in CLOSED_STATUSES and ticket.resolved_at:
        return ticket.resolved_at
    return datetime.utcnow()


def _enrich(ticket: Ticket, now=None):
    """Bundle a ticket with its computed SLA state/deadline/remaining time."""
    effective_now = now or _effective_now(ticket)
    return {
        "ticket": ticket,
        "sla_state": get_sla_state(ticket.priority, ticket.created_at, effective_now),
        "sla_deadline": get_sla_deadline(ticket.priority, ticket.created_at),
        "sla_remaining": get_time_remaining(ticket.priority, ticket.created_at, effective_now),
    }


def compute_open_queue_counts():
    """Breached / at-risk / on-track counts across the whole open queue."""
    open_tickets = Ticket.query.filter(~Ticket.status.in_(CLOSED_STATUSES)).all()
    now = datetime.utcnow()
    counts = {"breached": 0, "at_risk": 0, "on_track": 0}
    for ticket in open_tickets:
        state = get_sla_state(ticket.priority, ticket.created_at, now)
        counts[state] += 1
    return counts


def apply_filters(query, *, status="", priority="", category="", q=""):
    """Apply the shared status/priority/category/search filters to a query."""
    if not status:
        query = query.filter(~Ticket.status.in_(CLOSED_STATUSES))
    elif status != "All":
        query = query.filter(Ticket.status == status)

    if priority:
        query = query.filter(Ticket.priority == priority)

    if category:
        query = query.filter(Ticket.category == category)

    if q:
        like = f"%{q}%"
        query = query.filter(
            db.or_(Ticket.subject.ilike(like), Ticket.description.ilike(like))
        )

    return query


@bp.route("/")
def dashboard():
    q = request.args.get("q", "").strip()
    status_filter = request.args.get("status", "")
    priority_filter = request.args.get("priority", "")
    category_filter = request.args.get("category", "")
    sla_filter = request.args.get("sla_state", "")

    counts = compute_open_queue_counts()

    query = apply_filters(
        Ticket.query, status=status_filter, priority=priority_filter, category=category_filter, q=q
    )
    tickets = query.order_by(Ticket.created_at.desc()).all()

    now = datetime.utcnow()
    enriched = [_enrich(t, now) for t in tickets]

    if sla_filter:
        enriched = [e for e in enriched if e["sla_state"] == sla_filter]

    enriched.sort(
        key=lambda e: (
            SLA_ORDER.get(e["sla_state"], 3),
            PRIORITY_SEVERITY.get(e["ticket"].priority, 4),
            -e["ticket"].created_at.timestamp(),
        )
    )

    return render_template(
        "dashboard.html",
        tickets=enriched,
        counts=counts,
        total_open=sum(counts.values()),
        categories=CATEGORIES,
        statuses=STATUSES,
        priorities=PRIORITIES,
        filters={
            "q": q,
            "status": status_filter,
            "priority": priority_filter,
            "category": category_filter,
            "sla_state": sla_filter,
        },
    )


@bp.route("/tickets/new", methods=["GET", "POST"])
def new_ticket():
    if request.method == "POST":
        subject = request.form.get("subject", "").strip()
        description = request.form.get("description", "").strip()
        requester_name = request.form.get("requester_name", "").strip()
        requester_email = request.form.get("requester_email", "").strip()
        category = request.form.get("category") or "Other"
        priority_override = request.form.get("priority", "").strip()

        if not subject or not description or not requester_name or not requester_email:
            flash("Subject, description, requester name, and email are all required.", "error")
            return render_template(
                "new_ticket.html", categories=CATEGORIES, priorities=PRIORITIES, form=request.form
            )

        result = score_priority(f"{subject} {description}")
        final_priority = priority_override if priority_override in PRIORITIES else result.priority

        ticket = Ticket(
            subject=subject,
            description=description,
            requester_name=requester_name,
            requester_email=requester_email,
            category=category if category in CATEGORIES else "Other",
            status="New",
            priority=final_priority,
            suggested_priority=result.priority,
            suggested_score=result.score,
        )
        db.session.add(ticket)
        db.session.flush()

        note = f"Ticket created. Auto-suggested priority: {result.priority} (score {result.score})."
        if final_priority != result.priority:
            note += f" Agent set priority to {final_priority}."
        db.session.add(
            TimelineEntry(ticket_id=ticket.id, entry_type=ENTRY_CREATED, content=note, author=requester_name)
        )
        db.session.commit()

        flash(f"Ticket #{ticket.id} created. Suggested priority: {result.priority}.", "success")
        return redirect(url_for("main.ticket_detail", ticket_id=ticket.id))

    return render_template("new_ticket.html", categories=CATEGORIES, priorities=PRIORITIES, form={})


@bp.route("/api/priority-preview", methods=["POST"])
def api_priority_preview():
    """Preview what priority a piece of text would suggest, without saving anything."""
    data = request.get_json(silent=True) or {}
    text = f"{data.get('subject', '')} {data.get('description', '')}"
    result = score_priority(text)
    return jsonify(result.as_dict())


@bp.route("/api/tickets", methods=["POST"])
def api_create_ticket():
    """Create a ticket via JSON API (used by scripts/curl, mirrors the HTML form)."""
    data = request.get_json(silent=True) or {}

    subject = (data.get("subject") or "").strip()
    description = (data.get("description") or "").strip()
    requester_name = (data.get("requester_name") or "").strip()
    requester_email = (data.get("requester_email") or "").strip()
    category = data.get("category") or "Other"
    priority_override = data.get("priority")

    if not subject or not description or not requester_name or not requester_email:
        return jsonify({"error": "subject, description, requester_name, requester_email are required"}), 400

    result = score_priority(f"{subject} {description}")
    final_priority = priority_override if priority_override in PRIORITIES else result.priority

    ticket = Ticket(
        subject=subject,
        description=description,
        requester_name=requester_name,
        requester_email=requester_email,
        category=category if category in CATEGORIES else "Other",
        status="New",
        priority=final_priority,
        suggested_priority=result.priority,
        suggested_score=result.score,
    )
    db.session.add(ticket)
    db.session.flush()

    note = f"Ticket created via API. Auto-suggested priority: {result.priority} (score {result.score})."
    db.session.add(
        TimelineEntry(ticket_id=ticket.id, entry_type=ENTRY_CREATED, content=note, author=requester_name)
    )
    db.session.commit()

    return (
        jsonify(
            {
                "id": ticket.id,
                "subject": ticket.subject,
                "priority": ticket.priority,
                "suggested_priority": result.priority,
                "suggested_score": result.score,
                "status": ticket.status,
            }
        ),
        201,
    )


@bp.route("/tickets/<int:ticket_id>")
def ticket_detail(ticket_id):
    ticket = Ticket.query.get_or_404(ticket_id)
    enriched = _enrich(ticket)
    timeline = ticket.timeline_entries.order_by(TimelineEntry.created_at.desc()).all()

    return render_template(
        "ticket_detail.html",
        ticket=ticket,
        sla_state=enriched["sla_state"],
        sla_deadline=enriched["sla_deadline"],
        sla_remaining=enriched["sla_remaining"],
        timeline=timeline,
        statuses=STATUSES,
        priorities=PRIORITIES,
        categories=CATEGORIES,
    )


@bp.route("/tickets/<int:ticket_id>/status", methods=["POST"])
def update_status(ticket_id):
    ticket = Ticket.query.get_or_404(ticket_id)
    new_status = request.form.get("status", "")

    if new_status in STATUSES and new_status != ticket.status:
        old_status = ticket.status
        ticket.status = new_status

        if new_status in CLOSED_STATUSES:
            ticket.resolved_at = ticket.resolved_at or datetime.utcnow()
        else:
            ticket.resolved_at = None

        db.session.add(
            TimelineEntry(
                ticket_id=ticket.id,
                entry_type=ENTRY_STATUS_CHANGE,
                content=f"Status changed from {old_status} to {new_status}.",
                author=request.form.get("author") or "Agent",
            )
        )
        db.session.commit()
        flash("Status updated.", "success")
    else:
        flash("Invalid or unchanged status.", "error")

    return redirect(url_for("main.ticket_detail", ticket_id=ticket.id))


@bp.route("/tickets/<int:ticket_id>/priority", methods=["POST"])
def update_priority(ticket_id):
    ticket = Ticket.query.get_or_404(ticket_id)
    new_priority = request.form.get("priority", "")

    if new_priority in PRIORITIES and new_priority != ticket.priority:
        old_priority = ticket.priority
        ticket.priority = new_priority
        db.session.add(
            TimelineEntry(
                ticket_id=ticket.id,
                entry_type=ENTRY_PRIORITY_CHANGE,
                content=f"Priority changed from {old_priority} to {new_priority}.",
                author=request.form.get("author") or "Agent",
            )
        )
        db.session.commit()
        flash("Priority updated.", "success")
    else:
        flash("Invalid or unchanged priority.", "error")

    return redirect(url_for("main.ticket_detail", ticket_id=ticket.id))


@bp.route("/tickets/<int:ticket_id>/comment", methods=["POST"])
def add_comment(ticket_id):
    ticket = Ticket.query.get_or_404(ticket_id)
    content = request.form.get("content", "").strip()
    author = request.form.get("author", "").strip() or "Agent"

    if content:
        db.session.add(
            TimelineEntry(ticket_id=ticket.id, entry_type=ENTRY_COMMENT, content=content, author=author)
        )
        db.session.commit()
        flash("Comment added.", "success")
    else:
        flash("Comment cannot be empty.", "error")

    return redirect(url_for("main.ticket_detail", ticket_id=ticket.id))
