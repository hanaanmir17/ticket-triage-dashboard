"""Populate the database with a realistic set of example tickets.

Run with:  python seed.py

This wipes and recreates the schema, then inserts ~19 tickets spanning
every status/priority/category combination, including tickets deliberately
aged so that the dashboard shows breached, at-risk, and on-track SLA states
on first run without waiting for real time to pass.

Expected open-queue SLA counts after seeding (open = not Resolved/Closed):
  breached : 4   (one per priority level: Critical, High, Medium, Low)
  at_risk  : 4   (one per priority level)
  on_track : 6   (one aged per priority level + 2 freshly created tickets)
  ---------------------------------------------------------------------
  total open tickets: 14   (+ 5 resolved/closed tickets = 19 total)
"""
from datetime import datetime, timedelta

from app import create_app, db
from app.models import Ticket, TimelineEntry
from app.priority_scoring import score_priority

NOW = datetime.utcnow()


def hours_ago(h):
    return NOW - timedelta(hours=h)


def make_ticket(
    subject,
    description,
    requester_name,
    requester_email,
    category,
    priority,
    status,
    created_at,
    resolved_at=None,
    extra_entries=None,
):
    result = score_priority(f"{subject} {description}")
    ticket = Ticket(
        subject=subject,
        description=description,
        requester_name=requester_name,
        requester_email=requester_email,
        category=category,
        status=status,
        priority=priority,
        suggested_priority=result.priority,
        suggested_score=result.score,
        created_at=created_at,
        updated_at=created_at,
        resolved_at=resolved_at,
    )
    db.session.add(ticket)
    db.session.flush()

    db.session.add(
        TimelineEntry(
            ticket_id=ticket.id,
            entry_type="created",
            content=f"Ticket created. Auto-suggested priority: {result.priority} (score {result.score}).",
            author=requester_name,
            created_at=created_at,
        )
    )

    for entry in extra_entries or []:
        db.session.add(
            TimelineEntry(
                ticket_id=ticket.id,
                entry_type=entry["type"],
                content=entry["content"],
                author=entry.get("author", "Agent"),
                created_at=entry["at"],
            )
        )

    return ticket


def seed():
    app = create_app()
    with app.app_context():
        db.drop_all()
        db.create_all()

        # ---- Open queue: 4 priorities x (breached / at_risk / on_track) ----

        # Critical: target 1h
        make_ticket(
            "Production checkout service is completely down for all users",
            "Our production checkout API is returning 500s for all users. This is a complete outage "
            "affecting the entire company's revenue. Please treat as an emergency.",
            "Priya Nair", "priya.nair@example.com", "Application Bug", "Critical", "In Progress",
            created_at=hours_ago(2),
            extra_entries=[
                {"type": "status_change", "content": "Status changed from New to In Progress.",
                 "author": "Agent", "at": NOW - timedelta(hours=1, minutes=45)},
                {"type": "comment", "content": "Paged on-call. Investigating payment gateway timeouts.",
                 "author": "Agent", "at": NOW - timedelta(hours=1, minutes=30)},
            ],
        )
        make_ticket(
            "Entire company cannot log in - SSO outage",
            "SSO login is failing for all users company-wide since this morning. Everyone is blocked "
            "from accessing the platform. This is urgent.",
            "Marcus Lee", "marcus.lee@example.com", "Access/Auth", "Critical", "New",
            created_at=NOW - timedelta(minutes=55),
        )
        make_ticket(
            "Database replication lag risking data loss",
            "We noticed the secondary database replica is falling behind and could risk data loss if "
            "the primary fails. Not yet an outage but very concerning.",
            "Elena Vasquez", "elena.vasquez@example.com", "Network", "Critical", "New",
            created_at=NOW - timedelta(minutes=10),
        )

        # High: target 4h
        make_ticket(
            "VPN access broken for multiple remote users",
            "Multiple remote users cannot access the VPN this morning, blocking their work. Seems to "
            "be affecting a growing number of people.",
            "Sam Okafor", "sam.okafor@example.com", "Network", "High", "In Progress",
            created_at=hours_ago(5),
            extra_entries=[
                {"type": "status_change", "content": "Status changed from New to In Progress.",
                 "author": "Agent", "at": hours_ago(4)},
            ],
        )
        make_ticket(
            "Billing system throwing errors for enterprise customers",
            "Several enterprise customers are seeing billing errors when trying to view invoices. "
            "This is high priority since it's customer facing and affecting revenue.",
            "Dana Whitfield", "dana.whitfield@example.com", "Billing", "High", "In Progress",
            created_at=NOW - timedelta(hours=3, minutes=50),
            extra_entries=[
                {"type": "comment", "content": "Confirmed with billing team, root cause under investigation.",
                 "author": "Agent", "at": NOW - timedelta(hours=1)},
            ],
        )
        make_ticket(
            "Mobile app crashing on login for iOS users",
            "The iOS app is crashing immediately after login for a growing number of users. Broken "
            "on the latest App Store release.",
            "Jordan Blake", "jordan.blake@example.com", "Application Bug", "High", "New",
            created_at=hours_ago(1),
        )

        # Medium: target 24h
        make_ticket(
            "Intermittent slowness in reporting dashboard",
            "The reporting dashboard is intermittently slow to load, sometimes timing out. Not blocking "
            "work but a recurring problem.",
            "Grace Kim", "grace.kim@example.com", "Application Bug", "Medium", "Waiting on Customer",
            created_at=NOW - timedelta(hours=30),
            extra_entries=[
                {"type": "status_change", "content": "Status changed from In Progress to Waiting on Customer.",
                 "author": "Agent", "at": NOW - timedelta(hours=10)},
                {"type": "comment", "content": "Asked customer for browser/network details to reproduce.",
                 "author": "Agent", "at": NOW - timedelta(hours=10)},
            ],
        )
        make_ticket(
            "Unable to reset password via self-service portal",
            "A user is unable to reset their password using the self-service portal; reset emails "
            "never arrive. Getting an incorrect error on the confirmation page.",
            "Tom Reilly", "tom.reilly@example.com", "Access/Auth", "Medium", "In Progress",
            created_at=NOW - timedelta(hours=20),
        )
        make_ticket(
            "Incorrect tax calculation on invoice #4521",
            "Invoice #4521 shows an incorrect tax amount for a customer in the EU. Needs a fix and a "
            "corrected invoice sent.",
            "Nina Patel", "nina.patel@example.com", "Billing", "Medium", "New",
            created_at=hours_ago(2),
        )

        # Low: target 72h
        make_ticket(
            "How do I add a new user to our account",
            "Question about how to add a new team member to our account. No rush, whenever convenient.",
            "Oliver Chen", "oliver.chen@example.com", "Access/Auth", "Low", "Waiting on Customer",
            created_at=NOW - timedelta(hours=80),
            extra_entries=[
                {"type": "comment", "content": "Sent step-by-step instructions and admin console link.",
                 "author": "Agent", "at": NOW - timedelta(hours=79)},
            ],
        )
        make_ticket(
            "Feature request: dark mode for dashboard",
            "It would be nice to have a dark mode option for the dashboard. Not urgent, just a nice to "
            "have for the team.",
            "Aisha Rahman", "aisha.rahman@example.com", "Other", "Low", "New",
            created_at=NOW - timedelta(hours=60),
        )
        make_ticket(
            "Question about exporting reports to CSV",
            "Quick question about how to export monthly reports to CSV instead of PDF. Just curious "
            "about the options available.",
            "Ben Foster", "ben.foster@example.com", "Other", "Low", "New",
            created_at=hours_ago(5),
        )

        # Two fresh, comfortably-on-track tickets for variety.
        make_ticket(
            "New employee needs VPN access provisioned",
            "New hire starting Monday needs VPN access provisioned before their first day.",
            "Wendy Zhao", "wendy.zhao@example.com", "Access/Auth", "Medium", "New",
            created_at=hours_ago(1),
        )
        make_ticket(
            "Typo in welcome email template",
            "Minor cosmetic issue: there's a typo in the welcome email template ('recieve' should be "
            "'receive'). Purely cosmetic, no rush.",
            "Chris Dunmore", "chris.dunmore@example.com", "Other", "Low", "New",
            created_at=NOW - timedelta(minutes=30),
        )

        # ---- Resolved / closed tickets (outside the open queue / SLA counts) ----
        make_ticket(
            "Payment gateway outage resolved after failover",
            "Payment gateway was down for all users; resolved by failing over to the backup provider.",
            "Priya Nair", "priya.nair@example.com", "Application Bug", "Critical", "Resolved",
            created_at=NOW - timedelta(days=3),
            resolved_at=NOW - timedelta(days=2, hours=22),
            extra_entries=[
                {"type": "status_change", "content": "Status changed from In Progress to Resolved.",
                 "author": "Agent", "at": NOW - timedelta(days=2, hours=22)},
                {"type": "comment", "content": "Failover completed, monitoring confirms recovery.",
                 "author": "Agent", "at": NOW - timedelta(days=2, hours=22, minutes=5)},
            ],
        )
        make_ticket(
            "Network switch replaced in HQ office",
            "Faulty network switch in the HQ office was replaced after multiple users reported broken "
            "connectivity.",
            "Sam Okafor", "sam.okafor@example.com", "Network", "High", "Closed",
            created_at=NOW - timedelta(days=5),
            resolved_at=NOW - timedelta(days=4, hours=20),
        )
        make_ticket(
            "Duplicate invoice issue fixed",
            "Customer was billed twice for the same invoice; duplicate charge refunded and billing "
            "issue fixed.",
            "Dana Whitfield", "dana.whitfield@example.com", "Billing", "Medium", "Resolved",
            created_at=NOW - timedelta(days=4),
            resolved_at=NOW - timedelta(days=3, hours=6),
        )
        make_ticket(
            "Answered question about report scheduling",
            "Customer asked how to schedule recurring reports; answered with documentation link.",
            "Ben Foster", "ben.foster@example.com", "Other", "Low", "Closed",
            created_at=NOW - timedelta(days=6),
            resolved_at=NOW - timedelta(days=5, hours=12),
        )
        make_ticket(
            "Fixed login redirect loop bug",
            "Users on the application were stuck in a login redirect loop after cannot login errors; "
            "identified and fixed a broken session cookie bug.",
            "Jordan Blake", "jordan.blake@example.com", "Application Bug", "High", "Resolved",
            created_at=NOW - timedelta(days=2),
            resolved_at=NOW - timedelta(days=1, hours=3),
        )

        db.session.commit()

        total = Ticket.query.count()
        print(f"Seeded {total} tickets.")


if __name__ == "__main__":
    seed()
