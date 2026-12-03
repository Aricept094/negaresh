"""Integrity checks across the same boundaries used by editing clients."""
import gc
import json
import subprocess
import sys
import weakref

import pytest
from starlette.testclient import TestClient

from negaresh import api, mechanics, patches
from negaresh.corpus import load
from negaresh.server import http_app


TEXT = "نام  ثبت شد."
SPAN = {"locator": {"text": "نام"}}
EDIT = {"patch_id": "p1", "before": "نام", "after": "نشان", "start": 0, "end": 3}


def test_stdio_context_keeps_distinct_protections_for_identical_text():
    checked = api.call("check_mechanics", {"text": TEXT, "protected_spans": [SPAN]})[0]["data"]
    plain = api.call("check_mechanics", {"text": TEXT})[0]["data"]
    assert plain["text_revision"] != checked["text_revision"]
    for extra in [{}, {"original_text": TEXT}]:
        data = api.call("validate_patches", {"text_revision": checked["text_revision"], "patches": [EDIT], **extra})[0]["data"]
        assert not data["valid"] and data["issues"][0]["code"] == "protected_span"
    assert api.call("validate_patches", {**plain["validation_context"], "patches": [EDIT]})[0]["data"]["valid"]


def test_http_check_and_validate_with_protections():
    with TestClient(http_app(), base_url="http://127.0.0.1:8000") as client:
        def call(name, args):
            response = client.post("/mcp", headers={"Accept": "application/json, text/event-stream"},
                                   json={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                         "params": {"name": name, "arguments": args}})
            response.raise_for_status()
            return response.json()["result"]["structuredContent"]

        assert call("get_profile", {})["data"]["limits"]["held_texts"] == 0
        text = TEXT + " شناسهٔ دوم."
        data = call("check_mechanics", {"text": text, "protected_spans": [SPAN, {"locator": {"text": "دوم"}}]})["data"]
        context = data["validation_context"]
        assert patches.held(data["text_revision"]) is None
        args = {"text_revision": data["text_revision"], "patches": [EDIT]}
        assert call("validate_patches", args)["error"]["code"] == "original_text_required"
        args["original_text"] = text
        assert call("validate_patches", args)["error"]["code"] == "protected_spans_required"
        args["protected_spans"] = [SPAN]
        assert call("validate_patches", args)["error"]["code"] == "protected_spans_mismatch"
        args["protected_spans"] = list(reversed(context["protected_spans"]))
        blocked = call("validate_patches", args)["data"]
        assert not blocked["valid"] and blocked["issues"][0]["code"] == "protected_span"
        result = call("validate_patches", {**args, "patches": data["auto_patch_set"]})["data"]
        assert result["valid"] and result["revised_text"] == text.replace("  ", " ")


@pytest.mark.parametrize("profile", list(load().profiles))
@pytest.mark.parametrize("quoted", ['«' + 'واژه ' * 20 + 'يك  نقل\nبا  فاصله»', '“يك  متن”', '"يك  متن"', '«او “يك  متن” خواند»',
                                    '‘it’s  يك  متن’', '«يك  متن بدون پایان'])
def test_quotes_require_review_in_every_profile(profile, quoted):
    text = "متن  بیرونی " + quoted
    data = mechanics.check(text, profile_id=profile)
    start = text.index(quoted)
    inside = [f for f in data["findings"] if f["start"] >= start]
    assert inside and all(f["action"] == "flag" for f in inside)
    assert all(p["end"] <= start for p in data["auto_patch_set"])


@pytest.mark.parametrize("prefix", ['`"literal`', '"https://example.org/abc"', '«متن  داخلی»'])
def test_prose_after_quotes_and_code_remains_editable(prefix):
    text = prefix + "\nاین پایان  متن است."
    data = mechanics.check(text, profile_id="professional")
    assert any(p["start"] == text.rindex("  ") for p in data["auto_patch_set"])


def test_saved_cli_revision_rejects_change_outside_patch(tmp_path):
    draft, spec, out = [tmp_path / name for name in ("draft.txt", "patches.json", "out.txt")]
    draft.write_bytes((TEXT + "\r\n").encode())
    def cli(*args):
        return subprocess.run([sys.executable, "-m", "negaresh.cli", *args], capture_output=True, check=False)

    data = json.loads(cli("check", draft).stdout)["data"]
    spec.write_text(json.dumps({**data["validation_context"], "patches": data["auto_patch_set"]}), encoding="utf-8")
    assert cli("validate", draft, spec, "--out", out).returncode == 0
    expected = (TEXT.replace("  ", " ") + "\r\n").encode()
    assert out.read_bytes() == expected
    draft.write_bytes(draft.read_bytes() + "جملهٔ تازه".encode())
    failed = cli("validate", draft, spec, "--out", out)
    assert failed.returncode != 0 and json.loads(failed.stdout)["error"]["code"] == "revision_mismatch"
    assert out.read_bytes() == expected


def test_mechanics_releases_text_after_request():
    class Document(str):
        pass

    text = Document("در متن عدد 12 و نشانه, هست.")
    document_ref = weakref.ref(text)
    mechanics.check(text)
    del text
    gc.collect()
    assert document_ref() is None


@pytest.mark.parametrize("text,space", [("https://example.org  بعد", "  "), ("قبل  https://example.org", "  ")])
def test_adjacent_edits_must_preserve_final_url_boundary(text, space):
    offset = text.index(space)
    changes = [dict(patch_id=str(i), start=i, end=i + 1, before=" ", after="") for i in [offset, offset + 1]]
    data = api.call("check_mechanics", {"text": text})[0]["data"]
    for single in changes:
        result = api.call("validate_patches", {**data["validation_context"], "patches": [single]})[0]["data"]
        assert result["valid"]
    result = api.call("validate_patches", {**data["validation_context"], "patches": changes})[0]["data"]
    assert not result["valid"] and result["revised_text"] is None
    assert result["issues"][0]["code"] == "protected_span"


@pytest.mark.parametrize("partial", [{"start": 0}, {"end": 1}])
def test_locator_with_a_partial_offset_is_rejected(partial):
    text = "نام او و نام من"
    data = api.call("check_mechanics", {"text": text})[0]["data"]
    args = {"text_revision": data["text_revision"], "patches": [
        {"patch_id": "p", "before": "نام", "after": "نشان", "locator": {"suffix": " من"}, **partial}]}
    assert api.call("validate_patches", args)[0]["status"] == "invalid_input"
    span = {"locator": {"text": "نام", "suffix": " من"}, **partial}
    assert api.call("check_mechanics", {"text": text, "protected_spans": [span]})[0]["status"] == "invalid_input"


@pytest.mark.parametrize("block", ["> او گفت كه نتيجه قطعی است.", "> نقل\nادامه با يك واژه.",
                                   "```text\nيك", "   ~~~~text\n~~~\nيك", "````text\n```\nيك"])
def test_markdown_literals_remain_intact(block):
    data = mechanics.check(block, profile_id="academic")
    assert not data["auto_patch_set"]


@pytest.mark.parametrize("marker", ["```", "~~~~"])
def test_closed_fence_does_not_hide_following_prose(marker):
    text = f"{marker}text\r\nيك\r\n{marker}{marker[0]}\r\nيك متن."
    data = mechanics.check(text, profile_id="academic")
    assert [p["start"] for p in data["auto_patch_set"]] == [text.rindex("يك"), text.rindex("يك") + 1]


def test_document_cli_carries_long_quotation_through_validation(tmp_path):
    quote = "«" + ("با يك واژه.\r\n" * 1000) + "پایان نقل.»"
    text = "يك متن.\r\n" + quote + "\r\nيك پایان."
    path = tmp_path / "long.txt"
    path.write_bytes(text.encode())
    proc = subprocess.run([sys.executable, "-m", "negaresh.cli", "check", path, "--chunked", "--profile", "academic"],
                          capture_output=True, check=True)
    chunks = json.loads(proc.stdout)["chunks"]
    assert "".join(c["original_text"] for c in chunks) == text
    revised = []
    for c in chunks:
        original = c["original_text"]
        assert 0 < len(original) <= api.MAX_TEXT and text[c["start"]:c["end"]] == original
        check = c["check"]
        if check["auto_patch_set"]:
            args = {**check["validation_context"], "original_text": original, "patches": check["auto_patch_set"]}
            result = api.call("validate_patches", args)[0]["data"]
            assert result["valid"]
            revised.append(result["revised_text"])
        else:
            revised.append(original)
    assert "".join(revised) == text.replace("يك متن.", "یک متن.").replace("يك پایان.", "یک پایان.")


@pytest.mark.parametrize("text,mark", [("تابع `(` آماده است).", ")"), ("تابع (با `)` در متن.", "(")])
def test_brackets_in_code_cannot_balance_prose(text, mark):
    findings = mechanics.check(text)["findings"]
    assert [(f["text"], f["start"]) for f in findings if f["check"] == "M13"] == [(mark, text.index(mark))]


def test_code_digits_do_not_trigger_prose_consistency_warning():
    data = mechanics.check("عدد 12 در متن آمده است. مثال کد: `۳`.")
    assert all(f["check"] != "M03" for f in data["findings"])


def test_empty_patch_set_round_trips_and_still_checks_revision():
    data = api.call("check_mechanics", {"text": "سلام."})[0]["data"]
    args = {**data["validation_context"], "patches": data["auto_patch_set"]}
    assert args["patches"] == []
    result = api.call("validate_patches", args)[0]["data"]
    assert result["valid"] and result["revised_text"] == "سلام."
    assert api.call("validate_patches", {**args, "original_text": "روز خوش."})[0]["error"]["code"] == "revision_mismatch"


def test_indexed_protections_agree_with_each_individual_span():
    import random

    text = "نام نخست و نام دوم"
    rng = random.Random(42)
    spans = [{"start": start, "end": rng.randrange(start, len(text) + 1), "kind": str(i)}
             for i, start in enumerate(rng.choices(range(len(text)), k=20))]
    for selected in [[], spans[:1], spans[:5], spans]:
        index = patches.ProtectedRanges(selected)
        for start in range(len(text) + 1):
            for end in range(start, len(text) + 1):
                for replacement in [None, "", " ", "ن"]:
                    expected = [sp for sp in selected if sp["start"] < sp["end"] and
                                patches._touches(text, start, end, replacement, sp["start"], sp["end"])]
                    actual = index.touched(text, start, end, replacement)
                    assert actual in expected if expected else actual is None
