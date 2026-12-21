import pytest

from gnosis.engine.compaction import (
    estimate_messages_tokens,
    estimate_tokens,
    should_compact,
    split_history,
    user_instructions,
)


def test_estimate_tokens_rounds_up_quarters() -> None:
    assert estimate_tokens("") == 0
    assert estimate_tokens("abcd") == 1
    assert estimate_tokens("abcde") == 2


def test_should_compact_only_past_threshold() -> None:
    at_threshold = [{"role": "user", "content": "a" * 320}]
    past_threshold = [{"role": "user", "content": "a" * 321}]
    assert estimate_messages_tokens(at_threshold) == 80
    assert should_compact(at_threshold, 100, 0.8) is False
    assert should_compact(past_threshold, 100, 0.8) is True


def test_should_compact_validates_inputs() -> None:
    with pytest.raises(ValueError):
        should_compact([], 0, 0.8)
    with pytest.raises(ValueError):
        should_compact([], 100, 1.0)


def test_split_history_keeps_at_least_six_exchanges() -> None:
    history = []
    for index in range(10):
        history.append({"role": "user", "content": f"u{index}"})
        history.append({"role": "assistant", "content": f"a{index}"})

    older, recent = split_history(history, window=1000, min_recent_exchanges=6)
    assert recent == history
    assert older == []


def test_split_history_stops_when_recent_passes_quarter_window() -> None:
    history = []
    for index in range(10):
        history.append({"role": "user", "content": f"u{index} " + "x" * 794})
        history.append({"role": "assistant", "content": f"a{index} " + "y" * 794})

    older, recent = split_history(history, window=10000, min_recent_exchanges=6)
    assert len(recent) == 12
    assert len(older) == 8
    assert estimate_messages_tokens(recent) <= 10000 // 4
    assert user_instructions(older) == tuple(f"u{index} " + "x" * 794 for index in range(4))
