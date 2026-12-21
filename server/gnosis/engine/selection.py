from collections.abc import Collection, Sequence

from gnosis.capabilities import LABELS
from gnosis.engine.triggers import matches, specificity
from gnosis.engine.types import Nerve, Selection, Suppressed, Unavailable


def select_nerves(
    nerves: list[Nerve],
    message: str,
    limit: int,
    intents: Collection[str] = (),
    capabilities: Collection[str] = (),
) -> Selection:
    if limit < 0:
        raise ValueError("limit must not be negative")
    supported = frozenset(capabilities)
    matched = [n for n in nerves if matches(n.trigger, message, intents)]
    matched.sort(key=lambda n: (-n.priority, -n.score, -specificity(n.trigger), n.slug))
    unavailable: list[Unavailable] = []
    available: list[Nerve] = []
    for nerve in matched:
        missing = tuple(sorted({name for name in nerve.requires if name not in supported}))
        if missing:
            unavailable.append(Unavailable(nerve=nerve, missing=missing))
        else:
            available.append(nerve)
    selected = available[:limit]
    suppressed = [Suppressed(n, "count_limit") for n in available[limit:]]
    return Selection(selected=selected, suppressed=suppressed, unavailable=unavailable)


def unavailable_reply(unavailable: Sequence[Unavailable]) -> str:
    if not unavailable:
        return ""
    details = []
    for item in unavailable:
        name = item.nerve.title or item.nerve.slug
        missing = " and ".join(LABELS.get(name, name) for name in item.missing)
        details.append(f"{name} needs {missing}")
    noun = "nerve" if len(details) == 1 else "nerves"
    return (
        f"Skipped {len(details)} {noun} because the model lacks a needed capability: "
        + "; ".join(details)
        + "."
    )
