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


def test_reference_target_remains_protected_when_definition_is_in_another_chunk(monkeypatch):
    monkeypatch.setattr(api, "MAX_TEXT", 44)
    definition = "[يادداشت]: ./كتاب.md"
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
    "این مبلغ ۱٬۲۳۴.۵۶ تومان است.",
    "رشد شاخص ۵ % در گزارش ثبت شد.",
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
