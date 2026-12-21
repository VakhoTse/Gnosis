from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.orm import Session

from gnosis.db.repositories import AuditRepository, MemoryRepository, NerveRepository
from gnosis.nerve_files import load_nerve
from gnosis.schemas.onboarding import (
    OnboardingAnswers,
    OnboardingConfirmResponse,
    OnboardingCreatedItem,
    OnboardingItem,
    OnboardingMemory,
    OnboardingNerve,
    OnboardingPack,
    OnboardingPreview,
)

CORE_DIR = Path(__file__).resolve().parents[3] / "nerves" / "core"
PACK_VERSION = 1

APPROVAL_NERVE = OnboardingNerve(
    slug="confirm-large-tasks",
    title="Ask before large tasks",
    region="policies",
    enforcement="advisory",
    priority=80,
    scope="global",
    status="active",
    requires=[],
    local_only=False,
    trigger={"keyword": r"\b(build|create|rewrite|refactor|delete|replace|migrate|deploy)\b"},
    action=(
        "Before a large task, describe the plan, the files or systems it touches, "
        "and ask for confirmation before starting."
    ),
    why="Large tasks are costly to undo.",
    how="Keep the plan short. Wait for an explicit yes before making changes.",
)


class OnboardingSelectionError(Exception):
    pass


class OnboardingConflictError(Exception):
    pass


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _core_nerve(slug: str) -> OnboardingNerve:
    nerve = load_nerve(CORE_DIR / f"{slug}.yaml")
    return OnboardingNerve(
        slug=nerve.slug,
        title=nerve.title,
        region=nerve.region,
        enforcement=nerve.enforcement,
        priority=nerve.priority,
        scope=nerve.scope,
        status=nerve.status,
        requires=list(nerve.requires),
        local_only=nerve.local_only,
        trigger=nerve.trigger,
        action=nerve.action,
        why=nerve.why,
        how=nerve.how,
    )


def _nerve_item(pack: str, nerve: OnboardingNerve) -> OnboardingItem:
    return OnboardingItem(
        key=f"{pack}:{nerve.slug}",
        kind="nerve",
        pack=pack,
        pack_version=PACK_VERSION,
        title=nerve.title,
        nerve=nerve,
    )


def _memory_item(
    pack: str,
    key: str,
    title: str,
    *,
    type: str,
    text: str,
) -> OnboardingItem:
    memory = OnboardingMemory(type=type, source="onboarding", text=text)
    return OnboardingItem(
        key=f"{pack}:{key}",
        kind="memory",
        pack=pack,
        pack_version=PACK_VERSION,
        title=title,
        memory=memory,
    )


def _profile_items(name: str, answers: OnboardingAnswers) -> list[OnboardingItem]:
    if not answers.save_memories:
        return []
    items = [
        _memory_item(
            "profile",
            "name",
            "Your name",
            type="profile",
            text=f"User's name is {name}.",
        )
    ]
    if answers.language:
        items.append(
            _memory_item(
                "profile",
                "language",
                "Default language",
                type="profile",
                text=f"Default language: {answers.language}.",
            )
        )
    if answers.tone:
        items.append(
            _memory_item(
                "profile",
                "tone",
                "Preferred tone",
                type="profile",
                text=f"Preferred tone: {answers.tone}.",
            )
        )
    if answers.detail_level:
        items.append(
            _memory_item(
                "profile",
                "detail-level",
                "Level of detail",
                type="profile",
                text=f"Preferred level of detail: {answers.detail_level}.",
            )
        )
    return items


def build_preview(
    name: str,
    path: str,
    answers: OnboardingAnswers,
) -> OnboardingPreview:
    if path == "manual":
        packs = [
            OnboardingPack(
                id="core",
                title="Core safety",
                version=PACK_VERSION,
                items=[_nerve_item("core", _core_nerve("safety-baseline"))],
            )
        ]
        return OnboardingPreview(name=name, path="manual", packs=packs)

    packs: list[OnboardingPack] = []
    core_items = [
        _nerve_item("core", _core_nerve("safety-baseline")),
        _nerve_item("core", _core_nerve("file-delete-safety")),
    ]
    packs.append(
        OnboardingPack(id="core", title="Core safety", version=PACK_VERSION, items=core_items)
    )

    profile_items = _profile_items(name, answers)
    if profile_items:
        packs.append(
            OnboardingPack(
                id="profile",
                title="Profile",
                version=PACK_VERSION,
                items=profile_items,
            )
        )

    if "writing" in answers.uses:
        packs.append(
            OnboardingPack(
                id="writing",
                title="Writing",
                version=PACK_VERSION,
                items=[_nerve_item("writing", _core_nerve("plain-replies"))],
            )
        )
    if "coding" in answers.uses:
        packs.append(
            OnboardingPack(
                id="coding",
                title="Coding",
                version=PACK_VERSION,
                items=[_nerve_item("coding", _core_nerve("project-conventions"))],
            )
        )
    if {"learning", "research", "design"} & set(answers.uses):
        packs.append(
            OnboardingPack(
                id="learning",
                title="Learning and research",
                version=PACK_VERSION,
                items=[_nerve_item("learning", _core_nerve("explanation-style"))],
            )
        )
    if answers.tools:
        packs.append(
            OnboardingPack(
                id="tools",
                title="Tools",
                version=PACK_VERSION,
                items=[
                    _memory_item(
                        "tools",
                        "used",
                        "Tools you use",
                        type="procedural",
                        text="Tools the user uses: " + ", ".join(answers.tools) + ".",
                    )
                ],
            )
        )
    ask_first = answers.ask_before_large_tasks is True or answers.approval_level in {
        "ask",
        "confirm",
        "strict",
        "always",
    }
    if ask_first:
        packs.append(
            OnboardingPack(
                id="approval",
                title="Approvals",
                version=PACK_VERSION,
                items=[_nerve_item("approval", APPROVAL_NERVE)],
            )
        )
    return OnboardingPreview(name=name, path=path, packs=packs)


def _select_items(preview: OnboardingPreview, selected: list[str]) -> list[OnboardingItem]:
    by_key = {item.key: item for pack in preview.packs for item in pack.items}
    chosen: list[OnboardingItem] = []
    seen: set[str] = set()
    for key in selected:
        if key not in by_key:
            raise OnboardingSelectionError(f"unknown onboarding item: {key}")
        if key not in seen:
            seen.add(key)
            chosen.append(by_key[key])
    return chosen


def _snapshot(nerve: OnboardingNerve) -> dict[str, object]:
    return {
        "slug": nerve.slug,
        "title": nerve.title,
        "region": nerve.region,
        "enforcement": nerve.enforcement,
        "priority": nerve.priority,
        "scope": nerve.scope,
        "status": nerve.status,
        "requires": list(nerve.requires),
        "local_only": nerve.local_only,
        "trigger": nerve.trigger,
        "action": nerve.action,
        "why": nerve.why,
        "how": nerve.how,
    }


def confirm_onboarding(
    db: Session,
    *,
    name: str,
    path: str,
    answers: OnboardingAnswers,
    selected: list[str],
    actor: str | None,
) -> OnboardingConfirmResponse:
    preview = build_preview(name, path, answers)
    chosen = _select_items(preview, selected)
    nerves = NerveRepository(db)
    for item in chosen:
        if (
            item.kind == "nerve"
            and item.nerve is not None
            and nerves.get_by_slug(item.nerve.slug) is not None
        ):
            raise OnboardingConflictError(f"nerve already exists: {item.nerve.slug}")

    memories = MemoryRepository(db)
    audits = AuditRepository(db)
    created: list[OnboardingCreatedItem] = []
    now = _now()
    for item in chosen:
        if item.kind == "nerve":
            assert item.nerve is not None
            nerve = item.nerve
            row = nerves.create(
                slug=nerve.slug,
                title=nerve.title,
                region=nerve.region,
                trigger=nerve.trigger,
                action=nerve.action,
                priority=nerve.priority,
                requires=tuple(nerve.requires),
                enforcement=nerve.enforcement,
                scope=nerve.scope,
                local_only=nerve.local_only,
                status=nerve.status,
                version=1,
                why=nerve.why,
                how=nerve.how,
            )
            nerves.add_version(
                nerve_id=row.id,
                version=1,
                snapshot=_snapshot(nerve),
                valid_from=now,
            )
            audits.add(
                action="nerve.create",
                entity_type="nerve",
                entity_id=row.id,
                actor=actor,
                data={"version": 1, "slug": row.slug, "source": "onboarding"},
            )
            created.append(OnboardingCreatedItem(key=item.key, kind="nerve", id=row.id))
        else:
            assert item.memory is not None
            memory = memories.add(
                type=item.memory.type,
                source=item.memory.source,
                text=item.memory.text,
            )
            audits.add(
                action="memory.create",
                entity_type="memory",
                entity_id=memory.id,
                actor=actor,
                data={
                    "type": memory.type,
                    "source": memory.source,
                    "source_detail": "onboarding",
                },
            )
            created.append(OnboardingCreatedItem(key=item.key, kind="memory", id=memory.id))
    return OnboardingConfirmResponse(
        name=name,
        path=path,
        created=created,
    )
