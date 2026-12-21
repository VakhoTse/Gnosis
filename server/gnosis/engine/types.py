from dataclasses import dataclass, field


@dataclass(frozen=True)
class Nerve:
    slug: str
    trigger: dict[str, object]
    priority: int = 50
    score: float = 0.5
    title: str = ""
    action: str = ""
    region: str = "policies"
    why: str = ""
    how: str = ""
    requires: tuple[str, ...] = ()
    enforcement: str = "advisory"
    scope: str = "global"
    local_only: bool = False
    status: str = "active"


@dataclass(frozen=True)
class Suppressed:
    nerve: Nerve
    reason: str


@dataclass(frozen=True)
class Unavailable:
    nerve: Nerve
    missing: tuple[str, ...]


@dataclass(frozen=True)
class Selection:
    selected: list[Nerve] = field(default_factory=list)
    suppressed: list[Suppressed] = field(default_factory=list)
    unavailable: list[Unavailable] = field(default_factory=list)
