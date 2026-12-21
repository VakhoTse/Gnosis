import re
from pathlib import Path

import yaml

from gnosis.capabilities import CAPABILITIES
from gnosis.engine.types import Nerve

REGIONS = {"skills_tools", "memory", "policies", "model_layer"}
ENFORCEMENTS = {"advisory", "enforced"}
SCOPES = {"global", "project", "task"}
STATUSES = {"draft", "proposed", "active", "disabled", "archived"}
TRIGGER_TYPES = {"intent", "keyword", "semantic", "tool", "file", "always"}
FIELDS = {
    "slug",
    "title",
    "region",
    "enforcement",
    "priority",
    "scope",
    "status",
    "requires",
    "local_only",
    "trigger",
    "action",
    "why",
    "how",
}
SLUG_PATTERN = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


class NerveFileError(Exception):
    def __init__(self, path: Path, field: str, message: str) -> None:
        self.path = Path(path)
        self.field = field
        super().__init__(f"{self.path}: {field}: {message}")


def _check_trigger(trigger: object, path: Path, field: str) -> None:
    def fail(name: str, message: str) -> None:
        raise NerveFileError(path, f"{field}{name}", message)

    if not isinstance(trigger, dict) or len(trigger) != 1:
        fail("", "must be an object with exactly one key")
    kind, value = next(iter(trigger.items()))
    if kind not in TRIGGER_TYPES and kind not in {"all", "any"}:
        fail(f".{kind}", "unknown trigger type")
    if kind == "always":
        if not isinstance(value, bool):
            fail(".always", "must be true or false")
    elif kind == "keyword":
        if not isinstance(value, str) or not value:
            fail(".keyword", "must be a non-empty pattern")
        try:
            re.compile(value)
        except re.error as exc:
            fail(".keyword", f"invalid regular expression: {exc}")
    elif kind in {"all", "any"}:
        if not isinstance(value, list) or not value:
            fail(f".{kind}", "must be a non-empty list of conditions")
        for index, condition in enumerate(value):
            _check_trigger(condition, path, f"{field}.{kind}[{index}]")
    elif not isinstance(value, str) or not value:
        fail(f".{kind}", "must be a non-empty string")


def _check_requires(value: object, path: Path) -> tuple[str, ...]:
    if value is None or value == "none":
        return ()
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise NerveFileError(path, "requires", "must be none, a capability, or a list")
    for capability in value:
        if capability not in CAPABILITIES:
            raise NerveFileError(path, "requires", f"unknown capability: {capability}")
    return tuple(value)


def load_nerve(path: Path) -> Nerve:
    path = Path(path)
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise NerveFileError(path, "file", f"invalid YAML: {exc}") from exc
    if not isinstance(raw, dict):
        raise NerveFileError(path, "file", "expected a mapping")

    unknown = sorted(set(raw) - FIELDS)
    if unknown:
        raise NerveFileError(path, unknown[0], "unknown field")
    for required in ("slug", "title", "region", "priority", "trigger", "action"):
        if required not in raw:
            raise NerveFileError(path, required, "is required")

    slug = raw["slug"]
    if not isinstance(slug, str) or not SLUG_PATTERN.match(slug):
        raise NerveFileError(path, "slug", "must be lowercase words joined by hyphens")
    title = raw["title"]
    if not isinstance(title, str) or not title.strip():
        raise NerveFileError(path, "title", "must be a non-empty string")
    region = raw["region"]
    if region not in REGIONS:
        raise NerveFileError(path, "region", f"must be one of {sorted(REGIONS)}")
    priority = raw["priority"]
    if isinstance(priority, bool) or not isinstance(priority, int):
        raise NerveFileError(path, "priority", "must be an integer")
    if not 1 <= priority <= 100:
        raise NerveFileError(path, "priority", "must be between 1 and 100")
    action = raw["action"]
    if not isinstance(action, str) or not action.strip():
        raise NerveFileError(path, "action", "must be a non-empty string")
    _check_trigger(raw["trigger"], path, "trigger")

    enforcement = raw.get("enforcement", "advisory")
    if enforcement not in ENFORCEMENTS:
        raise NerveFileError(path, "enforcement", f"must be one of {sorted(ENFORCEMENTS)}")
    scope = raw.get("scope", "global")
    if scope not in SCOPES:
        raise NerveFileError(path, "scope", f"must be one of {sorted(SCOPES)}")
    status = raw.get("status", "draft")
    if status not in STATUSES:
        raise NerveFileError(path, "status", f"must be one of {sorted(STATUSES)}")
    local_only = raw.get("local_only", False)
    if not isinstance(local_only, bool):
        raise NerveFileError(path, "local_only", "must be true or false")
    requires = _check_requires(raw.get("requires"), path)
    why = raw.get("why", "")
    how = raw.get("how", "")
    if not isinstance(why, str) or not isinstance(how, str):
        raise NerveFileError(path, "why", "why and how must be strings")

    return Nerve(
        slug=slug,
        title=title,
        region=region,
        trigger=raw["trigger"],
        action=action,
        why=why,
        how=how,
        priority=priority,
        requires=requires,
        enforcement=enforcement,
        scope=scope,
        local_only=local_only,
        status=status,
    )


def load_nerve_dir(directory: Path) -> list[Nerve]:
    directory = Path(directory)
    paths = sorted([*directory.glob("*.yaml"), *directory.glob("*.yml")])
    if not paths:
        raise NerveFileError(directory, "directory", "contains no nerve files")
    return [load_nerve(path) for path in paths]
