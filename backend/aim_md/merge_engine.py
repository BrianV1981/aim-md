"""Deterministic pure-Python diff3 3-way line merge engine for Markdown vaults."""

from __future__ import annotations

import difflib
from dataclasses import dataclass


@dataclass(slots=True)
class MergeOutcome:
    merged_text: str | None
    clean: bool
    conflicts: int


@dataclass(slots=True)
class _EditHunk:
    base_start: int
    base_end: int
    replacement: list[str]


def _normalize_lines(text: str) -> list[str]:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    return normalized.splitlines(keepends=True)


def _extract_hunks(base_lines: list[str], target_lines: list[str]) -> list[_EditHunk]:
    matcher = difflib.SequenceMatcher(None, base_lines, target_lines, autojunk=False)
    hunks: list[_EditHunk] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        hunks.append(_EditHunk(base_start=i1, base_end=i2, replacement=target_lines[j1:j2]))
    return hunks


def _hunks_overlap(a: _EditHunk, b: _EditHunk) -> bool:
    if a.base_start == a.base_end and b.base_start == b.base_end:
        return a.base_start == b.base_start
    if a.base_start == a.base_end:
        return b.base_start <= a.base_start < b.base_end
    if b.base_start == b.base_end:
        return a.base_start <= b.base_start < a.base_end
    return max(a.base_start, b.base_start) < min(a.base_end, b.base_end)


def _apply_hunks_on_slice(
    base_lines: list[str],
    span_start: int,
    span_end: int,
    hunks: list[_EditHunk],
) -> list[str]:
    out: list[str] = []
    cursor = span_start
    for h in hunks:
        if h.base_start > cursor:
            out.extend(base_lines[cursor : h.base_start])
        out.extend(h.replacement)
        cursor = h.base_end
    if cursor < span_end:
        out.extend(base_lines[cursor:span_end])
    return out


def three_way_merge(base_text: str, local_text: str, remote_text: str) -> MergeOutcome:
    """Merges `local_text` and `remote_text` relative to `base_text` without losing bytes."""
    norm_base = base_text.replace("\r\n", "\n").replace("\r", "\n")
    norm_local = local_text.replace("\r\n", "\n").replace("\r", "\n")
    norm_remote = remote_text.replace("\r\n", "\n").replace("\r", "\n")

    if norm_local == norm_remote:
        return MergeOutcome(merged_text=norm_local, clean=True, conflicts=0)
    if norm_base == norm_local:
        return MergeOutcome(merged_text=norm_remote, clean=True, conflicts=0)
    if norm_base == norm_remote:
        return MergeOutcome(merged_text=norm_local, clean=True, conflicts=0)

    base_lines = _normalize_lines(norm_base)
    local_lines = _normalize_lines(norm_local)
    remote_lines = _normalize_lines(norm_remote)

    local_hunks = _extract_hunks(base_lines, local_lines)
    remote_hunks = _extract_hunks(base_lines, remote_lines)

    out_lines: list[str] = []
    conflicts = 0
    base_cursor = 0
    li = 0
    ri = 0

    while li < len(local_hunks) or ri < len(remote_hunks):
        if ri >= len(remote_hunks) or (
            li < len(local_hunks)
            and local_hunks[li].base_end <= remote_hunks[ri].base_start
            and not _hunks_overlap(local_hunks[li], remote_hunks[ri])
        ):
            lh = local_hunks[li]
            if lh.base_start > base_cursor:
                out_lines.extend(base_lines[base_cursor : lh.base_start])
            out_lines.extend(lh.replacement)
            base_cursor = lh.base_end
            li += 1
            continue

        if li >= len(local_hunks) or (
            remote_hunks[ri].base_end <= local_hunks[li].base_start
            and not _hunks_overlap(local_hunks[li], remote_hunks[ri])
        ):
            rh = remote_hunks[ri]
            if rh.base_start > base_cursor:
                out_lines.extend(base_lines[base_cursor : rh.base_start])
            out_lines.extend(rh.replacement)
            base_cursor = rh.base_end
            ri += 1
            continue

        # Overlapping region: expand until no further hunks overlap the combined span
        group_local = [local_hunks[li]]
        group_remote = [remote_hunks[ri]]
        span_start = min(local_hunks[li].base_start, remote_hunks[ri].base_start)
        span_end = max(local_hunks[li].base_end, remote_hunks[ri].base_end)
        li += 1
        ri += 1

        expanded = True
        while expanded:
            expanded = False
            while li < len(local_hunks) and (
                local_hunks[li].base_start < span_end
                or (local_hunks[li].base_start == span_end and span_start == span_end)
            ):
                group_local.append(local_hunks[li])
                span_end = max(span_end, local_hunks[li].base_end)
                li += 1
                expanded = True
            while ri < len(remote_hunks) and (
                remote_hunks[ri].base_start < span_end
                or (remote_hunks[ri].base_start == span_end and span_start == span_end)
            ):
                group_remote.append(remote_hunks[ri])
                span_end = max(span_end, remote_hunks[ri].base_end)
                ri += 1
                expanded = True

        if span_start > base_cursor:
            out_lines.extend(base_lines[base_cursor:span_start])

        local_slice = _apply_hunks_on_slice(base_lines, span_start, span_end, group_local)
        remote_slice = _apply_hunks_on_slice(base_lines, span_start, span_end, group_remote)

        if local_slice == remote_slice:
            out_lines.extend(local_slice)
        else:
            conflicts += 1
            out_lines.append("<<<<<<< LOCAL\n")
            out_lines.extend(local_slice)
            if local_slice and not local_slice[-1].endswith("\n"):
                out_lines.append("\n")
            out_lines.append("=======\n")
            out_lines.extend(remote_slice)
            if remote_slice and not remote_slice[-1].endswith("\n"):
                out_lines.append("\n")
            out_lines.append(">>>>>>> REMOTE\n")

        base_cursor = span_end

    if base_cursor < len(base_lines):
        out_lines.extend(base_lines[base_cursor:])

    if conflicts > 0:
        return MergeOutcome(merged_text=None, clean=False, conflicts=conflicts)
    return MergeOutcome(merged_text="".join(out_lines), clean=True, conflicts=0)
