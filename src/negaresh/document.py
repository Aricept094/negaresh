"""Document-level chunking with offsets in the original UTF-8 text's code points."""
from __future__ import annotations

import re
from bisect import bisect_left, bisect_right
from collections.abc import Iterator
from typing import Any

from pydantic import Field, ValidationError

from . import api, mechanics, patches
from .corpus import load
from .textutil import revision_of


_PARAGRAPH_BREAK = re.compile(r"\r?\n[ \t]*\r?\n")

def _edge_spans(text: str, start: int, end: int) -> list[dict[str, Any]]:
    """Preserve partial words and trailing spaces created by artificial boundaries."""
    spans = []
    if start and not text[start - 1].isspace() and not text[start].isspace():
        stop = start + 1
        while stop < end and not text[stop].isspace():
            stop += 1
        spans.append((0, stop - start))
    if end < len(text):
        stop = end
        if text[end - 1] in " \t":
            while stop > start and text[stop - 1] in " \t":
                stop -= 1
        elif not text[end].isspace() and not text[end - 1].isspace():
            while stop > start and not text[stop - 1].isspace():
                stop -= 1
        if stop < end:
            spans.append((stop - start, end - start))
    return [{"start": a, "end": b, "kind": "chunk_edge"} for a, b in sorted(set(spans))]


def project_detected_spans(spans: list[dict[str, Any]], start: int, end: int) -> list[dict[str, Any]]:
    """Translate sorted, disjoint document detections into the slice's offsets."""
    first = bisect_right(spans, start, key=lambda span: span["end"])
    last = bisect_left(spans, end, key=lambda span: span["start"])
    return [{**span, "start": max(start, span["start"]) - start, "end": min(end, span["end"]) - start}
            for span in spans[first:last]]


def document_chunks(
    text: str, limit: int, protected_spans: list[dict[str, Any]] | None = None,
    *, detected_spans: list[dict[str, Any]] | None = None,
) -> Iterator[tuple[int, str, list[dict[str, Any]]]]:
    """Split at prose boundaries and isolate fragments of overlong protected passages."""
    if limit < 1:
        raise ValueError("chunk limit must be positive")

    detected = mechanics.detect_protected(text) if detected_spans is None else detected_spans
    # A reference may be defined in another chunk. Carry globally detected
    # links along with user protections, keeping their original offsets.
    links = [span for span in detected if span["kind"] == "markdown_link"]
    projected = []
    for span in sorted([*(protected_spans or []), *links], key=lambda sp: sp["start"]):
        if span["end"] <= span["start"]:
            continue
        if projected and span["start"] < projected[-1]["end"]:
            projected[-1]["end"] = max(projected[-1]["end"], span["end"])
            if projected[-1]["kind"] != span["kind"]:
                projected[-1]["kind"] = "user"
        else:
            projected.append(span.copy())
    quotes = mechanics._quote_ranges(text, detected, protected_spans)
    ranges = sorted([(sp["start"], sp["end"]) for sp in [*detected, *projected]] + quotes)
    merged: list[tuple[int, int]] = []
    for left, right in ranges:
        if merged and left < merged[-1][1]:
            merged[-1] = merged[-1][0], max(merged[-1][1], right)
        else:
            merged.append((left, right))
    paragraph_ends = [match.end() for match in _PARAGRAPH_BREAK.finditer(text)]
    projected_starts = [span["start"] for span in projected]
    projected_ends = [span["end"] for span in projected]
    start = index = 0
    while start < len(text):
        end = min(start + limit, len(text))
        if end - start > 1 and text[end - 1:end + 1] == "\r\n":
            end -= 1
        first = bisect_right(projected_ends, start)
        last = bisect_left(projected_starts, end)
        # Reserve two slots for the edges of a partial token or whitespace run.
        if last - first > 254:
            last = first + 254
            end = projected_starts[last]
        active = projected[first:last]
        protected = []
        while index < len(merged) and merged[index][1] <= start:
            index += 1
        if index < len(merged) and merged[index][0] <= start and (merged[index][0] < start or merged[index][1] > end):
            end = min(end, merged[index][1])
            protected = [{"start": 0, "end": end - start, "kind": "document"}]
        elif end < len(text):
            paragraph = bisect_right(paragraph_ends, end)
            if paragraph and paragraph_ends[paragraph - 1] > start:
                end = paragraph_ends[paragraph - 1]
            else:
                newline = text.rfind("\n", start, end)
                space = max(text.rfind(" ", start, end), text.rfind("\t", start, end))
                if newline > start:
                    end = newline + 1
                elif space > start:
                    end = space
            for i in range(index, len(merged)):
                left, right = merged[i]
                if left >= end:
                    break
                if end < right:
                    end = left if left > start else right
                    break
        chunk = text[start:end]
        if not protected:
            protected = _edge_spans(text, start, end)
            protected.extend({"start": max(start, sp["start"]) - start, "end": min(end, sp["end"]) - start,
                              "kind": sp["kind"]} for sp in active if sp["start"] < end)
        yield start, chunk, protected
        start = end


class _ChunkEdits(api._Strict):
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    validation_context: api.ValidationContext
    patches: list[api.Patch] = Field(max_length=256)


class _DocumentEdits(api.ProtectedSpansInput):
    document_revision: str = Field(pattern=r"^sha256:[0-9a-f]{64}(:spans:[0-9a-f]{64})?$")
    chunks: list[_ChunkEdits]
    document_patches: list[api.Patch] = Field(default_factory=list, max_length=256)
    include_revised_text: bool = True


def validate_document(text: str, specification: dict[str, Any]) -> dict[str, Any]:
    """Validate reviewed patches locally, then check their combined effect on the original."""
    try:
        plan = _DocumentEdits.model_validate(specification)
    except ValidationError as exc:
        fields = [{"field": ".".join(str(k) for k in e["loc"]), "problem": e["type"]} for e in exc.errors()[:12]]
        return api.envelope("invalid_input", {"fields": fields}, error={
            "code": "argument_validation", "message": "Invalid document edit plan.",
            "suggested_action": "Each chunk needs start, end, validation_context and patches. Document patches use the original document.",
            "retryable": True})
    if revision_of(text) != plan.document_revision.partition(":spans:")[0]:
        return api._error("invalid_input", "revision_mismatch", "The document changed after it was checked.",
                          "Check the current document and review its patches.")
    manual, issues = patches.resolve_spans(text, [sp.model_dump() for sp in plan.protected_spans])
    if issues or patches.checked_revision(text, manual) != plan.document_revision:
        return api._error("invalid_input", "protected_spans_mismatch", "The document protections differ from the check.",
                          "Copy the document's saved protected_spans into the edit plan.")
    groups = sorted(plan.chunks, key=lambda group: group.start)
    seen_starts: set[int] = set()
    previous_end = 0
    for group in groups:
        if group.start in seen_starts:
            return api._error("invalid_input", "duplicate_chunk", "A chunk was supplied more than once.",
                              "Group each chunk's edits together.")
        if group.start >= len(text):
            return api._error("invalid_input", "unknown_chunk", f"No source text starts at {group.start}.",
                              "Use the start offset supplied by check --chunked.")
        if not group.start < group.end <= len(text) or group.end - group.start > api.MAX_TEXT:
            return api._error("invalid_input", "chunk_mismatch", f"Invalid chunk bounds at offset {group.start}.",
                              "Use the offsets returned by check --chunked.")
        if group.start < previous_end:
            return api._error("invalid_input", "chunk_overlap", f"Chunks overlap at offset {group.start}.",
                              "Submit disjoint checked chunks.")
        seen_starts.add(group.start)
        previous_end = group.end

    combined = [{**patch.model_dump(), "patch_id": f"document/{patch.patch_id}"} for patch in plan.document_patches]
    detected, structure = mechanics.detect_protected_with_structure(text)
    protected = [*manual, *detected]
    current_spans = {}
    for start, chunk, spans in document_chunks(text, api.MAX_TEXT, manual, detected_spans=detected):
        # Document-wide protections still apply to plans made with older
        # chunk boundaries. Artificial chunk edges belong to the saved slice.
        protected.extend({**sp, "start": sp["start"] + start, "end": sp["end"] + start}
                         for sp in spans if sp["kind"] == "document")
        if start in seen_starts:
            current_spans[start, start + len(chunk)] = spans
    rule_ids = set(load().rules)
    max_size = len(text) + (api.MAX_TEXT if plan.document_patches else 0)
    for group in groups:
        start, end = group.start, group.end
        chunk = text[start:end]
        context = group.validation_context
        if revision_of(chunk) != context.text_revision.partition(":spans:")[0]:
            return api._error("invalid_input", "chunk_mismatch", f"Chunk at offset {start} differs from its check.",
                              "Use the offsets and validation context returned by check --chunked.")

        supplied = context.protected_spans
        if supplied:
            resolved, issues = patches.resolve_spans(chunk, [span.model_dump() for span in supplied])
        elif ":spans:" in context.text_revision:
            resolved, issues = current_spans.get((start, end), []), []
        else:
            resolved, issues = [], []
        if issues or patches.checked_revision(chunk, resolved) != context.text_revision:
            return api._error("invalid_input", "protected_spans_mismatch", f"Protections differ at offset {start}.",
                              "Use the validation context returned for this chunk.")

        edges = _edge_spans(text, start, end)
        spans = [*resolved, *edges]
        # A reviewed document edit can cross a split word. Keep actual saved
        # protections in the final pass and enforce artificial edges locally.
        document_spans = [sp for sp in resolved if sp not in edges] if plan.document_patches else spans
        protected.extend({**sp, "start": sp["start"] + start, "end": sp["end"] + start} for sp in document_spans)
        result = patches.validate(chunk, [p.model_dump() for p in group.patches],
                                  [*spans, *project_detected_spans(detected, start, end)], rule_ids, api.MAX_TEXT * 2)
        if not result["valid"]:
            return api.envelope("ok", {**result, "chunk_start": start, "all_patches_checked": False})
        for local in result["resolved_patches"]:
            combined.append({**local, "start": start + local["start"], "end": start + local["end"],
                             "patch_id": f"{start}/{local['patch_id']}"})
        max_size += 2 * api.MAX_TEXT - len(chunk)
    result = patches.validate(text, combined, protected, rule_ids, max_size, markdown_structure=structure)
    if not plan.include_revised_text:
        result["revised_text"] = None
    return api.envelope("ok", result)
