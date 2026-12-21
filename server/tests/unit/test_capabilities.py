import pytest

from gnosis.capabilities import CapabilityRecord, capability_record


def test_record_merges_adapter_and_manual_capabilities() -> None:
    record = capability_record(
        "local-model",
        ["completion", "thinking"],
        manual=["tool_calling"],
    )
    assert record.model == "local-model"
    assert record.capabilities == frozenset({"completion", "thinking", "tool_calling"})
    assert record.supports("tool_calling") is True
    assert record.supports("vision") is False
    assert record.missing(["tool_calling", "vision", "tool_calling"]) == ("vision",)


def test_manual_capabilities_reject_unknown_names() -> None:
    with pytest.raises(ValueError, match="unknown capability: teleport"):
        capability_record("model", manual=["teleport"])


def test_record_without_capabilities_reports_all_missing() -> None:
    record = CapabilityRecord(model="model", capabilities=frozenset())
    assert record.missing(("tool_calling", "vision")) == ("tool_calling", "vision")
