import re

ALWAYS = "always"
KEYWORD = "keyword"
ALL = "all"
ANY = "any"


def _check_condition(condition: dict[str, object]) -> None:
    if not isinstance(condition, dict) or len(condition) != 1:
        raise ValueError("trigger condition must be an object with exactly one key")
    kind = next(iter(condition))
    if kind not in (ALWAYS, KEYWORD, ALL, ANY):
        raise ValueError(f"unsupported trigger type: {kind}")


def matches(trigger: dict[str, object], message: str) -> bool:
    _check_condition(trigger)
    kind, value = next(iter(trigger.items()))
    if kind == ALWAYS:
        return bool(value)
    if kind == KEYWORD:
        if not isinstance(value, str):
            raise TypeError("keyword trigger must be a string pattern")
        return re.search(value, message, re.IGNORECASE) is not None
    if not isinstance(value, list) or not all(isinstance(c, dict) for c in value):
        raise ValueError(f"{kind} trigger must be a list of conditions")
    if kind == ALL:
        return all(matches(c, message) for c in value)
    return any(matches(c, message) for c in value)


def specificity(trigger: dict[str, object]) -> int:
    _check_condition(trigger)
    kind, value = next(iter(trigger.items()))
    if kind in (ALL, ANY):
        if not isinstance(value, list):
            raise ValueError(f"{kind} trigger must be a list of conditions")
        return sum(specificity(c) for c in value)
    return 1
