"""Database models for tickets and their activity timeline."""
from datetime import datetime

from app import db

CATEGORIES = ["Network", "Access/Auth", "Application Bug", "Billing", "Other"]
STATUSES = ["New", "In Progress", "Waiting on Customer", "Resolved", "Closed"]
PRIORITIES = ["Low", "Medium", "High", "Critical"]

# Statuses that take a ticket out of the active queue / SLA clock.
CLOSED_STATUSES = ("Resolved", "Closed")

# Entry types recorded on the ticket timeline / activity feed.
ENTRY_CREATED = "created"
ENTRY_STATUS_CHANGE = "status_change"
ENTRY_PRIORITY_CHANGE = "priority_change"
ENTRY_COMMENT = "comment"


class Ticket(db.Model):
    __tablename__ = "tickets"

    id = db.Column(db.Integer, primary_key=True)

    subject = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False)

    requester_name = db.Column(db.String(120), nullable=False)
    requester_email = db.Column(db.String(120), nullable=False)

    category = db.Column(db.String(50), nullable=False, default="Other")
    status = db.Column(db.String(30), nullable=False, default="New")
    priority = db.Column(db.String(20), nullable=False, default="Medium")

    # What the auto-scorer suggested at creation time, kept for reference
    # even if an agent overrode it.
    suggested_priority = db.Column(db.String(20), nullable=True)
    suggested_score = db.Column(db.Integer, nullable=True)

    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
    resolved_at = db.Column(db.DateTime, nullable=True)

    timeline_entries = db.relationship(
        "TimelineEntry",
        backref="ticket",
        lazy="dynamic",
        cascade="all, delete-orphan",
        order_by="TimelineEntry.created_at",
    )

    @property
    def is_open(self) -> bool:
        return self.status not in CLOSED_STATUSES

    def __repr__(self):
        return f"<Ticket #{self.id} {self.subject!r} {self.status}/{self.priority}>"


class TimelineEntry(db.Model):
    __tablename__ = "timeline_entries"

    id = db.Column(db.Integer, primary_key=True)
    ticket_id = db.Column(db.Integer, db.ForeignKey("tickets.id"), nullable=False)

    entry_type = db.Column(db.String(20), nullable=False)
    content = db.Column(db.Text, nullable=False)
    author = db.Column(db.String(120), nullable=True, default="Agent")

    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    def __repr__(self):
        return f"<TimelineEntry {self.entry_type} on ticket #{self.ticket_id}>"
