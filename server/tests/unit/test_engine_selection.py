from gnosis.engine.selection import select_nerves
from gnosis.engine.types import Nerve


def nerve(slug: str, trigger: dict[str, object], priority: int = 50, score: float = 0.5) -> Nerve:
    return Nerve(slug=slug, trigger=trigger, priority=priority, score=score)


def test_ranks_by_priority_then_score() -> None:
    low = nerve("low", {"always": True}, priority=10, score=0.9)
    same_priority_low_score = nerve("score-low", {"always": True}, priority=50, score=0.2)
    same_priority_high_score = nerve("score-high", {"always": True}, priority=50, score=0.8)
    result = select_nerves([low, same_priority_low_score, same_priority_high_score], "hi", 3)
    assert [n.slug for n in result.selected] == ["score-high", "score-low", "low"]


def test_more_specific_nerve_wins_over_general() -> None:
    general = nerve("design", {"keyword": "design"})
    specific = nerve("web-design", {"all": [{"keyword": "design"}, {"keyword": "web"}]})
    result = select_nerves([general, specific], "make a web design", 12)
    assert [n.slug for n in result.selected] == ["web-design", "design"]


def test_count_limit_cuts_nerve_and_records_reason() -> None:
    nerves = [
        nerve("a", {"always": True}, priority=90),
        nerve("b", {"always": True}, priority=80),
        nerve("c", {"always": True}, priority=70),
    ]
    result = select_nerves(nerves, "hi", 2)
    assert [n.slug for n in result.selected] == ["a", "b"]
    assert [(s.nerve.slug, s.reason) for s in result.suppressed] == [("c", "count_limit")]


def test_only_matching_nerves_are_selected() -> None:
    design = nerve("design", {"keyword": "design"})
    delete = nerve("delete", {"keyword": "delete"})
    result = select_nerves([design, delete], "make a web design", 12)
    assert [n.slug for n in result.selected] == ["design"]


def test_ties_are_broken_by_slug() -> None:
    a = nerve("a", {"always": True})
    b = nerve("b", {"always": True})
    result = select_nerves([b, a], "hi", 12)
    assert [n.slug for n in result.selected] == ["a", "b"]
