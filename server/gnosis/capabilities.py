from collections.abc import Iterable
from dataclasses import dataclass

CAPABILITIES = frozenset({"tool_calling", "vision", "long_context", "structured_output"})
LABELS = {
    "tool_calling": "tool calling",
    "vision": "vision",
    "long_context": "long context",
    "structured_output": "structured output",
}


@dataclass(frozen=True)
class CapabilityRecord:
    model: str
    capabilities: frozenset[str]

    def supports(self, capability: str) -> bool:
        return capability in self.capabilities

    def missing(self, requires: Iterable[str]) -> tuple[str, ...]:
        return tuple(sorted({name for name in requires if name not in self.capabilities}))


def capability_record(
    model: str,
    provider_capabilities: Iterable[str] = (),
    manual: Iterable[str] = (),
) -> CapabilityRecord:
    manual_set = frozenset(manual)
    unknown = manual_set - CAPABILITIES
    if unknown:
        raise ValueError(f"unknown capability: {sorted(unknown)[0]}")
    return CapabilityRecord(
        model=model,
        capabilities=frozenset(provider_capabilities) | manual_set,
    )
