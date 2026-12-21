from pathlib import Path

import pytest

from gnosis.nerve_files import NerveFileError, load_nerve, load_nerve_dir

CORE = Path(__file__).resolve().parents[3] / "nerves" / "core"


def test_all_starter_nerves_load() -> None:
    nerves = load_nerve_dir(CORE)
    assert [n.slug for n in nerves] == [
        "explanation-style",
        "file-delete-safety",
        "plain-replies",
        "project-conventions",
        "safety-baseline",
    ]
    assert all(n.status == "active" for n in nerves)
    assert all(n.priority >= 1 for n in nerves)


def test_file_delete_safety_matches_the_sample() -> None:
    nerve = load_nerve(CORE / "file-delete-safety.yaml")
    assert nerve.region == "policies"
    assert nerve.enforcement == "enforced"
    assert nerve.priority == 90
    assert nerve.trigger == {
        "any": [
            {"intent": "file_operation"},
            {"keyword": "delete|remove|rm -rf"},
        ]
    }


def test_broken_file_names_the_file_and_the_field(tmp_path: Path) -> None:
    broken = tmp_path / "bad-priority.yaml"
    broken.write_text(
        "slug: bad-priority\ntitle: Bad\nregion: policies\npriority: 0\n"
        "trigger:\n  always: true\naction: Do something.\n"
    )
    with pytest.raises(NerveFileError) as excinfo:
        load_nerve(broken)
    assert "bad-priority.yaml" in str(excinfo.value)
    assert "priority" in str(excinfo.value)


def test_bad_trigger_names_the_trigger_field(tmp_path: Path) -> None:
    broken = tmp_path / "bad-trigger.yaml"
    broken.write_text(
        "slug: bad-trigger\ntitle: Bad\nregion: policies\npriority: 50\n"
        "trigger:\n  keyword: '['\naction: Do something.\n"
    )
    with pytest.raises(NerveFileError) as excinfo:
        load_nerve(broken)
    assert "bad-trigger.yaml" in str(excinfo.value)
    assert "trigger.keyword" in str(excinfo.value)
