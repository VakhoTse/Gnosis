import pytest

from gnosis.engine.triggers import matches, specificity


def test_always_matches_any_message() -> None:
    assert matches({"always": True}, "anything") is True
    assert matches({"always": False}, "anything") is False


def test_keyword_matches_word_or_regex() -> None:
    assert matches({"keyword": "delete|remove|rm -rf"}, "please remove this file")
    assert matches({"keyword": r"\bdelete\b"}, "DELETE it now")
    assert matches({"keyword": r"rm -rf"}, "run rm -rf /tmp/x")
    assert not matches({"keyword": "delete"}, "keep this file")


def test_all_requires_every_condition() -> None:
    trigger = {"all": [{"keyword": "web"}, {"keyword": "design"}]}
    assert matches(trigger, "make a web design")
    assert not matches(trigger, "make a web page")


def test_any_requires_one_condition() -> None:
    trigger = {"any": [{"keyword": "web"}, {"keyword": "mobile"}]}
    assert matches(trigger, "make a mobile app")
    assert not matches(trigger, "write a poem")


def test_nested_conditions() -> None:
    trigger = {
        "all": [
            {"keyword": "file"},
            {"any": [{"keyword": "delete"}, {"keyword": "remove"}]},
        ]
    }
    assert matches(trigger, "remove the file")
    assert not matches(trigger, "open the file")


def test_intent_matches_only_supplied_labels() -> None:
    assert matches({"intent": "design"}, "make a design", ["design"]) is True
    assert matches({"intent": "design"}, "make a design") is False


def test_unknown_trigger_type_is_rejected() -> None:
    with pytest.raises(ValueError, match="unsupported trigger type"):
        matches({"bogus": "design"}, "make a design")


def test_malformed_trigger_is_rejected() -> None:
    with pytest.raises(ValueError, match="exactly one key"):
        matches({"keyword": "a", "always": True}, "a")


def test_specificity_counts_conditions() -> None:
    assert specificity({"always": True}) == 1
    assert specificity({"keyword": "a"}) == 1
    assert specificity({"any": [{"keyword": "a"}, {"keyword": "b"}]}) == 2
    trigger = {
        "all": [
            {"keyword": "file"},
            {"any": [{"keyword": "delete"}, {"keyword": "remove"}]},
        ]
    }
    assert specificity(trigger) == 3
