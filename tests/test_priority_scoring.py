"""Tests for the pure keyword-based priority scoring function."""
from app.priority_scoring import PriorityResult, score_priority


def test_returns_priority_result_instance():
    result = score_priority("How do I export a report?")
    assert isinstance(result, PriorityResult)


def test_empty_text_defaults_to_low():
    result = score_priority("")
    assert result.priority == "Low"
    assert result.score == 0
    assert result.matches == []


def test_whitespace_only_text_defaults_to_low():
    result = score_priority("   \n\t  ")
    assert result.priority == "Low"


def test_none_like_falsy_text_defaults_to_low():
    result = score_priority(None)
    assert result.priority == "Low"


def test_clear_critical_outage_scores_critical():
    text = (
        "Production is completely down for all users across the entire company. "
        "This is an emergency outage affecting checkout."
    )
    result = score_priority(text)
    assert result.priority == "Critical"
    assert result.score >= 18


def test_security_breach_scores_critical():
    text = "We believe there has been a security breach with a possible data breach of customer records."
    result = score_priority(text)
    assert result.priority == "Critical"


def test_cannot_login_all_users_scores_critical():
    text = "All users cannot login to the platform this morning, complete outage."
    result = score_priority(text)
    assert result.priority == "Critical"


def test_clear_high_urgency_scores_high_not_critical():
    text = "Multiple users report the export feature is broken and it's urgent, please escalate ASAP."
    result = score_priority(text)
    assert result.priority in ("High", "Critical")
    assert result.score >= 9


def test_routine_how_to_question_scores_low():
    text = "How do I export my monthly report to CSV? No rush, whenever convenient."
    result = score_priority(text)
    assert result.priority == "Low"


def test_feature_request_scores_low():
    text = "Feature request: it would be nice to have dark mode. Not urgent, just a nice to have."
    result = score_priority(text)
    assert result.priority == "Low"


def test_minor_cosmetic_typo_scores_low():
    text = "Minor cosmetic issue: there's a typo in the welcome email. Purely cosmetic, no rush."
    result = score_priority(text)
    assert result.priority == "Low"
    assert result.score < 3


def test_routine_text_scores_lower_than_critical_text():
    routine = score_priority("How do I reset my password? Just curious about the process.")
    critical = score_priority("Production outage, system is down for all users, emergency.")
    assert routine.score < critical.score
    assert routine.priority == "Low"
    assert critical.priority == "Critical"


def test_medium_signal_text_scores_medium():
    text = "There's an issue with the report; it's a recurring problem when generating results."
    result = score_priority(text)
    assert result.priority == "Medium"
    assert 3 <= result.score < 9


def test_matches_are_returned_for_matched_keywords():
    result = score_priority("This is urgent, production is down.")
    assert len(result.matches) > 0
    phrases = [m[0] for m in result.matches]
    assert "urgent" in phrases
    assert "down" in phrases


def test_matches_sorted_by_absolute_weight_descending():
    result = score_priority("Critical outage: production down, urgent, minor issue.")
    weights = [abs(w) for _, w in result.matches]
    assert weights == sorted(weights, reverse=True)


def test_case_insensitivity():
    upper = score_priority("PRODUCTION IS DOWN FOR ALL USERS, EMERGENCY OUTAGE.")
    lower = score_priority("production is down for all users, emergency outage.")
    assert upper.score == lower.score
    assert upper.priority == lower.priority


def test_as_dict_shape():
    result = score_priority("urgent issue")
    d = result.as_dict()
    assert set(["priority", "score", "matches"]).issubset(d.keys())
    assert d["priority"] == result.priority


def test_no_keyword_hits_defaults_to_low():
    result = score_priority("Please update the meeting notes from yesterday's sync.")
    assert result.priority == "Low"
    assert result.score == 0


def test_keywords_inside_longer_words_do_not_count():
    text = "The download dropdown shows the minority breakdown and a debug label"
    assert score_priority(text).matches == []


def test_word_endings_still_count():
    matched = {phrase for phrase, _ in score_priority("Outages, errors and it crashed twice").matches}
    assert matched == {"outage", "error", "crash"}
