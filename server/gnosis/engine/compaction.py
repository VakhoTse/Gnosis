from collections.abc import Mapping, Sequence
from typing import Any


def estimate_tokens(text: str) -> int:
    if not text:
        return 0
    return (len(text) + 3) // 4


def estimate_messages_tokens(messages: Sequence[Mapping[str, Any]]) -> int:
    return sum(estimate_tokens(str(message.get("content", ""))) for message in messages)


def should_compact(
    messages: Sequence[Mapping[str, Any]],
    window: int,
    threshold: float,
) -> bool:
    if window < 1:
        raise ValueError("window must be positive")
    if not 0 < threshold < 1:
        raise ValueError("threshold must be between 0 and 1")
    return estimate_messages_tokens(messages) > window * threshold


def _exchanges(
    history: Sequence[Mapping[str, Any]],
) -> list[list[dict[str, Any]]]:
    exchanges: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    for message in history:
        item = {"role": str(message.get("role", "")), "content": str(message.get("content", ""))}
        if item["role"] == "user" and current:
            exchanges.append(current)
            current = []
        current.append(item)
    if current:
        exchanges.append(current)
    return exchanges


def _flatten(exchanges: Sequence[Sequence[Mapping[str, Any]]]) -> list[dict[str, Any]]:
    return [dict(message) for exchange in exchanges for message in exchange]


def split_history(
    history: Sequence[Mapping[str, Any]],
    window: int,
    *,
    min_recent_exchanges: int = 6,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    exchanges = _exchanges(history)
    if len(exchanges) <= min_recent_exchanges:
        return [], _flatten(exchanges)
    keep = min_recent_exchanges
    budget = max(1, window // 4)
    while keep < len(exchanges):
        candidate = exchanges[len(exchanges) - keep - 1 :]
        if estimate_messages_tokens(_flatten(candidate)) > budget:
            break
        keep += 1
    older_exchanges = exchanges[: len(exchanges) - keep]
    recent_exchanges = exchanges[len(exchanges) - keep :]
    return _flatten(older_exchanges), _flatten(recent_exchanges)


def user_instructions(history: Sequence[Mapping[str, Any]]) -> tuple[str, ...]:
    return tuple(
        str(message.get("content", ""))
        for message in history
        if message.get("role") == "user" and str(message.get("content", "")).strip()
    )
