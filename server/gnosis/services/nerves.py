import json
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from gnosis.db.repositories import AuditRepository, NerveRepository
from gnosis.engine.types import Nerve

SNAPSHOT_FIELDS = (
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
)


class NerveNotFoundError(Exception):
    pass


class NerveVersionNotFoundError(Exception):
    pass


class NerveVersionConflict(Exception):
    pass


def _now() -> str:
    return datetime.now(UTC).isoformat()


@dataclass(frozen=True)
class NerveListItem:
    id: str
    slug: str
    title: str
    region: str
    enforcement: str
    priority: int
    scope: str
    status: str
    requires: list[str]
    local_only: bool
    trigger: dict[str, object]
    action: str
    why: str
    how: str
    version: int


@dataclass(frozen=True)
class NerveVersionItem:
    version: int
    valid_from: str
    valid_to: str | None
    reason: str | None
    snapshot: dict[str, object]


def _item(row) -> NerveListItem:
    return NerveListItem(
        id=row.id,
        slug=row.slug,
        title=row.title,
        region=row.region,
        enforcement=row.enforcement,
        priority=row.priority,
        scope=row.scope,
        status=row.status,
        requires=list(json.loads(row.requires_json)),
        local_only=row.local_only,
        trigger=json.loads(row.trigger_json),
        action=row.action,
        why=row.why or "",
        how=row.how or "",
        version=row.version,
    )


def _snapshot(row) -> dict[str, object]:
    return {
        "slug": row.slug,
        "title": row.title,
        "region": row.region,
        "enforcement": row.enforcement,
        "priority": row.priority,
        "scope": row.scope,
        "status": row.status,
        "requires": list(json.loads(row.requires_json)),
        "local_only": row.local_only,
        "trigger": json.loads(row.trigger_json),
        "action": row.action,
        "why": row.why or "",
        "how": row.how or "",
    }


def _close_old_version(repo: NerveRepository, row, *, now: str) -> None:
    existing = repo.get_version(row.id, row.version)
    if existing is None:
        repo.add_version(
            nerve_id=row.id,
            version=row.version,
            snapshot=_snapshot(row),
            valid_from=now,
            valid_to=now,
        )
        return
    repo.close_version(row.id, row.version, now)


def _apply_snapshot(repo: NerveRepository, row, snapshot: dict[str, object], actor: str):
    new_version = row.version + 1
    fields = {key: snapshot[key] for key in SNAPSHOT_FIELDS if key in snapshot}
    fields["version"] = new_version
    fields["updated_by"] = actor
    return repo.update_fields(row.id, fields), new_version


def _require_expected(row, expected_version: int) -> None:
    if row.version != expected_version:
        raise NerveVersionConflict(
            f"expected version {expected_version}, current version is {row.version}"
        )


def list_nerves(db: Session) -> list[NerveListItem]:
    return [_item(row) for row in NerveRepository(db).list_all()]


def nerve_versions(db: Session, nerve_id: str) -> list[NerveVersionItem]:
    repo = NerveRepository(db)
    if repo.get(nerve_id) is None:
        raise NerveNotFoundError(nerve_id)
    return [
        NerveVersionItem(
            version=row.version,
            valid_from=row.valid_from,
            valid_to=row.valid_to,
            reason=row.reason,
            snapshot=json.loads(row.snapshot_json),
        )
        for row in repo.versions(nerve_id)
    ]


def edit_nerve(
    db: Session,
    nerve_id: str,
    changes: dict[str, object],
    *,
    expected_version: int,
    actor: str,
) -> NerveListItem:
    repo = NerveRepository(db)
    row = repo.get(nerve_id)
    if row is None:
        raise NerveNotFoundError(nerve_id)
    _require_expected(row, expected_version)
    now = _now()
    _close_old_version(repo, row, now=now)
    previous_version = row.version
    clean = {key: value for key, value in changes.items() if value is not None}
    new_version = previous_version + 1
    updated = repo.update_fields(nerve_id, {**clean, "version": new_version, "updated_by": actor})
    repo.add_version(
        nerve_id=nerve_id,
        version=new_version,
        snapshot=_snapshot(updated),
        valid_from=now,
    )
    AuditRepository(db).add(
        action="nerve.update",
        entity_type="nerve",
        entity_id=nerve_id,
        actor=actor,
        data={
            "version": new_version,
            "previous_version": previous_version,
            "changes": clean,
        },
    )
    return _item(updated)


def restore_nerve(
    db: Session,
    nerve_id: str,
    version: int,
    *,
    expected_version: int,
    actor: str,
) -> NerveListItem:
    repo = NerveRepository(db)
    row = repo.get(nerve_id)
    if row is None:
        raise NerveNotFoundError(nerve_id)
    _require_expected(row, expected_version)
    target = repo.get_version(nerve_id, version)
    if target is None:
        raise NerveVersionNotFoundError(version)
    snapshot = json.loads(target.snapshot_json)
    now = _now()
    _close_old_version(repo, row, now=now)
    previous_version = row.version
    updated, new_version = _apply_snapshot(repo, row, snapshot, actor)
    repo.add_version(
        nerve_id=nerve_id,
        version=new_version,
        snapshot=_snapshot(updated),
        valid_from=now,
        reason=f"restored from version {version}",
    )
    AuditRepository(db).add(
        action="nerve.restore",
        entity_type="nerve",
        entity_id=nerve_id,
        actor=actor,
        data={
            "version": new_version,
            "previous_version": previous_version,
            "restored_from": version,
        },
    )
    return _item(updated)


def engine_nerves(db: Session) -> list[Nerve]:
    return [
        Nerve(
            slug=row.slug,
            title=row.title,
            region=row.region,
            trigger=json.loads(row.trigger_json),
            action=row.action,
            why=row.why or "",
            how=row.how or "",
            priority=row.priority,
            score=row.score,
            requires=tuple(json.loads(row.requires_json)),
            enforcement=row.enforcement,
            scope=row.scope,
            local_only=row.local_only,
            status=row.status,
        )
        for row in NerveRepository(db).list_all()
    ]
