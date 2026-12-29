"""Pure keyword-based urgency scoring for incoming support tickets.

This module has no Flask or database dependencies on purpose: it is a plain
function of text in, priority + score breakdown out, so it can be unit
tested in isolation and reused anywhere (a CLI, a batch import job, etc).

The score is a simple weighted keyword model. Phrases that historically
correlate with high-impact incidents (outages, "all users", "production",
"cannot log in") add positive weight. Routine / how-to language ("how do I",
"feature request", "no rush") subtracts weight, keeping everyday requests at
Low priority even if they mention words like "error" in passing.

The result is a *suggestion* only -- routes.py lets an agent override it
when creating a ticket.
"""
import re
from dataclasses import dataclass, field
from typing import List, Tuple

PRIORITY_ORDER = ["Low", "Medium", "High", "Critical"]

# Phrase -> weight. Longer/more specific phrases are intentionally weighted
# higher than their component words so that a very specific critical signal
# ("production down") does not get diluted.
CRITICAL_KEYWORDS = {
    "production down": 15,
    "production is down": 15,
    "complete outage": 14,
    "data breach": 15,
    "security breach": 15,
    "data loss": 12,
    "system is down": 12,
    "cannot log in": 9,
    "cannot login": 9,
    "can't log in": 9,
    "can't login": 9,
    "all users": 10,
    "entire company": 10,
    "outage": 10,
    "down": 8,
    "emergency": 10,
    "critical": 8,
    "not accessible": 6,
    "site is down": 12,
    "completely down": 10,
}

HIGH_KEYWORDS = {
    "urgent": 7,
    "asap": 6,
    "cannot access": 6,
    "can't access": 6,
    "blocked": 5,
    "multiple users": 6,
    "broken": 5,
    "high priority": 7,
    "can't work": 6,
    "cannot work": 6,
    "major": 5,
    "failing": 5,
    "production": 6,
    "escalate": 6,
    "losing money": 8,
    "customer facing": 6,
    "revenue": 5,
}

MEDIUM_KEYWORDS = {
    "error": 3,
    "issue": 2,
    "problem": 2,
    "not working": 3,
    "bug": 3,
    "slow": 2,
    "intermittent": 3,
    "unable to": 3,
    "incorrect": 2,
    "crash": 4,
    "crashing": 4,
}

LOW_KEYWORDS = {
    "how do i": -4,
    "how to": -4,
    "question": -3,
    "feature request": -5,
    "when convenient": -5,
    "no rush": -6,
    "just curious": -5,
    "documentation": -3,
    "nice to have": -5,
    "minor": -3,
    "cosmetic": -4,
    "typo": -4,
    "whenever you get a chance": -6,
}

# Score thresholds -> suggested priority. Evaluated highest-first.
THRESHOLDS: List[Tuple[str, int]] = [
    ("Critical", 18),
    ("High", 9),
    ("Medium", 3),
]
DEFAULT_PRIORITY = "Low"


@dataclass
class PriorityResult:
    """Result of scoring a piece of ticket text."""

    priority: str
    score: int
    matches: List[Tuple[str, int]] = field(default_factory=list)

    def as_dict(self):
        return {
            "priority": self.priority,
            "score": self.score,
            "matches": self.matches,
        }


def _all_keywords():
    combined = {}
    combined.update(LOW_KEYWORDS)
    combined.update(MEDIUM_KEYWORDS)
    combined.update(HIGH_KEYWORDS)
    combined.update(CRITICAL_KEYWORDS)
    return combined


_ALL_KEYWORDS = _all_keywords()

# Match whole words plus common endings, so "crash" still finds "crashed" but
# "down" does not find "download".
_PATTERNS = {
    phrase: re.compile(rf"\b{re.escape(phrase)}(?:s|es|ed|ing|er|ly)?\b")
    for phrase in _ALL_KEYWORDS
}


def score_priority(text: str) -> PriorityResult:
    """Score free text and suggest a priority.

    Args:
        text: Any combination of ticket subject/description text.

    Returns:
        PriorityResult with the suggested priority, the raw numeric score,
        and the list of (phrase, weight) matches that contributed to it.
    """
    if not text or not text.strip():
        return PriorityResult(priority=DEFAULT_PRIORITY, score=0, matches=[])

    normalized = text.lower()
    score = 0
    matches: List[Tuple[str, int]] = []

    for phrase, weight in _ALL_KEYWORDS.items():
        if _PATTERNS[phrase].search(normalized):
            score += weight
            matches.append((phrase, weight))

    priority = DEFAULT_PRIORITY
    for name, threshold in THRESHOLDS:
        if score >= threshold:
            priority = name
            break

    # Sort matches by absolute contribution, largest first, for a readable
    # breakdown in the UI.
    matches.sort(key=lambda m: abs(m[1]), reverse=True)

    return PriorityResult(priority=priority, score=score, matches=matches)
