import re
from collections.abc import Collection

ALWAYS = "always"
KEYWORD = "keyword"
INTENT = "intent"
ALL = "all"
ANY = "any"
TRIGGER_TYPES = {"intent", "keyword", "semantic", "tool", "file", "always"}


def _check_condition(condition: dict[str, object]) -> None:
    if not isinstance(condition, dict) or len(condition) != 1:
        raise ValueError("trigger condition must be an object with exactly one key")
    kind = next(iter(condition))
    if kind not in TRIGGER_TYPES and kind not in (ALL, ANY):
        raise ValueError(f"unsupported trigger type: {kind}")


def matches(
    trigger: dict[str, object],
    message: str,
    intents: Collection[str] = (),
) -> bool:
    _check_condition(trigger)
    kind, value = next(iter(trigger.items()))
    if kind == ALWAYS:
        return bool(value)
    if kind == KEYWORD:
        if not isinstance(value, str):
            raise TypeError("keyword trigger must be a string pattern")
        return re.search(value, message, re.IGNORECASE) is not None
    if kind == INTENT:
        if not isinstance(value, str) or not value:
            raise ValueError("intent trigger must be a non-empty string")
        return value in intents
    if kind in (ALL, ANY):
        if not isinstance(value, list) or not all(isinstance(c, dict) for c in value):
            raise ValueError(f"{kind} trigger must be a list of conditions")
        if kind == ALL:
            return all(matches(c, message, intents) for c in value)
        return any(matches(c, message, intents) for c in value)
    return False


def specificity(trigger: dict[str, object]) -> int:
    _check_condition(trigger)
    kind, value = next(iter(trigger.items()))
    if kind in (ALL, ANY):
        if not isinstance(value, list):
            raise ValueError(f"{kind} trigger must be a list of conditions")
        return sum(specificity(c) for c in value)
    return 1
