from dataclasses import dataclass, field


@dataclass(frozen=True)
class Nerve:
    slug: str
    trigger: dict[str, object]
    priority: int = 50
    score: float = 0.5
    title: str = ""
    action: str = ""


@dataclass(frozen=True)
class Suppressed:
    nerve: Nerve
    reason: str


@dataclass(frozen=True)
class Selection:
    selected: list[Nerve] = field(default_factory=list)
    suppressed: list[Suppressed] = field(default_factory=list)
