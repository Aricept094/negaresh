"""Document-level chunking with offsets in the original UTF-8 text's code points."""
from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Any

from pydantic import Field, ValidationError

from . import api, mechanics, patches
from .corpus import load
from .textutil import revision_of


def _edge_spans(text: str, start: int, end: int) -> list[dict[str, Any]]:
    """Preserve partial words and trailing spaces created by artificial boundaries."""
    chunk = text[start:end]
    spans = []
    if start and not text[start - 1].isspace() and not chunk[0].isspace():
        prefix = re.match(r"\S+", chunk)
        spans.append((0, prefix.end()))
    if end < len(text):
        suffix = re.search(r"[ \t]+\Z", chunk)
        if suffix is None and not text[end].isspace() and not chunk[-1].isspace():
            suffix = re.search(r"\S+\Z", chunk)
        if suffix is not None:
            spans.append(suffix.span())
    return [{"start": a, "end": b, "kind": "chunk_edge"} for a, b in sorted(set(spans))]


def document_chunks(text: str, limit: int, protected_spans: list[dict[str, Any]] | None = None) -> Iterator[tuple[int, str, list[dict[str, Any]]]]:
    """Split at prose boundaries and isolate fragments of overlong protected passages."""
    if limit < 1:
        raise ValueError("chunk limit must be positive")

    # Merge overlapping user spans for projection only. The document revision
    # retains every original label and boundary.
    manual = []
    for span in sorted(protected_spans or [], key=lambda sp: sp["start"]):
        if span["end"] <= span["start"]:
            continue
        if manual and span["start"] < manual[-1]["end"]:
            manual[-1]["end"] = max(manual[-1]["end"], span["end"])
            if manual[-1]["kind"] != span["kind"]:
                manual[-1]["kind"] = "user"
        else:
            manual.append(span.copy())
    detected = mechanics.detect_protected(text)
    ranges = sorted([(sp["start"], sp["end"]) for sp in [*detected, *manual]] + mechanics._quote_ranges(text, detected))
    merged: list[tuple[int, int]] = []
    for left, right in ranges:
        if merged and left < merged[-1][1]:
            merged[-1] = merged[-1][0], max(merged[-1][1], right)
        else:
            merged.append((left, right))
    start = index = 0
    while start < len(text):
        end = min(start + limit, len(text))
        active = [sp for sp in manual if sp["start"] < end and start < sp["end"]]
        # Reserve two slots for the edges of a partial token or whitespace run.
        if len(active) > 254:
            end = active[254]["start"]
            active = active[:254]
        protected = []
        while index < len(merged) and merged[index][1] <= start:
            index += 1
        if index < len(merged) and merged[index][0] <= start and (merged[index][0] < start or merged[index][1] > end):
            end = min(end, merged[index][1])
            protected = [{"start": 0, "end": end - start, "kind": "document"}]
        elif end < len(text):
            for separator in ("\n\n", "\n", " "):
                cut = text.rfind(separator, start, end)
                if cut > start:
                    end = cut if separator == " " else cut + len(separator)
                    break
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
    include_revised_text: bool = True


def validate_document(text: str, specification: dict[str, Any]) -> dict[str, Any]:
    """Validate reviewed patches locally, then check their combined effect on the original."""
    try:
        plan = _DocumentEdits.model_validate(specification)
    except ValidationError as exc:
        fields = [{"field": ".".join(str(k) for k in e["loc"]), "problem": e["type"]} for e in exc.errors()[:12]]
        return api.envelope("invalid_input", {"fields": fields}, error={
            "code": "argument_validation", "message": "Invalid document edit plan.",
            "suggested_action": "Each chunk needs start, end, validation_context and patches.", "retryable": True})
    if revision_of(text) != plan.document_revision.partition(":spans:")[0]:
        return api._error("invalid_input", "revision_mismatch", "The document changed after it was checked.",
                          "Check the current document and review its patches.")
    manual, issues = patches.resolve_spans(text, [sp.model_dump() for sp in plan.protected_spans])
    if issues or patches.checked_revision(text, manual) != plan.document_revision:
        return api._error("invalid_input", "protected_spans_mismatch", "The document protections differ from the check.",
                          "Copy the document's saved protected_spans into the edit plan.")
    groups = {g.start: g for g in plan.chunks}
    if len(groups) != len(plan.chunks):
        return api._error("invalid_input", "duplicate_chunk", "A chunk was supplied more than once.",
                          "Group each chunk's edits together.")
    combined = []
    protected = [*manual, *mechanics.detect_protected(text)]
    rule_ids = set(load().rules)
    max_size = len(text)
    for start, chunk, spans in document_chunks(text, api.MAX_TEXT, manual):
        protected.extend({**sp, "start": sp["start"] + start, "end": sp["end"] + start} for sp in spans)
        group = groups.pop(start, None)
        if group is None:
            continue
        if group.end != start + len(chunk) or patches.checked_revision(chunk, spans) != group.validation_context.text_revision:
            return api._error("invalid_input", "chunk_mismatch", f"Chunk at offset {start} differs from its check.",
                              "Use the offsets and validation context returned by check --chunked.")
        supplied = group.validation_context.protected_spans
        if supplied:
            resolved, issues = patches.resolve_spans(chunk, [span.model_dump() for span in supplied])
            if issues or patches.checked_revision(chunk, resolved) != group.validation_context.text_revision:
                return api._error("invalid_input", "protected_spans_mismatch", f"Protections differ at offset {start}.",
                                  "Use the validation context returned for this chunk.")
        result = patches.validate(chunk, [p.model_dump() for p in group.patches],
                                  [*spans, *mechanics.detect_protected(chunk)], rule_ids, api.MAX_TEXT * 2)
        if not result["valid"]:
            return api.envelope("ok", {**result, "chunk_start": start, "all_patches_checked": False})
        for local in result["resolved_patches"]:
            combined.append({**local, "start": start + local["start"], "end": start + local["end"],
                             "patch_id": f"{start}/{local['patch_id']}"})
        max_size += 2 * api.MAX_TEXT - len(chunk)
    if groups:
        return api._error("invalid_input", "unknown_chunk", f"No checked chunk starts at {min(groups)}.",
                          "Use the start offset supplied by check --chunked.")
    result = patches.validate(text, combined, protected, rule_ids, max_size)
    if not plan.include_revised_text:
        result["revised_text"] = None
    return api.envelope("ok", result)
