"""Pure SLA deadline and breach-status calculations.

Every function here takes its time reference(s) as explicit parameters
(``created_at`` / ``now``) rather than reading the wall clock itself, so the
whole module is testable with fixed datetimes and never needs ``time.sleep``
in a test.

Simplification note: "business day" targets for Medium/Low priority are
modelled as flat calendar-time windows (24h and 72h respectively) rather
than a full business-calendar (weekends/holidays excluded). That keeps the
functions pure and trivially testable while still demonstrating the SLA
tiering the dashboard is built around.
"""
from datetime import datetime, timedelta
from typing import Literal

Priority = str
SLAState = Literal["breached", "at_risk", "on_track"]

SLA_TARGETS = {
    "Critical": timedelta(hours=1),
    "High": timedelta(hours=4),
    "Medium": timedelta(hours=24),   # ~1 business day
    "Low": timedelta(hours=72),      # ~3 business days
}

DEFAULT_TARGET = SLA_TARGETS["Medium"]

# A ticket becomes "at risk" once 20% or less of its SLA window remains.
AT_RISK_FRACTION = 0.2


def get_sla_target(priority: Priority) -> timedelta:
    """Return the SLA target duration for a given priority."""
    return SLA_TARGETS.get(priority, DEFAULT_TARGET)


def get_sla_deadline(priority: Priority, created_at: datetime) -> datetime:
    """Return the absolute deadline for a ticket created at ``created_at``."""
    return created_at + get_sla_target(priority)


def get_time_remaining(priority: Priority, created_at: datetime, now: datetime) -> timedelta:
    """Return the (possibly negative) time remaining before breach.

    A negative timedelta means the SLA has already been breached by that
    amount of time.
    """
    return get_sla_deadline(priority, created_at) - now


def get_sla_state(priority: Priority, created_at: datetime, now: datetime) -> SLAState:
    """Classify a ticket's current SLA state.

    - "breached": now is at or past the deadline.
    - "at_risk": still within SLA but <= AT_RISK_FRACTION of the window remains.
    - "on_track": comfortably within SLA.
    """
    remaining = get_time_remaining(priority, created_at, now)
    if remaining <= timedelta(0):
        return "breached"

    target = get_sla_target(priority)
    if remaining <= target * AT_RISK_FRACTION:
        return "at_risk"

    return "on_track"


def format_timedelta(delta: timedelta) -> str:
    """Human-readable "Xh Ym" style rendering of a timedelta (magnitude only)."""
    total_seconds = int(abs(delta.total_seconds()))
    hours, remainder = divmod(total_seconds, 3600)
    minutes, _ = divmod(remainder, 60)
    if hours:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"
