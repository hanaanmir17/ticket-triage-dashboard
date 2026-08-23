"""Tests for pure SLA deadline/breach calculations.

All tests pass explicit datetimes -- no real-time sleeping, no reliance on
wall-clock behavior.
"""
from datetime import datetime, timedelta

import pytest

from app.sla import (
    AT_RISK_FRACTION,
    SLA_TARGETS,
    format_timedelta,
    get_sla_deadline,
    get_sla_state,
    get_sla_target,
    get_time_remaining,
)

CREATED = datetime(2026, 1, 1, 12, 0, 0)


@pytest.mark.parametrize(
    "priority,expected_hours",
    [("Critical", 1), ("High", 4), ("Medium", 24), ("Low", 72)],
)
def test_get_sla_target_per_priority(priority, expected_hours):
    assert get_sla_target(priority) == timedelta(hours=expected_hours)


def test_get_sla_target_unknown_priority_falls_back_to_medium_default():
    assert get_sla_target("Nonexistent") == SLA_TARGETS["Medium"]


@pytest.mark.parametrize(
    "priority,expected_hours",
    [("Critical", 1), ("High", 4), ("Medium", 24), ("Low", 72)],
)
def test_get_sla_deadline_adds_target_to_created_at(priority, expected_hours):
    deadline = get_sla_deadline(priority, CREATED)
    assert deadline == CREATED + timedelta(hours=expected_hours)


def test_get_time_remaining_positive_before_deadline():
    now = CREATED + timedelta(minutes=30)
    remaining = get_time_remaining("Critical", CREATED, now)
    assert remaining == timedelta(minutes=30)


def test_get_time_remaining_negative_after_deadline():
    now = CREATED + timedelta(hours=2)
    remaining = get_time_remaining("Critical", CREATED, now)
    assert remaining == timedelta(hours=-1)


# --- Critical: 1h target, at-risk when <= 12 min remain ---

def test_critical_on_track_just_created():
    now = CREATED + timedelta(minutes=1)
    assert get_sla_state("Critical", CREATED, now) == "on_track"


def test_critical_at_risk_near_deadline():
    now = CREATED + timedelta(minutes=55)  # 5 min remaining <= 12 min threshold
    assert get_sla_state("Critical", CREATED, now) == "at_risk"


def test_critical_breached_after_deadline():
    now = CREATED + timedelta(hours=2)
    assert get_sla_state("Critical", CREATED, now) == "breached"


def test_critical_breached_exactly_at_deadline():
    now = CREATED + timedelta(hours=1)
    assert get_sla_state("Critical", CREATED, now) == "breached"


# --- High: 4h target, at-risk when <= 48 min remain ---

def test_high_on_track():
    now = CREATED + timedelta(hours=1)
    assert get_sla_state("High", CREATED, now) == "on_track"


def test_high_at_risk():
    now = CREATED + timedelta(hours=3, minutes=50)  # 10 min remaining <= 48 min
    assert get_sla_state("High", CREATED, now) == "at_risk"


def test_high_breached():
    now = CREATED + timedelta(hours=5)
    assert get_sla_state("High", CREATED, now) == "breached"


# --- Medium: 24h target, at-risk when <= 4.8h remain ---

def test_medium_on_track():
    now = CREATED + timedelta(hours=2)
    assert get_sla_state("Medium", CREATED, now) == "on_track"


def test_medium_at_risk():
    now = CREATED + timedelta(hours=20)  # 4h remaining <= 4.8h
    assert get_sla_state("Medium", CREATED, now) == "at_risk"


def test_medium_breached():
    now = CREATED + timedelta(hours=30)
    assert get_sla_state("Medium", CREATED, now) == "breached"


# --- Low: 72h target, at-risk when <= 14.4h remain ---

def test_low_on_track():
    now = CREATED + timedelta(hours=5)
    assert get_sla_state("Low", CREATED, now) == "on_track"


def test_low_at_risk():
    now = CREATED + timedelta(hours=60)  # 12h remaining <= 14.4h
    assert get_sla_state("Low", CREATED, now) == "at_risk"


def test_low_breached():
    now = CREATED + timedelta(hours=80)
    assert get_sla_state("Low", CREATED, now) == "breached"


def test_at_risk_boundary_is_inclusive():
    target = get_sla_target("High")
    threshold = target * AT_RISK_FRACTION
    now = CREATED + (target - threshold)  # remaining == exactly the threshold
    assert get_sla_state("High", CREATED, now) == "at_risk"


def test_on_track_just_outside_at_risk_boundary():
    target = get_sla_target("High")
    threshold = target * AT_RISK_FRACTION
    now = CREATED + (target - threshold) - timedelta(seconds=1)
    assert get_sla_state("High", CREATED, now) == "on_track"


def test_format_timedelta_hours_and_minutes():
    assert format_timedelta(timedelta(hours=2, minutes=15)) == "2h 15m"


def test_format_timedelta_minutes_only():
    assert format_timedelta(timedelta(minutes=45)) == "45m"


def test_format_timedelta_negative_uses_magnitude():
    assert format_timedelta(timedelta(hours=-1, minutes=-30)) == "1h 30m"
