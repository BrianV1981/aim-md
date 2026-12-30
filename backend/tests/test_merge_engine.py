"""TDD test suite for deterministic diff3 3-way line merge engine."""

from __future__ import annotations

from aim_md.merge_engine import three_way_merge


def test_clean_non_overlapping_concurrent_edits_merge_deterministically() -> None:
    base = (
        "# 2026-12-29 Daily Note\n\n"
        "## Morning Tasks\n"
        "- [ ] Review PRs\n\n"
        "## Evening Log\n"
        "- Quiet evening\n"
    )
    # Mobile checked off Morning task
    local_mobile = (
        "# 2026-12-29 Daily Note\n\n"
        "## Morning Tasks\n"
        "- [x] Review PRs\n\n"
        "## Evening Log\n"
        "- Quiet evening\n"
    )
    # Desktop appended to Evening Log
    remote_desktop = (
        "# 2026-12-29 Daily Note\n\n"
        "## Morning Tasks\n"
        "- [ ] Review PRs\n\n"
        "## Evening Log\n"
        "- Quiet evening\n"
        "- Shipped Phase 3 Sync Engine\n"
    )

    outcome = three_way_merge(base, local_mobile, remote_desktop)
    assert outcome.clean is True
    assert outcome.conflicts == 0
    assert outcome.merged_text is not None
    assert "- [x] Review PRs" in outcome.merged_text
    assert "- Shipped Phase 3 Sync Engine" in outcome.merged_text


def test_identical_concurrent_edits_collapse_without_conflict() -> None:
    base = "# Note\nLine 1\nLine 2\n"
    both = "# Note\nLine 1\nLine 2 — updated identically\n"
    outcome = three_way_merge(base, both, both)
    assert outcome.clean is True
    assert outcome.conflicts == 0
    assert outcome.merged_text == both


def test_overlapping_conflicting_line_edits_flag_conflict_without_losing_data() -> None:
    base = "# Roadmap\nPriority: TBD\nFooter\n"
    local_a = "# Roadmap\nPriority: P0 Sync\nFooter\n"
    remote_b = "# Roadmap\nPriority: P1 Mobile\nFooter\n"

    outcome = three_way_merge(base, local_a, remote_b)
    assert outcome.clean is False
    assert outcome.conflicts == 1
