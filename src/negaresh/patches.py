"""Exact patch validation and in-memory reconstruction.

Nothing is fuzzy-matched. Every patch is resolved against the unchanged
original. Texts are held in process memory only, keyed by revision.
"""

from __future__ import annotations

import hashlib
import json
import threading
from bisect import bisect_left, bisect_right
from collections import OrderedDict
from contextvars import ContextVar
from typing import Any

from .markdown import MarkdownStructure
from .textutil import revision_of

MAX_HELD_TEXTS = 8
_SELF_DELIMITED = {"html_markup", "markdown_hard_break", "markdown_table", "tab_separator", "utf8_bom"}
# A remote (HTTP) server is shared by many clients and keeps no texts: one client could otherwise read back
# or evict another client's text. The stdio server serves one client and keeps the last few texts.
HOLD_ENABLED = ContextVar("hold_enabled", default=True)
_store: "OrderedDict[str, tuple[str, list[dict[str, Any]]]]" = OrderedDict()
_lock = threading.Lock()


def checked_revision(text: str, spans: list[dict[str, Any]]) -> str:
    revision = revision_of(text)
    if spans:
        entries = sorted({(sp["start"], sp["end"], sp["kind"]) for sp in spans})
        encoded = json.dumps(entries, separators=(",", ":")).encode("ascii")
        revision += ":spans:" + hashlib.sha256(encoded).hexdigest()
    return revision


def hold(rev: str, text: str, spans: list[dict[str, Any]]) -> None:
    if not HOLD_ENABLED.get():
        return
    with _lock:
        _store[rev] = (text, [span.copy() for span in spans])
        _store.move_to_end(rev)
        while len(_store) > MAX_HELD_TEXTS:
            _store.popitem(last=False)


def held(revision: str) -> tuple[str, list[dict[str, Any]]] | None:
    if not HOLD_ENABLED.get():
        return None
    with _lock:
        return _store.get(revision)


def _touches(original: str, start: int, end: int, after: str | None, sp_start: int, sp_end: int) -> bool:
    """True if a patch would change a protected span or join text onto it.

    A patch may not overlap the span or insert inside it. At the span's edge it is allowed only if
    whitespace still separates the span from what follows (or precedes) it; otherwise the next word
    would join a URL or code. With `after` unknown (a flag with no patch), only overlap counts.
    Shared by the checker and by validate_patches, so an automatic patch never fails validation."""
    if sp_start < end and start < sp_end:
        return True
    if start == end and sp_start < start < sp_end:
        return True
    if after is None:
        return False
    if start == sp_end:
        nxt = after[:1] or original[end:end + 1]
        if nxt and not nxt.isspace():
            return True
    if end == sp_start:
        prv = after[-1:] or original[start - 1:start]
        if prv and not prv.isspace():
            return True
    return False


class ProtectedRanges:
    """Find an overlapping span or either adjacent boundary without scanning all spans."""

    def __init__(self, spans: list[dict[str, Any]]):
        self.starts: list[int] = []
        self.furthest: list[dict[str, Any]] = []
        self.by_start: dict[int, dict[str, Any]] = {}
        self.by_end: dict[int, dict[str, Any]] = {}
        for span in sorted(spans, key=lambda sp: sp["start"]):
            left, right = span["start"], span["end"]
            if left >= right:
                continue
            self.starts.append(left)
            # Markup and tabs already have their own boundaries.
            if span.get("kind") not in _SELF_DELIMITED:
                self.by_start[left] = self.by_end[right] = span
            longest = self.furthest[-1] if self.furthest and self.furthest[-1]["end"] >= right else span
            self.furthest.append(longest)

    def touched(self, original: str, start: int, end: int, after: str | None = None) -> dict[str, Any] | None:
        i = bisect_left(self.starts, end)
        # Among spans starting before the edit ends, the one reaching furthest
        # must overlap if any does. Exact edge contacts are checked separately.
        if i and self.furthest[i - 1]["end"] > start:
            return self.furthest[i - 1]
        if after is not None:
            for span in (self.by_end.get(start), self.by_start.get(end)):
                if span and _touches(original, start, end, after, span["start"], span["end"]):
                    return span
        return None


def resolve_locator(original: str, text: str, prefix: str = "", suffix: str = "") -> tuple[int, int] | list[int]:
    """Return (start, end) for exactly one match, else the list of candidate starts."""
    hits: list[int] = []
    pos = original.find(text)
    while pos != -1:
        if original[max(0, pos - len(prefix)): pos] == prefix and original[pos + len(text): pos + len(text) + len(suffix)] == suffix:
            hits.append(pos)
        pos = original.find(text, pos + 1)
    if len(hits) == 1:
        return hits[0], hits[0] + len(text)
    return hits


def resolve_spans(original: str, spans: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    resolved, issues = [], []
    for i, span in enumerate(spans):
        if span.get("locator"):
            loc = span["locator"]
            hit = resolve_locator(original, loc["text"], loc.get("prefix") or "", loc.get("suffix") or "")
            if isinstance(hit, list):
                issues.append({"code": "span_locator_ambiguous" if hit else "span_locator_not_found",
                               "span_index": i, "candidates": hit[:10]})
                continue
            start, end = hit
        else:
            start, end = span["start"], span["end"]
            if end > len(original):
                issues.append({"code": "span_out_of_bounds", "span_index": i})
                continue
        resolved.append({"start": start, "end": end, "kind": span.get("kind", "user")})
    return resolved, issues


def validate(
    original: str,
    patches: list[dict[str, Any]],
    protected: list[dict[str, Any]],
    known_rule_ids: set[str],
    max_total: int,
    *,
    markdown_structure: MarkdownStructure | None = None,
) -> dict[str, Any]:
    issues: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    resolved: list[dict[str, Any]] = []
    seen: set[str] = set()
    boundaries = ProtectedRanges(protected)
    for p in patches:
        pid = p["patch_id"]
        if pid in seen:
            issues.append({"code": "duplicate_patch_id", "patch_id": pid})
            continue
        seen.add(pid)
        before = p["before"]
        if p.get("locator") is not None:
            if before == "":
                issues.append({"code": "insertion_needs_offsets", "patch_id": pid})
                continue
            loc = p["locator"]
            hit = resolve_locator(original, before, loc.get("prefix") or "", loc.get("suffix") or "")
            if isinstance(hit, list):
                issues.append({"code": "locator_ambiguous" if hit else "locator_not_found", "patch_id": pid,
                               "candidates": hit[:10]})
                continue
            start, end = hit
        else:
            start, end = p["start"], p["end"]
            if end > len(original) or start > end:
                issues.append({"code": "out_of_bounds", "patch_id": pid})
                continue
            if original[start:end] != before:
                issues.append({"code": "before_mismatch", "patch_id": pid,
                               "found": original[start:end][:80]})
                continue
        span = boundaries.touched(original, start, end, p["after"])
        if span is not None:
            issues.append({"code": "protected_span", "patch_id": pid, "span": span})
            continue
        unknown = [r for r in p.get("rule_ids", []) if r not in known_rule_ids]
        if unknown:
            warnings.append({"code": "unknown_rule_id", "patch_id": pid, "rule_ids": unknown})
        if not p.get("rule_ids"):
            warnings.append({"code": "no_rule_evidence", "patch_id": pid})
        resolved.append({**{k: p[k] for k in ("patch_id", "before", "after", "action_class", "explanation") if k in p},
                         "rule_ids": p.get("rule_ids", []), "start": start, "end": end})
    ordered = sorted(resolved, key=lambda r: (r["start"], r["end"]))
    for a, b in zip(ordered, ordered[1:]):
        if b["start"] < a["end"] or (a["start"] == b["start"] and a["end"] == b["end"]) or (
            a["start"] == a["end"] == b["start"]
        ) or (b["start"] == b["end"] == a["end"] and a["start"] < a["end"]):
            issues.append({"code": "overlap", "patch_ids": [a["patch_id"], b["patch_id"]]})
    valid = not issues
    out: dict[str, Any] = {
        "valid": valid, "all_patches_checked": True, "issues": issues, "warnings": warnings,
        "resolved_patches": ordered if valid else [], "applied_patch_ids": [],
        "reconstructed_revision": None, "revised_text": None, "semantic_status": "not_assessed",
    }
    if not valid:
        return out
    parts: list[str] = []
    cursor = 0
    for patch in ordered:
        parts.extend((original[cursor:patch["start"]], patch["after"]))
        cursor = patch["end"]
    parts.append(original[cursor:])
    text = "".join(parts)
    # Map each protected occurrence to its actual position in the result. Two
    # adjacent deletions can each leave a separator in the original yet jointly
    # remove it. Only recheck edges that the patch set edited.
    ends = [r["end"] for r in ordered]
    starts = {r["start"] for r in ordered}
    edited_ends = set(ends)
    shifts = [0]
    for r in ordered:
        shifts.append(shifts[-1] + len(r["after"]) - len(r["before"]))
    for sp in protected:
        start, end = sp["start"], sp["end"]
        if start == end:
            continue
        shift = shifts[bisect_right(ends, start)]
        left, right = start + shift, end + shift
        needs_separator = sp.get("kind") not in _SELF_DELIMITED
        joined_left = needs_separator and start in edited_ends and left > 0 and not text[left - 1].isspace()
        joined_right = needs_separator and end in starts and right < len(text) and not text[right].isspace()
        moved_bom = start == 0 and left != 0 and original.startswith("\ufeff")
        if joined_left or joined_right or moved_bom or text[left:right] != original[start:end]:
            out.update(valid=False, resolved_patches=[], issues=[{"code": "protected_span", "span": sp}])
            return out
    if len(text) > max_total:
        out.update(valid=False, resolved_patches=[], issues=[{"code": "revised_text_too_long", "limit": max_total}])
        return out
    if ordered and markdown_structure and (
        markdown_structure.links or markdown_structure.heading_targets or markdown_structure.table_rows
        or markdown_structure.footnotes or markdown_structure.code_fences or markdown_structure.hard_breaks
    ):
        from .mechanics import detect_protected_with_structure

        _, revised_structure = detect_protected_with_structure(text)
        for opener, fence in markdown_structure.code_fences.items():
            shift = shifts[bisect_right(ends, opener)]
            revised_fence = revised_structure.code_fences.get(opener + shift)
            if revised_fence is None or revised_fence.end != fence.end + shift or revised_fence.indent != fence.indent:
                out.update(valid=False, resolved_patches=[], issues=[
                    {"code": "markdown_code_fence", "start": opener, "end": fence.end},
                ])
                return out
        revised_links = {(link.opener, link.end): link for link in revised_structure.links}
        for link in markdown_structure.links:
            revised_opener = link.opener + shifts[bisect_right(ends, link.opener)]
            revised_end = link.end + shifts[bisect_right(ends, link.start)]
            revised_link = revised_links.get((revised_opener, revised_end))
            code = None
            if revised_link is None or revised_link.is_image != link.is_image:
                code = "markdown_link_structure"
            elif revised_link.reference_target != link.reference_target:
                code = "markdown_reference_target"
            if code:
                out.update(valid=False, resolved_patches=[], issues=[
                    {"code": code, "start": link.opener, "end": link.end},
                ])
                return out
        for fragment, start in markdown_structure.heading_targets.items():
            revised_start = start + shifts[bisect_right(ends, start)]
            if revised_structure.heading_targets.get(fragment) != revised_start:
                out.update(valid=False, resolved_patches=[], issues=[
                    {"code": "markdown_heading_target", "fragment": fragment, "start": start},
                ])
                return out
        # Readers disagree about which duplicate footnote wins. Keep existing
        # identifiers unambiguous in case-insensitive readers as well.
        for label, count in markdown_structure.footnote_counts.items():
            if revised_structure.footnote_counts.get(label, 0) > count:
                out.update(valid=False, resolved_patches=[], issues=[
                    {"code": "markdown_footnote_duplicate", "label": label[1:]},
                ])
                return out
        insertions = {p["start"]: p["after"] for p in ordered if p["start"] == p["end"]}
        for opener, note in markdown_structure.footnotes.items():
            end = note.end
            revised_opener = opener + shifts[bisect_right(ends, opener)]
            revised_note = revised_structure.footnotes.get(revised_opener)
            index = bisect_right(ends, end)
            edge = end + shifts[index]
            # Text inserted exactly at the boundary can extend the note or
            # start a separate block. Existing text must stay on its side.
            earliest = edge - len(insertions.get(end, ""))
            crosses_end = index < len(ordered) and ordered[index]["start"] < end
            if crosses_end:
                change = ordered[index]
                split = end - change["start"]
                revised_start = change["start"] + shifts[index]
                before, after = change["before"], change["after"]
                # An unchanged side anchors the boundary in a wider edit.
                if after.endswith(before[split:]):
                    earliest = edge = revised_start + len(after) - len(before[split:])
                    crosses_end = False
                elif after.startswith(before[:split]):
                    earliest = edge = revised_start + split
                    crosses_end = False
            while earliest > revised_opener and text[earliest - 1:earliest] in (" ", "\t", "\r", "\n"):
                earliest -= 1
            joined_prose = (revised_note is not None and note.has_blank_after
                            and revised_note.followed_by_prose and not revised_note.has_blank_after)
            if revised_note is None or crosses_end or joined_prose or not earliest <= revised_note.end <= edge:
                out.update(valid=False, resolved_patches=[], issues=[
                    {"code": "markdown_footnote_structure", "start": opener, "end": end},
                ])
                return out
        for (start, end), row in markdown_structure.table_rows.items():
            prefix = insertions.get(start, "").rsplit("\n", 1)[-1]
            revised_start = start + shifts[bisect_right(ends, start)] - len(prefix)
            revised_end = end + shifts[bisect_right(ends, end)]
            preserved = row._replace(pipes=tuple(at + shifts[bisect_right(ends, at)] for at in row.pipes))
            if revised_structure.table_rows.get((revised_start, revised_end)) != preserved:
                out.update(valid=False, resolved_patches=[], issues=[
                    {"code": "markdown_table_structure", "start": start, "end": end},
                ])
                return out
        revised_breaks = {end: start for start, end in revised_structure.hard_breaks}
        broken_breaks = []
        for start, end in markdown_structure.hard_breaks:
            shift = shifts[bisect_right(ends, start)]
            revised_end = end + shift
            if revised_breaks.get(revised_end, revised_end) > start + shift:
                broken_breaks.append({"code": "markdown_hard_break_structure", "start": start, "end": end})
        if broken_breaks:
            out.update(valid=False, resolved_patches=[], issues=broken_breaks)
            return out
    out.update(applied_patch_ids=[r["patch_id"] for r in ordered], reconstructed_revision=revision_of(text), revised_text=text)
    return out


def validated_automatic_ids(
    text: str, proposals: list[dict[str, Any]], protected: list[dict[str, Any]],
    structure: MarkdownStructure, rule_ids: set[str],
) -> set[str]:
    if not proposals:
        return set()
    result = validate(text, proposals, protected, rule_ids, len(text) * 2, markdown_structure=structure)
    if result["valid"]:
        return set(result["applied_patch_ids"])
    issues = result["issues"]
    if not all(issue["code"] == "markdown_hard_break_structure" for issue in issues):
        return set()

    # Keep edits on unrelated lines. Both lines of a lost break can affect
    # whether Markdown still reads it as part of a paragraph.
    starts = [text.rfind("\n", 0, issue["start"]) + 1 for issue in issues]
    stops = [text.find("\n", issue["end"]) for issue in issues]
    stops = [stop if stop != -1 else len(text) for stop in stops]
    remaining = []
    for proposal in proposals:
        first = bisect_left(stops, proposal["start"])
        if first == len(starts) or starts[first] > proposal["end"]:
            remaining.append(proposal)
    if not remaining:
        return set()
    result = validate(text, remaining, protected, rule_ids, len(text) * 2, markdown_structure=structure)
    return set(result["applied_patch_ids"])
