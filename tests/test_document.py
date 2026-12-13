"""Long documents must preserve source boundaries and validate all selected edits together."""
import json
import subprocess
import sys

import pytest

from negaresh import api, mechanics
from negaresh.document import _edge_spans, document_chunks, validate_document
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
    "بند نخست    \r\nبند بعدی.\r\n",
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


@pytest.mark.parametrize("middle", ["ا" * 11000 + " ", "الف" + " " * 11000])
@pytest.mark.parametrize("tail,end_adjustment", [("پیوست", 2), ("پیوست \t \n", 1)])
def test_chunk_edge_protection_stops_at_the_nearest_separator(middle, tail, end_adjustment):
    text = middle + tail
    end = len(text) - end_adjustment
    expected_start = len(middle) if end_adjustment == 2 else len(middle) + len("پیوست")
    assert _edge_spans(text, 0, end) == [{"start": expected_start, "end": end, "kind": "chunk_edge"}]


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
    assert not cli._write_revised(target, "تازه", cli._output_state(target))
    assert target.read_bytes() == b"old"
    assert list(tmp_path.iterdir()) == [target]


@pytest.mark.parametrize("chunked", [False, True])
@pytest.mark.parametrize("source_state", ["unchanged", "changed", "removed"])
def test_in_place_save_rechecks_the_original_before_replacing_it(tmp_path, monkeypatch, chunked, source_state):
    from negaresh import cli

    draft = tmp_path / "draft.txt"
    plan = tmp_path / "plan.json"
    original = "يك متن.\r\n"
    concurrent = "متنِ تازهٔ نویسنده.\r\n".encode()
    draft.write_bytes(original.encode())
    edits = _plan(original, api.MAX_TEXT) if chunked else mechanics.check(original)["auto_patch_set"]
    plan.write_text(json.dumps(edits), encoding="utf-8")
    new_file = cli.tempfile.NamedTemporaryFile

    def stage(*args, **kwargs):
        if source_state == "changed":
            draft.write_bytes(concurrent)
        elif source_state == "removed":
            draft.unlink()
        return new_file(*args, **kwargs)

    monkeypatch.setattr(cli.tempfile, "NamedTemporaryFile", stage)
    monkeypatch.setattr(cli, "_out", lambda _: None)
    status = cli.main(["validate", str(draft), str(plan), "--out", str(draft)])
    if source_state == "removed":
        assert status == 2
        assert set(tmp_path.iterdir()) == {plan}
    else:
        assert status == (2 if source_state == "changed" else 0)
        assert draft.read_bytes() == (concurrent if source_state == "changed"
                                      else original.replace("يك", "یک").encode())
        assert set(tmp_path.iterdir()) == {draft, plan}


@pytest.mark.parametrize("output_state", ["unchanged", "created", "rewritten", "removed", "replaced"])
def test_cli_preserves_concurrent_changes_to_separate_output(tmp_path, monkeypatch, capsys, output_state):
    from negaresh import cli

    draft, plan, out = (tmp_path / name for name in ("draft.txt", "plan.json", "out.txt"))
    draft.write_bytes(b"validated text")
    plan.write_bytes(b"[]")
    if output_state != "created":
        out.write_bytes(b"old output")
    new_file = cli.tempfile.NamedTemporaryFile

    def stage(*args, **kwargs):
        if output_state in {"created", "rewritten"}:
            out.write_bytes(b"newer output from another editor")
        elif output_state == "removed":
            out.unlink()
        elif output_state == "replaced":
            replacement = tmp_path / "replacement.txt"
            replacement.write_bytes(b"new output")  # same size as the original
            replacement.replace(out)
        return new_file(*args, **kwargs)

    monkeypatch.setattr(cli.tempfile, "NamedTemporaryFile", stage)
    monkeypatch.setattr(cli, "_out", lambda _: None)
    status = cli.main(["validate", str(draft), str(plan), "--out", str(out)])
    if output_state == "unchanged":
        assert status == 0 and out.read_bytes() == draft.read_bytes()
    else:
        assert status == 2 and "the output changed during validation" in capsys.readouterr().err
        if output_state == "removed":
            assert not out.exists()
        else:
            expected = b"new output" if output_state == "replaced" else b"newer output from another editor"
            assert out.read_bytes() == expected
    assert not list(tmp_path.glob(".negaresh-*"))


def test_hidden_response_still_writes_requested_file(tmp_path):
    draft, spec, out = (tmp_path / n for n in ("draft.txt", "plan.json", "out.txt"))
    draft.write_bytes("متن.\r\n".encode())
    spec.write_text('{"patches": [], "include_revised_text": false}', encoding="utf-8")
    result = subprocess.run([sys.executable, "-m", "negaresh.cli", "validate", draft, spec, "--out", out],
                            capture_output=True, check=True)
    assert json.loads(result.stdout)["data"]["revised_text"] is None
    assert out.read_bytes() == draft.read_bytes()


@pytest.mark.parametrize("raw,field", [
    ('[{"patch_id":"p","start":0,"end":1,"before":"م","after":"م","after":"ب"}]', "after"),
    ('{"patches":[],"patches":[{"patch_id":"p","start":0,"end":1,"before":"م","after":"ب"}]}', "patches"),
    ('{"document_revision":"sha256:pending","chunks":[],"chunks":[]}', "chunks"),
])
def test_cli_rejects_duplicate_edit_plan_fields_before_writing(tmp_path, raw, field):
    draft, spec, output = (tmp_path / name for name in ("draft.txt", "plan.json", "out.txt"))
    draft.write_text("متن", encoding="utf-8")
    spec.write_text(raw, encoding="utf-8")
    output.write_bytes(b"existing output")
    result = subprocess.run([sys.executable, "-m", "negaresh.cli", "validate", draft, spec, "--out", output],
                            capture_output=True)
    assert result.returncode == 2 and f"duplicate field '{field}'".encode() in result.stderr
    assert output.read_bytes() == b"existing output"


def test_cli_rejects_duplicate_protected_span_fields(tmp_path):
    draft, spans = (tmp_path / name for name in ("draft.txt", "protections.json"))
    draft.write_text("يك متن", encoding="utf-8")
    spans.write_text('[{"locator":{"text":"يك","text":"متن"}}]', encoding="utf-8")
    result = subprocess.run([sys.executable, "-m", "negaresh.cli", "check", draft, "--protect", spans, "--chunked"],
                            capture_output=True)
    assert result.returncode == 2 and b"duplicate field 'text'" in result.stderr
    assert result.stdout == b""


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


@pytest.mark.parametrize("target", ["./كتاب.md", "./كتاب\u00a0من.md", "./كتاب\u202fمن.md"])
def test_reference_target_remains_protected_when_definition_is_in_another_chunk(monkeypatch, target):
    monkeypatch.setattr(api, "MAX_TEXT", 44)
    definition = f"[يادداشت]: {target}"
    text = "[يك گزارش][يادداشت] و يك یادداشت.\n\n" + definition
    plan = _plan(text, api.MAX_TEXT)
    assert len(plan["chunks"]) == 2
    data = validate_document(text, plan)["data"]
    assert data["valid"]
    assert data["revised_text"] == "[یک گزارش][يادداشت] و یک یادداشت.\n\n" + definition


def test_footnote_marker_protection_crosses_chunks(monkeypatch):
    monkeypatch.setattr(api, "MAX_TEXT", 44)
    text = "در يك گزارش[^يادداشت] توضیح دادیم.\n\n[^يادداشت]: اين يك توضیح است."
    plan = _plan(text, api.MAX_TEXT)
    assert len(plan["chunks"]) == 2
    data = validate_document(text, plan)["data"]
    assert data["valid"]
    assert data["revised_text"] == "در یک گزارش[^يادداشت] توضیح دادیم.\n\n[^يادداشت]: این یک توضیح است."


def test_long_metadata_is_protected_in_every_chunk(monkeypatch):
    monkeypatch.setattr(api, "MAX_TEXT", 44)
    header = "---\nlarge: >\n" + "  پيش‌نويس و يك گزارش.\n" * 6 + "---"
    text = header + "\n\nمتن يك گزارش."
    plan = _plan(text, api.MAX_TEXT)
    assert all(not c["patches"] for c in plan["chunks"] if c["end"] <= len(header))
    result = validate_document(text, plan)["data"]
    assert result["valid"]
    assert result["revised_text"] == header + "\n\nمتن یک گزارش."


@pytest.mark.parametrize("line_end,blank_line", [("\n", ""), ("\r\n", ""), ("\r\n", " \t ")])
def test_chunk_prefers_complete_paragraphs_across_line_endings(line_end, blank_line):
    paragraph = line_end.join([
        "لازم به ذکر است که راه باز است.",
        "لازم به ذکر است که دستگاه آماده است.",
    ])
    first = line_end.join(["متن نخست برای گزارش روزانه آماده است.", blank_line, ""])
    text = first + paragraph
    chunks = list(document_chunks(text, 75))
    assert [chunk for _, chunk, _ in chunks] == [first, paragraph]
    findings = [(start + finding["start"], finding["rule_ids"])
                for start, chunk, protected in chunks
                for finding in mechanics.check(chunk, profile_id="professional", protected_spans=protected)["findings"]
                if finding["check"] == "M16"]
    whole = mechanics.check(text, profile_id="professional")["findings"]
    assert findings
    assert findings == [(f["start"], f["rule_ids"]) for f in whole if f["check"] == "M16"]


def test_chunk_does_not_split_crlf_at_length_limit():
    text = "گزارش\r\nپایان."
    chunks = list(document_chunks(text, len("گزارش\r")))
    assert "".join(chunk for _, chunk, _ in chunks) == text
    assert all(not chunk.endswith("\r") for _, chunk, _ in chunks)


def test_saved_crlf_plan_validates_after_paragraph_chunking_changes(monkeypatch):
    monkeypatch.setattr(api, "MAX_TEXT", 75)
    first = "متن نخست برای گزارش روزانه آماده است.\r\n\r\n"
    leading = "لازم به ذکر است که راه باز است.\r\n"
    trailing = "لازم به ذکر است که دستگاه يك متن دارد."
    text = first + leading + trailing
    saved_start = len(first + leading)
    assert saved_start not in {start for start, _, _ in document_chunks(text, api.MAX_TEXT)}
    check = mechanics.check(trailing)
    plan = {"document_revision": revision_of(text), "chunks": [
        {"start": saved_start, "end": len(text), "validation_context": check["validation_context"],
         "patches": check["auto_patch_set"]},
    ]}
    result = validate_document(text, plan)["data"]
    assert result["valid"] and result["revised_text"] == text.replace("يك", "یک")
    assert result["resolved_patches"][0]["start"] == text.index("ي")


def test_saved_chunk_still_respects_document_wide_protection(monkeypatch):
    monkeypatch.setattr(api, "MAX_TEXT", 42)
    text = "«متن نقل. " + "جمله بدون تغییر. " * 6 + "يك پایان.»"
    start = text.index("يك")
    chunk = text[start:]
    plain_check = mechanics.check(chunk)
    assert plain_check["auto_patch_set"]
    plan = {"document_revision": revision_of(text), "chunks": [
        {"start": start, "end": len(text), "validation_context": plain_check["validation_context"],
         "patches": plain_check["auto_patch_set"]},
    ]}
    result = validate_document(text, plan)["data"]
    assert not result["valid"] and result["issues"][0]["code"] == "protected_span"


def test_overlapping_saved_slices_are_rejected(monkeypatch):
    monkeypatch.setattr(api, "MAX_TEXT", 12)
    text = "گزارش نخست. سپس."
    plan = {"document_revision": revision_of(text), "chunks": [
        {"start": start, "end": end, "validation_context": {"text_revision": revision_of(text[start:end])}, "patches": []}
        for start, end in [(0, 10), (6, len(text))]
    ]}
    assert validate_document(text, plan)["error"]["code"] == "chunk_overlap"


def test_cli_summarizes_document_truncation_and_accepts_a_smaller_chunk_size(tmp_path):
    text = "در يك گزارش.\r\n" * 180
    source, plan_path, output = (tmp_path / p for p in ("draft.txt", "plan.json", "result.txt"))
    source.write_bytes(text.encode("utf-8"))

    def cli(*args):
        return subprocess.run([sys.executable, "-m", "negaresh.cli", *args], check=True, capture_output=True)

    truncated = json.loads(cli("check", source, "--chunked").stdout)
    assert truncated["truncated"]
    for field in ("findings_omitted", "auto_patch_set_omitted"):
        assert truncated[field] > 0
        assert truncated[field] == sum(item["check"][field] for item in truncated["chunks"])

    complete = json.loads(cli("check", source, "--chunk-size", "350").stdout)
    assert not complete["truncated"] and complete["findings_omitted"] == complete["auto_patch_set_omitted"] == 0
    assert len(complete["chunks"]) > 1
    assert complete["document_revision"] == truncated["document_revision"]
    assert all(len(item["original_text"]) <= 350 for item in complete["chunks"])
    plan = {"document_revision": complete["document_revision"], "protected_spans": complete["protected_spans"],
            "chunks": [{"start": item["start"], "end": item["end"], "validation_context": item["check"]["validation_context"],
                        "patches": item["check"]["auto_patch_set"]} for item in complete["chunks"]]}
    plan_path.write_text(json.dumps(plan), encoding="utf-8")
    cli("validate", source, plan_path, "--out", output)
    assert output.read_bytes() == text.replace("يك", "یک").encode("utf-8")


@pytest.mark.parametrize("text,chunk_size,spans_seam", [
    ("طرح اجرا خواهد شد. گزارش منتشر خواهد شد. تصمیم اعلام خواهد شد.", 24, False),
    ("او این محصول را به عنوان نمونه معرفی کرد.", 18, True),
    ("جلسه مورد استفاده قرار گرفت.", 14, True),
    ("نقل کد `مورد استفاده قرار گرفت`. جلسه مورد استفاده قرار گرفت.", 16, True),
    ("او گفت «مورد استفاده قرار گرفت». جلسه مورد استفاده قرار گرفت.", 16, True),
])
def test_cli_advisory_findings_keep_document_context_across_forced_splits(tmp_path, text, chunk_size, spans_seam):
    draft = tmp_path / "draft.txt"
    draft.write_text(text, encoding="utf-8")
    def cli(profile):
        result = subprocess.run(
            [sys.executable, "-m", "negaresh.cli", "check", draft, "--chunk-size", str(chunk_size),
             "--profile", profile], check=True, capture_output=True,
        )
        return json.loads(result.stdout)

    doc = cli("professional")
    expected = [(f["start"], f["end"], f["rule_ids"])
                for f in mechanics.check(text, profile_id="professional")["findings"] if f["check"] in {"M15", "M16"}]
    actual = [(chunk["start"] + f["start"], chunk["start"] + f["end"], f["rule_ids"])
              for chunk in doc["chunks"] for f in chunk["check"]["findings"] if f["check"] in {"M15", "M16"}]
    actual += [(f["start"], f["end"], f["rule_ids"]) for f in doc["spanning_findings"]]
    assert expected and sorted(actual) == sorted(expected)
    assert bool(doc["spanning_findings"]) == spans_seam
    assert all(f["action"] == "flag" and f["candidate_patch"] is None for f in doc["spanning_findings"])
    assert all(text[f["start"]:f["end"]] == f["text"] for f in doc["spanning_findings"])
    literary = cli("literary")
    assert not literary["spanning_findings"]
    assert all(f["check"] not in {"M15", "M16"} for c in literary["chunks"] for f in c["check"]["findings"])


@pytest.mark.parametrize("text,chunk_size", [
    ("پیشینۀگزارشهايقديمي را بررسی کنید.", 8),
    ("اين  متن از راه رسيد،ولی پيوست نداشت.", 11),
    ("«اين يك نقل قول است.» و بیرونش يك متن. کد `يك واژه` را ببینید.", 7),
])
def test_chunked_cli_keeps_all_findings_and_original_coordinates(tmp_path, text, chunk_size):
    source = tmp_path / "report.md"
    source.write_bytes(text.encode())
    output = subprocess.run(
        [sys.executable, "-m", "negaresh.cli", "check", source, "--chunk-size", str(chunk_size),
         "--profile", "professional"], check=True, capture_output=True,
    )
    document = json.loads(output.stdout)

    def absolute(finding, offset):
        candidate = finding["candidate_patch"]
        if candidate is not None:
            candidate = {**candidate, "start": candidate["start"] + offset, "end": candidate["end"] + offset}
        return (finding["start"] + offset, finding["end"] + offset, finding["check"],
                finding["text"], finding["rule_ids"], candidate)

    whole = mechanics.check(text, profile_id="professional")
    expected = [absolute(f, 0) for f in whole["findings"]]
    actual = [absolute(f, 0) for f in document["spanning_findings"]]
    for chunk in document["chunks"]:
        actual.extend(absolute(f, chunk["start"]) for f in chunk["check"]["findings"])
    assert sorted(actual, key=lambda row: row[:3]) == expected


def test_cli_mechanical_candidate_at_a_chunk_edge_is_reviewable_at_document_scope(tmp_path):
    text = "تصوير‌هایفروشگاه‌كاوش را آماده کنید."
    source = tmp_path / "report.md"
    source.write_bytes(text.encode())
    output = subprocess.run(
        [sys.executable, "-m", "negaresh.cli", "check", source, "--chunk-size", "8",
         "--profile", "professional"], check=True, capture_output=True,
    )
    document = json.loads(output.stdout)
    edge = next(f for f in document["spanning_findings"] if f["check"] == "M01" and f["text"] == "ك")
    candidate = edge["candidate_patch"]
    assert edge["action"] == "flag"
    assert text[candidate["start"]:candidate["end"]] == "ك"
    plan = {
        "document_revision": document["document_revision"], "chunks": [],
        "document_patches": [{"patch_id": "reviewed-letter", **candidate, "action_class": edge["action_class"]}],
    }
    data = validate_document(text, plan)["data"]
    assert data["valid"] and data["revised_text"] == text.replace("ك", "ک")


def test_chunked_cli_keeps_bom_and_first_line_code_when_saving(tmp_path):
    fence = "\ufeff```txt\r\nيك يادداشت.\r\n\r\nاين کد است.\r\n```\r\n\r\n"
    text = fence + "اين يك گزارش است.\r\n"
    source, patch_file, revised = (tmp_path / name for name in ("source.md", "patches.json", "revised.md"))
    source.write_bytes(text.encode("utf-8"))
    check = subprocess.run(
        [sys.executable, "-m", "negaresh.cli", "check", source, "--chunk-size", "22"],
        check=True, capture_output=True,
    )
    document = json.loads(check.stdout)
    assert len(document["chunks"]) > 2
    plan = {
        "document_revision": document["document_revision"],
        "chunks": [
            {"start": c["start"], "end": c["end"], "validation_context": c["check"]["validation_context"],
             "patches": c["check"]["auto_patch_set"]}
            for c in document["chunks"] if c["check"]["auto_patch_set"]
        ],
    }
    patch_file.write_text(json.dumps(plan), encoding="utf-8")
    subprocess.run(
        [sys.executable, "-m", "negaresh.cli", "validate", source, patch_file, "--out", revised],
        check=True, capture_output=True,
    )
    assert revised.read_bytes() == (fence + "این یک گزارش است.\r\n").encode("utf-8")


@pytest.mark.parametrize("limit", [17, 24, 42])
def test_chunked_validation_preserves_a_list_item_fence(limit, monkeypatch):
    monkeypatch.setattr(api, "MAX_TEXT", limit)
    code = "- ```txt\n  متن يك\n\n  دو يك\n  ```"
    text = code + "\n\nاين يك بند."
    plan = _plan(text, limit)
    result = validate_document(text, plan)["data"]
    assert result["valid"]
    assert result["revised_text"] == code + "\n\nاین یک بند."


def test_protected_identifier_with_unmatched_quote_does_not_hide_document_tail(tmp_path):
    text = "شناسه «باز و سپس يك گزارش."
    identifier = text.index("«")
    source = tmp_path / "source.txt"
    source.write_text(text, encoding="utf-8")
    protections = tmp_path / "protected.json"
    protections.write_text(json.dumps([{"start": identifier, "end": identifier + len("«باز")}]), encoding="utf-8")
    check = subprocess.run(
        [sys.executable, "-m", "negaresh.cli", "check", source, "--chunk-size", "13", "--protect", protections],
        check=True, capture_output=True,
    )
    document = json.loads(check.stdout)
    plan = {
        "document_revision": document["document_revision"],
        "protected_spans": document["protected_spans"],
        "chunks": [
            {"start": c["start"], "end": c["end"], "validation_context": c["check"]["validation_context"],
             "patches": c["check"]["auto_patch_set"]}
            for c in document["chunks"] if c["check"]["auto_patch_set"]
        ],
    }
    result = validate_document(text, plan)["data"]
    assert result["valid"]
    assert result["revised_text"] == text.replace("يك", "یک")


@pytest.mark.parametrize("size", ["25", "45"])
def test_chunked_cli_checks_footnote_continuation_using_document_context(tmp_path, size):
    code = "    ~~~txt\r\n    مقدار يك.\r\n    ~~~"
    source_text = (
        "بند نخست[^يادداشت].\r\n\r\n[^يادداشت]: اين يك یادداشت است.\r\n\r\n"
        "    اين يك ادامه است.\r\n\r\n" + code + "\r\n\r\n    اين يك توضیح است.\r\n"
    )
    source = tmp_path / "draft.md"
    source.write_bytes(source_text.encode())
    check = subprocess.run(
        [sys.executable, "-m", "negaresh.cli", "check", source, "--chunk-size", size],
        check=True, capture_output=True,
    )
    doc = json.loads(check.stdout)
    assert any(chunk["original_text"].startswith("    اين يك ادامه") for chunk in doc["chunks"])
    plan = {
        "document_revision": doc["document_revision"],
        "protected_spans": doc["protected_spans"],
        "chunks": [
            {"start": c["start"], "end": c["end"], "validation_context": c["check"]["validation_context"],
             "patches": c["check"]["auto_patch_set"]}
            for c in doc["chunks"] if c["check"]["auto_patch_set"]
        ],
    }
    result = validate_document(source_text, plan)["data"]
    assert result["valid"]
    assert result["revised_text"] == source_text.replace("اين يك", "این یک")


def test_chunk_start_does_not_create_new_yaml_front_matter(tmp_path):
    text = "بند نخست.\n\n---\nعنوان: يك یادداشت.\n---\n"
    source = tmp_path / "draft.md"
    source.write_bytes(text.encode())
    check = subprocess.run(
        [sys.executable, "-m", "negaresh.cli", "check", source, "--chunk-size", "30"],
        check=True, capture_output=True,
    )
    doc = json.loads(check.stdout)
    assert doc["chunks"][1]["original_text"].startswith("---\n")
    assert not any(c["check"]["detected_protected_spans"] for c in doc["chunks"])
    plan = {
        "document_revision": doc["document_revision"],
        "protected_spans": doc["protected_spans"],
        "chunks": [
            {"start": c["start"], "end": c["end"], "validation_context": c["check"]["validation_context"],
             "patches": c["check"]["auto_patch_set"]}
            for c in doc["chunks"] if c["check"]["auto_patch_set"]
        ],
    }
    assert validate_document(text, plan)["data"]["revised_text"] == text.replace("يك", "یک")


@pytest.mark.parametrize("limit", [8, 17, 27, 120])
def test_digit_script_consistency_is_reported_once_across_chunks(tmp_path, limit):
    text = "در نوبت نخست ۱۲ نامه رسید.\n\nدر نوبت دوم 18 نامه رسید."
    source = tmp_path / "source.txt"
    source.write_bytes(text.encode())
    checked = subprocess.run(
        [sys.executable, "-m", "negaresh.cli", "check", source, "--chunk-size", str(limit), "--profile", "professional"],
        check=True, capture_output=True,
    )
    doc = json.loads(checked.stdout)
    found = [
        (c["start"] + f["start"], f["text"], f["rule_ids"], f["candidate_patch"])
        for c in doc["chunks"] for f in c["check"]["findings"] if f["check"] == "M03"
    ]
    found.extend((f["start"], f["text"], f["rule_ids"], f["candidate_patch"])
                 for f in doc["spanning_findings"] if f["check"] == "M03")
    assert found == [(text.index("18"), "18", ["PUN-010"], None)]


@pytest.mark.parametrize("size", [7, 22, 60])
def test_cli_reports_ezafe_consistency_across_chunks(tmp_path, size):
    text = "خانهٔ نخست روشن بود.\n\nخانه‌ی دوم تاریک بود."
    source = tmp_path / "source.txt"
    source.write_bytes(text.encode())
    checked = subprocess.run(
        [sys.executable, "-m", "negaresh.cli", "check", source, "--chunk-size", str(size), "--profile", "professional"],
        check=True, capture_output=True,
    )
    doc = json.loads(checked.stdout)
    findings = [
        (c["start"] + f["start"], f["text"], f["candidate_patch"])
        for c in doc["chunks"] for f in c["check"]["findings"] if f["check"] == "M12"
    ]
    findings.extend((f["start"], f["text"], f["candidate_patch"])
                    for f in doc["spanning_findings"] if f["check"] == "M12")
    assert findings == [(text.index("ه‌ی"), "ه‌ی", None)]


@pytest.mark.parametrize("limit", [11, 16, 32])
@pytest.mark.parametrize("text,marks", [
    ("در گزارش (توضیح نخست [نکتهٔ فرعی] و توضیح دوم) ثبت شد.", []),
    ("در گزارش (توضیح نخست [نکتهٔ فرعی] و توضیح دوم ثبت شد.", ["("]),
    ("فهرست:\n۱) توضیح نخست و نکتهٔ کوتاه.\nنتیجه با نشانهٔ اضافی ] آمده است.", ["]"]),
])
def test_bracket_balance_uses_original_document_offsets(tmp_path, limit, text, marks):
    source = tmp_path / "source.txt"
    source.write_bytes(text.encode())
    checked = subprocess.run(
        [sys.executable, "-m", "negaresh.cli", "check", source, "--chunk-size", str(limit)],
        check=True, capture_output=True,
    )
    doc = json.loads(checked.stdout)
    found = [
        (c["start"] + f["start"], f["text"])
        for c in doc["chunks"] for f in c["check"]["findings"] if f["check"] == "M13"
        and f["candidate_patch"] is None
    ]
    assert found == [(text.index(mark), mark) for mark in marks]


@pytest.mark.parametrize("size", [12, 18, 41])
@pytest.mark.parametrize("text", [
    "این نمونه \u2066English sample section\u2069 در همین بند آمده است.",
    "به نام خدا. مقدمهٔ این گزارش English و سپس یک توضیح کامل فارسی دارد.",
    "Python زبانی است که برنامه‌نویسان زیادی آن را دوست دارند. نشانگر \u2069 اضافی است.",
])
def test_direction_controls_keep_original_line_context_and_chunk_candidate_offsets(tmp_path, size, text):
    source = tmp_path / "source.txt"
    source.write_bytes(text.encode())
    checked = subprocess.run(
        [sys.executable, "-m", "negaresh.cli", "check", source, "--chunk-size", str(size)],
        check=True, capture_output=True,
    )
    doc = json.loads(checked.stdout)
    expected = [
        (f["start"], f["end"], f["text"], f["candidate_patch"])
        for f in mechanics.check(text)["findings"] if f["check"] == "M11"
    ]
    actual = []
    for c in doc["chunks"]:
        for f in c["check"]["findings"]:
            if f["check"] != "M11":
                continue
            candidate = f["candidate_patch"]
            if candidate is not None:
                assert c["original_text"][candidate["start"]:candidate["end"]] == candidate["before"]
                candidate = {**candidate, "start": c["start"] + candidate["start"],
                             "end": c["start"] + candidate["end"]}
            actual.append((c["start"] + f["start"], c["start"] + f["end"], f["text"], candidate))
    assert actual == expected


@pytest.mark.parametrize("limit", [6, 11, 17])
@pytest.mark.parametrize("text", [
    "شمارهٔ سند ۱۲.۵ ثبت شد.",
    "شناسهٔ آزمون ۱۲.۵ در جدول آمده است.",
    "در ستون مقدار ۱,۲۳۴،۵۶۷ گزارش شد.",
    "این مبلغ ۱٬۲۳۴.۵۶ تومان است.",
    "رشد شاخص ۵ % در گزارش ثبت شد.",
    "نتیجهٔ رابطه = ۱۵ % (n + ۱) است.",
    "باقی‌ماندهٔ ۱۵ % شمارنده را حساب کنید.",
    "شمارهٔ سری ساخت ۰١.۲۵ روی جعبه است.",
    "رشد شاخص ۵\u202f% در گزارش ثبت شد.",
    "قیمت و نرخ ۰,۱۲۳ ثبت شد.",
])
def test_numeric_advice_uses_complete_values_and_original_labels(tmp_path, limit, text):
    source = tmp_path / "source.txt"
    source.write_bytes(text.encode())
    checked = subprocess.run(
        [sys.executable, "-m", "negaresh.cli", "check", source, "--chunk-size", str(limit), "--profile", "professional"],
        check=True, capture_output=True,
    )
    doc = json.loads(checked.stdout)

    def absolute(finding, shift):
        candidate = finding["candidate_patch"]
        if candidate is not None:
            candidate = {**candidate, "start": candidate["start"] + shift, "end": candidate["end"] + shift}
        return (finding["start"] + shift, finding["end"] + shift, finding["action"], finding["rule_ids"], candidate)

    expected = [absolute(f, 0) for f in mechanics.check(text, profile_id="professional")["findings"] if f["check"] == "M03"]
    actual = [
        absolute(f, c["start"]) for c in doc["chunks"] for f in c["check"]["findings"] if f["check"] == "M03"
    ]
    across = [absolute(f, 0) for f in doc["spanning_findings"] if f["check"] == "M03"]
    assert sorted(actual + across, key=lambda finding: finding[:2]) == expected
    if limit == 6 and "۱٬۲۳۴.۵۶" in text:
        assert across


@pytest.mark.parametrize("limit", [8, 24, 55])
def test_chunked_percent_spacing_uses_the_complete_equation(tmp_path, limit):
    text = "در معادله، مقدار = ۱۵ ٪ شمارنده است.\n\nافزایش ۱۵ ٪ درآمد گزارش شد."
    source = tmp_path / "source.txt"
    source.write_bytes(text.encode())
    checked = subprocess.run(
        [sys.executable, "-m", "negaresh.cli", "check", source, "--chunk-size", str(limit), "--profile", "academic"],
        check=True, capture_output=True,
    )
    doc = json.loads(checked.stdout)
    findings = [
        (chunk["start"] + finding["start"], finding["check"], finding["text"])
        for chunk in doc["chunks"] for finding in chunk["check"]["findings"]
        if finding["check"] in {"M03", "M04"}
    ]
    assert findings == [(text.rindex(" ٪"), "M04", " ")]


@pytest.mark.parametrize("limit", [6, 11, 29])
def test_spelling_advice_uses_complete_words_across_chunks(tmp_path, limit):
    text = "ورغلنبیدن و اختاپوث و طوس و تاس‌کباب در گزارش بود.\n«اختاپوث در نقل‌قول» و `اختاپوث` در کد."
    source = tmp_path / "source.txt"
    source.write_bytes(text.encode())
    checked = subprocess.run(
        [sys.executable, "-m", "negaresh.cli", "check", source, "--chunk-size", str(limit)],
        check=True, capture_output=True,
    )
    doc = json.loads(checked.stdout)

    def absolute(finding, shift):
        candidate = finding["candidate_patch"]
        if candidate is not None:
            candidate = {**candidate, "start": candidate["start"] + shift, "end": candidate["end"] + shift}
        return (finding["start"] + shift, finding["end"] + shift, finding["text"], finding["action"],
                finding["rule_ids"], finding["message"], candidate)

    expected = [absolute(f, 0) for f in mechanics.check(text)["findings"] if f["check"] == "M14"]
    assert [item[2] for item in expected] == ["ورغلنبیدن", "اختاپوث", "تاس‌کباب", "اختاپوث"]
    assert all(item[3] == "flag" for item in expected)
    actual = [
        absolute(f, c["start"]) for c in doc["chunks"] for f in c["check"]["findings"] if f["check"] == "M14"
    ]
    spanning = [absolute(f, 0) for f in doc["spanning_findings"] if f["check"] == "M14"]
    assert sorted(actual + spanning, key=lambda item: item[:2]) == expected
    if limit == 6:
        assert spanning


def test_cli_applies_a_reviewed_spanning_candidate_with_chunk_edits(tmp_path):
    original = "يك متن ۱٬۲۳۴.۵۶ تومان است.\r\n"
    source, plan_file, output = (tmp_path / name for name in ("source.txt", "plan.json", "out.txt"))
    source.write_bytes(original.encode())
    command = [sys.executable, "-m", "negaresh.cli"]
    checked = subprocess.run([*command, "check", source, "--chunk-size", "6"], capture_output=True, check=True)
    doc = json.loads(checked.stdout)
    finding = next(f for f in doc["spanning_findings"] if f["check"] == "M03" and f["candidate_patch"])
    plan = {
        "document_revision": doc["document_revision"], "protected_spans": doc["protected_spans"],
        "chunks": [
            {"start": c["start"], "end": c["end"], "validation_context": c["check"]["validation_context"],
             "patches": c["check"]["auto_patch_set"]} for c in doc["chunks"]
        ],
        "document_patches": [{"patch_id": "decimal", **finding["candidate_patch"]}],
    }
    plan_file.write_text(json.dumps(plan), encoding="utf-8")
    valid = subprocess.run([*command, "validate", source, plan_file, "--out", output], capture_output=True, check=True)
    assert "document/decimal" in json.loads(valid.stdout)["data"]["applied_patch_ids"]
    expected = "یک متن ۱٬۲۳۴٫۵۶ تومان است.\r\n".encode()
    assert output.read_bytes() == expected

    # A document patch must not replace the same characters as a chunk edit.
    first = next(c for c in plan["chunks"] if c["patches"])
    local = first["patches"][0]
    plan["document_patches"].append({**local, "patch_id": "overlap",
                                     "start": local["start"] + first["start"], "end": local["end"] + first["start"]})
    plan_file.write_text(json.dumps(plan), encoding="utf-8")
    invalid = subprocess.run([*command, "validate", source, plan_file, "--out", output], capture_output=True)
    assert invalid.returncode == 1
    assert json.loads(invalid.stdout)["data"]["issues"][0]["code"] == "overlap"
    assert output.read_bytes() == expected


@pytest.mark.parametrize("target,manual", [("نام", True), ("كتاب", False)])
def test_document_patches_respect_protections_and_revision(target, manual):
    from negaresh.patches import checked_revision

    text = "نام سند در [گزارش](./كتاب.md) ذکر شد."
    start = text.index(target)
    end = start + len(target)
    spans = [{"start": start, "end": end, "kind": "name"}] if manual else []
    plan = {
        "document_revision": checked_revision(text, spans), "protected_spans": spans, "chunks": [],
        "document_patches": [{"patch_id": "p", "start": start, "end": end, "before": target, "after": "عنوان"}],
    }
    assert validate_document(text + "!", plan)["error"]["code"] == "revision_mismatch"
    result = validate_document(text, plan)["data"]
    assert not result["valid"] and result["issues"][0]["code"] == "protected_span"
    assert result["revised_text"] is None


def test_mixed_document_and_chunk_edits_recheck_the_final_link_structure():
    text = "در X [يك گزارش](./كتاب.md) بخوانید."
    start = text.index("X")
    local = {"patch_id": "escape", "start": start, "end": start + 1, "before": "X", "after": "\\"}
    spanning = {"patch_id": "space", "start": start + 1, "end": start + 2, "before": " ", "after": ""}
    checked = mechanics.check(text)
    chunk = {"start": 0, "end": len(text), "validation_context": checked["validation_context"], "patches": [local]}
    plan = {"document_revision": revision_of(text), "chunks": [chunk], "document_patches": [spanning]}
    assert validate_document(text, {**plan, "chunks": []})["data"]["valid"]
    assert validate_document(text, {**plan, "document_patches": []})["data"]["valid"]
    combined = validate_document(text, plan)["data"]
    assert not combined["valid"]
    assert combined["issues"][0]["code"] == "markdown_link_structure"
    assert combined["revised_text"] is None


def test_document_edit_cannot_redirect_a_reference_defined_in_another_chunk(monkeypatch):
    monkeypatch.setattr(api, "MAX_TEXT", 45)
    text = "یادداشت.\n\n[يك گزارش][منبع]\n\n[منبع]: ./نسخه-اول.md"
    plan = _plan(text, api.MAX_TEXT)
    assert len(plan["chunks"]) > 1
    plan["document_patches"] = [{
        "patch_id": "redirect", "start": 0, "end": 0, "before": "", "after": "[منبع]: ./نسخه-دوم.md\n\n",
    }]
    result = validate_document(text, plan)["data"]
    assert result["issues"][0]["code"] == "markdown_reference_target"
    assert result["revised_text"] is None


def test_document_edit_preserves_image_type_when_the_reference_is_in_another_chunk(monkeypatch):
    monkeypatch.setattr(api, "MAX_TEXT", 44)
    text = "![تصویر][عکس]\n\n" + "این توضیح در متن است.\n\n" * 3 + "[عکس]: photo.png"
    plan = _plan(text, api.MAX_TEXT)
    assert len(plan["chunks"]) > 2
    plan["document_patches"] = [{
        "patch_id": "image-marker", "start": 0, "end": 1, "before": "!", "after": "",
    }]
    result = validate_document(text, plan)["data"]
    assert result["issues"] == [{"code": "markdown_link_structure", "start": 1, "end": len("![تصویر][عکس]")}]
    assert result["revised_text"] is None


def test_document_edit_preserves_the_target_of_a_link_in_a_different_chunk(monkeypatch):
    monkeypatch.setattr(api, "MAX_TEXT", 50)
    text = "# بخش\n\n" + "این توضیح در بند اصلی است.\n\n" * 3 + "[ارجاع](#بخش)"
    plan = _plan(text, api.MAX_TEXT)
    assert len(plan["chunks"]) > 2
    plan["document_patches"] = [{
        "patch_id": "heading", "start": 0, "end": 0, "before": "", "after": "# بخش\n\nبخش تازه.\n\n",
    }]
    result = validate_document(text, plan)["data"]
    assert result["issues"] == [{"code": "markdown_heading_target", "fragment": "بخش", "start": 2}]
    assert result["revised_text"] is None


def test_document_edit_cannot_duplicate_a_footnote_in_another_chunk(monkeypatch):
    monkeypatch.setattr(api, "MAX_TEXT", 45)
    text = "گزارش نخست[^منبع].\n\n" + "توضیحی در بخش میانی.\n\n" * 3 + "[^منبع]: يك توضیح."
    plan = _plan(text, api.MAX_TEXT)
    assert len(plan["chunks"]) > 2
    plan["document_patches"] = [{
        "patch_id": "note", "start": 0, "end": 0, "before": "", "after": "[^منبع]: توضیح دیگر.\n\n",
    }]
    result = validate_document(text, plan)["data"]
    assert result["issues"] == [{"code": "markdown_footnote_duplicate", "label": "منبع"}]
    assert result["revised_text"] is None


def test_document_edit_cannot_pull_a_body_paragraph_into_a_footnote(monkeypatch):
    monkeypatch.setattr(api, "MAX_TEXT", 44)
    text = "گزارش[^note].\r\n\r\n[^note]: توضیح نخست.\r\n\r\n    ادامهٔ توضیح.\r\n\r\nبند اصلی."
    start = text.index("بند اصلی.")
    plan = _plan(text, api.MAX_TEXT)
    assert len(plan["chunks"]) > 1
    plan["document_patches"] = [{
        "patch_id": "indent", "start": start, "end": start, "before": "", "after": "    ",
    }]
    result = validate_document(text, plan)["data"]
    assert not result["valid"]
    assert result["issues"] == [{
        "code": "markdown_footnote_structure", "start": text.index("[^note]:"), "end": start - 4,
    }]
    assert result["revised_text"] is None


def test_chunked_cli_screens_automatic_edits_across_a_hard_break(tmp_path):
    text = "سطر اول گزارش  \n‌\n\nاين يك گزارش است."
    source = tmp_path / "report.md"
    source.write_bytes(text.encode())
    output = subprocess.run(
        [sys.executable, "-m", "negaresh.cli", "check", source, "--chunk-size", "16"],
        capture_output=True, check=True,
    )
    document = json.loads(output.stdout)
    note = next(c["check"] for c in document["chunks"] if c["original_text"] == "‌\n\n")
    assert not note["auto_patch_set"]
    assert [(f["check"], f["action"]) for f in note["findings"]] == [("M07", "flag")]
    plan = {
        "document_revision": document["document_revision"],
        "chunks": [
            {"start": c["start"], "end": c["end"], "validation_context": c["check"]["validation_context"],
             "patches": c["check"]["auto_patch_set"]}
            for c in document["chunks"] if c["check"]["auto_patch_set"]
        ],
    }
    data = validate_document(text, plan)["data"]
    assert data["valid"] and data["revised_text"] == "سطر اول گزارش  \n‌\n\nاین یک گزارش است."


def test_chunked_cli_preserves_tabs_next_to_punctuation_and_empty_cells(tmp_path):
    text = "يك نام\t؛ توضیح\t\r\n۱۵\t٪\t\r\nاين\t; ادامه\t\t\r\n"
    source = tmp_path / "table.txt"
    source.write_bytes(text.encode())
    result = subprocess.run(
        [sys.executable, "-m", "negaresh.cli", "check", source, "--chunk-size", "9", "--profile", "professional"],
        capture_output=True, check=True,
    )
    doc = json.loads(result.stdout)
    assert len(doc["chunks"]) > 3
    plan = {
        "document_revision": doc["document_revision"], "protected_spans": doc["protected_spans"],
        "chunks": [
            {"start": c["start"], "end": c["end"], "validation_context": c["check"]["validation_context"],
             "patches": c["check"]["auto_patch_set"]} for c in doc["chunks"]
        ],
    }
    validated = validate_document(text, plan)["data"]
    assert validated["valid"] and validated["revised_text"] == text.replace("يك", "یک").replace("اين", "این")
    at = text.index("\t")
    plan["document_patches"] = [{"patch_id": "tab", "start": at, "end": at + 1, "before": "\t", "after": ""}]
    assert validate_document(text, plan)["data"]["issues"][0]["code"] == "protected_span"


def test_document_patch_preserves_table_columns_across_chunks(monkeypatch):
    monkeypatch.setattr(api, "MAX_TEXT", 19)
    text = "نام | مقدار\n:--- | ---:\nيك مورد | ۵\nيك نمونه | ۶"
    plan = _plan(text, api.MAX_TEXT)
    assert len(plan["chunks"]) > 2
    revised = validate_document(text, plan)["data"]
    assert revised["valid"] and revised["revised_text"] == text.replace("يك", "یک")
    at = text.index("مورد")
    plan["document_patches"] = [{"patch_id": "column", "start": at, "end": at, "before": "", "after": "|"}]
    assert validate_document(text, plan)["data"]["issues"][0]["code"] == "markdown_table_structure"


@pytest.mark.parametrize("body", ["", "| الف | ۱۰ |\r\n"])
@pytest.mark.parametrize("remaining_blank", [False, True])
def test_document_keeps_prose_outside_table(monkeypatch, body, remaining_blank):
    monkeypatch.setattr(api, "MAX_TEXT", 16)
    table = "| گروه | پاسخ |\r\n| --- | --- |\r\n" + body
    text = table + "\r\n" * (1 + remaining_blank) + "این توضیح است."
    plan = _plan(text, api.MAX_TEXT)
    plan["document_patches"] = [{
        "patch_id": "trim", "start": len(table), "end": len(table) + 2, "before": "\r\n", "after": "",
    }]
    result = validate_document(text, plan)["data"]
    if remaining_blank:
        assert result["revised_text"] == table + "\r\nاین توضیح است."
    else:
        assert result["issues"] == [{
            "code": "markdown_table_structure", "start": table.rfind("\n", 0, -2) + 1, "end": len(table) - 2,
        }]
        assert result["revised_text"] is None


def test_document_patches_cannot_swap_table_separators_without_changing_column_count(monkeypatch):
    monkeypatch.setattr(api, "MAX_TEXT", 16)
    text = "| گروه | پاسخ |\r\n| --- | --- |\r\n| گروه الف \\| گروه ب | ۱۰ |"
    start, move = text.index("\\|"), text.index("| ۱۰")
    plan = _plan(text, api.MAX_TEXT)
    assert len(plan["chunks"]) > 2
    plan["document_patches"] = [
        {"patch_id": "unescape", "start": start, "end": start + 1, "before": "\\", "after": ""},
        {"patch_id": "escape", "start": move, "end": move, "before": "", "after": "\\"},
    ]
    result = validate_document(text, plan)["data"]
    assert result["issues"] == [{
        "code": "markdown_table_structure", "start": text.index("| گروه الف"), "end": len(text),
    }]
    assert result["revised_text"] is None


def test_document_plan_cannot_join_a_code_fence_to_prose_through_combined_edits(monkeypatch):
    monkeypatch.setattr(api, "MAX_TEXT", 18)
    text = "بند نخست. \n\n```txt\ncode\n```\n\nبند بعدی."
    at = text.index("\n\n")
    plan = _plan(text, api.MAX_TEXT)
    assert len(plan["chunks"]) > 2
    plan["chunks"] = []
    proposals = [
        {"patch_id": f"break-{offset}", "start": offset, "end": offset + 1, "before": "\n", "after": ""}
        for offset in (at, at + 1)
    ]
    for patch in proposals:
        assert validate_document(text, {**plan, "document_patches": [patch]})["data"]["valid"]
    result = validate_document(text, {**plan, "document_patches": proposals})["data"]
    assert not result["valid"] and result["revised_text"] is None
    assert result["issues"][0]["code"] == "markdown_code_fence"


def test_document_edit_cannot_remove_a_hard_break_between_chunks(monkeypatch):
    monkeypatch.setattr(api, "MAX_TEXT", 9)
    text = "يك سطر  \r\nاين سطر دوم است."
    plan = _plan(text, api.MAX_TEXT)
    assert len(plan["chunks"]) > 2
    assert validate_document(text, plan)["data"]["revised_text"] == text.replace("يك", "یک").replace("اين", "این")
    at = text.index("\r\n")
    plan["document_patches"] = [{"patch_id": "break", "start": at, "end": at + 2, "before": "\r\n", "after": ""}]
    assert validate_document(text, plan)["data"]["issues"][0]["code"] == "protected_span"
