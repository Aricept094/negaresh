"""Long documents must preserve source boundaries and validate all selected edits together."""
import json
import subprocess
import sys

import pytest

from negaresh import api, mechanics
from negaresh.document import document_chunks, validate_document
from negaresh.textutil import revision_of


def _plan(text, limit):
    groups = []
    for start, chunk, protected in document_chunks(text, limit):
        result = mechanics.check(chunk, profile_id="professional", protected_spans=protected)
        groups.append({"start": start, "end": start + len(chunk),
                       "validation_context": result["validation_context"], "patches": result["auto_patch_set"]})
    return {"document_revision": revision_of(text), "chunks": groups}


@pytest.mark.parametrize("text", [
    "یک گزارش خوب برای خواننده مفید است.",
    "بند نخست  \r\nبند بعدی.\r\n",
    "می‌پذیرند",
    "یادداشت «متن يك نقل» و توضیح.",
    "مثال: `يك واژه` با توضیح.",
])
def test_artificial_edges_do_not_create_automatic_edits(text, monkeypatch):
    assert not mechanics.check(text, profile_id="professional")["auto_patch_set"]
    for limit in range(1, len(text) + 1):
        monkeypatch.setattr(api, "MAX_TEXT", limit)
        plan = _plan(text, limit)
        assert not any(group["patches"] for group in plan["chunks"]), (text, limit)
        data = validate_document(text, plan)["data"]
        assert data["valid"] and data["revised_text"] == text


def test_repeated_chunk_ids_and_original_offsets(monkeypatch):
    monkeypatch.setattr(api, "MAX_TEXT", 12)
    text = "يك متن.\r\n" * 4
    plan = _plan(text, api.MAX_TEXT)
    data = validate_document(text, plan)["data"]
    assert data["valid"] and data["revised_text"] == text.replace("يك", "یک")
    assert len(set(data["applied_patch_ids"])) == 8
    for patch in data["resolved_patches"]:
        assert text[patch["start"]:patch["end"]] == patch["before"]
    # Allow sparse plans and any ordering. A changed unedited chunk is still stale.
    plan["chunks"] = plan["chunks"][1:3][::-1]
    result = validate_document(text, plan)["data"]
    assert result["valid"] and result["revised_text"].startswith("يك متن.")
    assert validate_document(text + "!", plan)["error"]["code"] == "revision_mismatch"


def test_invalid_document_plans(monkeypatch):
    monkeypatch.setattr(api, "MAX_TEXT", 9)
    text = "متن آغاز. متن پایان."
    plan = _plan(text, api.MAX_TEXT)
    first, second = plan["chunks"][:2]
    for groups, code in [
        ([first, first], "duplicate_chunk"), ([{**first, "start": len(text)}], "unknown_chunk"),
        ([{**first, "end": first["end"] + 1}], "chunk_mismatch"),
        ([{**first, "validation_context": second["validation_context"]}], "chunk_mismatch"),
        ([{**first, "validation_context": {**first["validation_context"],
                                          "protected_spans": [{"start": 0, "end": 1}]}}], "protected_spans_mismatch"),
    ]:
        out = validate_document(text, {**plan, "chunks": groups})
        assert out["error"]["code"] == code


def test_document_cli_rejects_late_failure_without_partial_output(tmp_path):
    text = "يك متن.\r\n" + ("الف " * 3900).rstrip() + "\r\nپايان."
    draft, plan_file, out = (tmp_path / n for n in ("draft.txt", "plan.json", "result.txt"))
    draft.write_bytes(text.encode())
    def cli(*args):
        return subprocess.run([sys.executable, "-m", "negaresh.cli", *args], capture_output=True)
    checked = json.loads(cli("check", draft, "--chunked").stdout)
    plan = {"document_revision": checked["document_revision"], "chunks": [
        {"start": c["start"], "end": c["end"], "validation_context": c["check"]["validation_context"],
         "patches": c["check"]["auto_patch_set"]} for c in checked["chunks"]]}
    plan_file.write_text(json.dumps(plan), encoding="utf-8")
    assert cli("validate", draft, plan_file, "--out", out).returncode == 0
    expected = text.replace("يك", "یک").replace("پايان", "پایان").encode()
    assert out.read_bytes() == expected
    last = plan["chunks"][-1]
    last["patches"][0]["before"] = "غلط"
    plan_file.write_text(json.dumps(plan), encoding="utf-8")
    failed = cli("validate", draft, plan_file, "--out", out)
    assert failed.returncode and json.loads(failed.stdout)["data"]["chunk_start"] == last["start"]
    assert out.read_bytes() == expected

def test_edits_from_adjacent_chunks_cannot_both_insert_at_shared_offset(monkeypatch):
    monkeypatch.setattr(api, "MAX_TEXT", 7)
    text = "ابتدا.\nسپس."
    plan = _plan(text, api.MAX_TEXT)
    first, second = plan["chunks"]
    for group, offset in [(first, first["end"]), (second, 0)]:
        group["patches"] = [{"patch_id": "p", "start": offset, "end": offset, "before": "", "after": " "}]
        assert validate_document(text, {**plan, "chunks": [group]})["data"]["valid"]
    result = validate_document(text, plan)["data"]
    assert not result["valid"] and result["issues"][0]["code"] == "overlap"


def test_output_failure_preserves_existing_file(tmp_path, monkeypatch):
    from negaresh import cli
    target = tmp_path / "out.txt"
    target.write_bytes(b"old")
    def denied(*args):
        raise PermissionError(13, "access denied")
    monkeypatch.setattr(cli.os, "replace", denied)
    assert not cli._write_revised(str(target), "تازه")
    assert target.read_bytes() == b"old"
    assert list(tmp_path.iterdir()) == [target]


def test_hidden_response_still_writes_requested_file(tmp_path):
    draft, spec, out = (tmp_path / n for n in ("draft.txt", "plan.json", "out.txt"))
    draft.write_bytes("متن.\r\n".encode())
    spec.write_text('{"patches": [], "include_revised_text": false}', encoding="utf-8")
    result = subprocess.run([sys.executable, "-m", "negaresh.cli", "validate", draft, spec, "--out", out],
                            capture_output=True, check=True)
    assert json.loads(result.stdout)["data"]["revised_text"] is None
    assert out.read_bytes() == draft.read_bytes()


@pytest.mark.parametrize("chunked", [False, True])
def test_cli_resolves_named_protections_and_carries_them_into_validation(tmp_path, chunked):
    draft, spans_file, plan_file = [tmp_path / n for n in ("draft.txt", "spans.json", "plan.json")]
    draft.write_text("نام يك شخص. يك متن.", encoding="utf-8")
    spans_file.write_text(json.dumps([{"locator": {"text": "يك شخص"}, "kind": "name"}]), encoding="utf-8")
    def cli(*args):
        return subprocess.run([sys.executable, "-m", "negaresh.cli", *args], capture_output=True)
    proc = cli("check", draft, "--protect", spans_file, *(["--chunked"] if chunked else []))
    assert proc.returncode == 0
    checked = json.loads(proc.stdout)
    data = checked["chunks"][0]["check"] if chunked else checked["data"]
    assert data["auto_patch_set"] and all(p["start"] >= 11 for p in data["auto_patch_set"])
    change = {"patch_id": "p", "before": "ي", "after": "ی", "start": 4, "end": 5}
    if chunked:
        c = checked["chunks"][0]
        plan = {"document_revision": checked["document_revision"], "protected_spans": checked["protected_spans"],
                "chunks": [{"start": c["start"], "end": c["end"],
                            "validation_context": data["validation_context"], "patches": [change]}]}
    else:
        plan = {**data["validation_context"], "patches": [change]}
    plan_file.write_text(json.dumps(plan), encoding="utf-8")
    proc = cli("validate", draft, plan_file)
    assert proc.returncode == 1 and json.loads(proc.stdout)["data"]["issues"][0]["code"] == "protected_span"
    if chunked:
        plan["protected_spans"] = []
        plan_file.write_text(json.dumps(plan), encoding="utf-8")
        proc = cli("validate", draft, plan_file)
        assert proc.returncode == 1 and json.loads(proc.stdout)["error"]["code"] == "protected_spans_mismatch"


def test_dense_protections_fit_chunk_api_without_gaps():
    text = "نام " * 256
    spans = [{"start": i, "end": i + 2, "kind": "name"} for i in range(0, len(text), 4)]
    chunks = list(document_chunks(text, api.MAX_TEXT, spans))
    assert len(chunks) > 1 and "".join(ch for _, ch, _ in chunks) == text
    covered = set()
    for start, chunk, local in chunks:
        checked = api.call("check_mechanics", {"text": chunk, "protected_spans": local})[0]
        assert checked["status"] == "ok"
        for span in local:
            covered.update(range(start + span["start"], start + span["end"]))
    assert all(set(range(sp["start"], sp["end"])) <= covered for sp in spans)
