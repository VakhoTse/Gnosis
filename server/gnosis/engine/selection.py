from gnosis.engine.triggers import matches, specificity
from gnosis.engine.types import Nerve, Selection, Suppressed


def select_nerves(nerves: list[Nerve], message: str, limit: int) -> Selection:
    if limit < 0:
        raise ValueError("limit must not be negative")
    matched = [n for n in nerves if matches(n.trigger, message)]
    matched.sort(key=lambda n: (-n.priority, -n.score, -specificity(n.trigger), n.slug))
    selected = matched[:limit]
    suppressed = [Suppressed(n, "count_limit") for n in matched[limit:]]
    return Selection(selected=selected, suppressed=suppressed)
