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

        hits = call("search_rules", {
            "query": "نشانه گذاری", "context_text": "نامه   رسید.", "category": "punctuation", "limit": 1,
            "context": {"profile_id": "professional"},
        })["data"]["results"]
        assert [h["id"] for h in hits] == ["PUN-012"]
        assert hits[0]["matched_example"]["wrong"] == "نامه   رسید."
        profile = call("get_profile", {})["data"]
        assert profile["limits"]["held_texts"] == 0
        assert sum(profile["rule_status_counts"].values()) == profile["rule_count"]
        draft = call("get_rule", {"rule_id": "INT-016"})["data"]["rule"]
        assert draft["status"] == "draft" and profile["rule_status_counts"]["draft"] >= 1
        text = TEXT + " شناسهٔ دوم."
        data = call("check_mechanics", {"text": text, "protected_spans": [SPAN, {"locator": {"text": "دوم"}}]})["data"]
        context = data["validation_context"]
        assert profile["mechanics_version"] == data["mechanics_version"] == mechanics.MECHANICS_VERSION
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


@pytest.mark.parametrize("text,anchor,before,after,valid", [
    ("متن.\n\n```txt\n    code\n```\n\nادامه.", "\n\n```txt", "\n\n", " ", False),
    ("متن.\n\n```txt\n    code\n```\n\nادامه.", "```txt", "", "  ", False),
    ("متن.\n\n```txt\ncode\n```\n\nادامه.", "code\n```", "", " توضیح", False),
    ("متن.\n\n~~~txt\ncode\n~~~\nادامه.", "code\n~~~", "", " توضیح", False),
    ("متن.\n\n- ```txt\n  code\n  ```\n\nادامه.", "code\n  ```", "", " توضیح", False),
    ("متن[^x].\n\n[^x]: بند یک.\n\n    ```txt\n    code\n    ```\n\n    بند بعد.",
     "code\n    ```", "", " توضیح", False),
    ("متن.\n\n```txt\ncode\n```\n\nادامه.", "code\n```", "", "  ", True),
    ("متن.\n\n```txt\ncode\n```\n\nادامه.", "متن.", "متن.", "سرآغاز.", True),
])
def test_fenced_code_requires_the_same_boundaries_and_indentation(text, anchor, before, after, valid):
    at = text.index(anchor)
    if anchor.startswith("code"):
        at += len(anchor)
    assert text[at:at + len(before)] == before
    data = mechanics.check(text)
    result, error = api.call("validate_patches", {
        **data["validation_context"], "original_text": text,
        "patches": [{"patch_id": "edit", "start": at, "end": at + len(before), "before": before, "after": after}],
    })
    assert not error
    checked = result["data"]
    assert checked["valid"] == valid
    if valid:
        assert checked["revised_text"] == text[:at] + after + text[at + len(before):]
    else:
        assert checked["revised_text"] is None
        assert checked["issues"][0]["code"] == "markdown_code_fence"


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


@pytest.mark.parametrize("literal", ["``نمونه ` يك``", "`نمونه\nيك`"])
def test_inline_code_uses_matching_backtick_runs_and_can_span_lines(literal):
    text = f"در {literal} و بيرون."
    data = mechanics.check(text, profile_id="professional")
    spans = data["detected_protected_spans"]
    assert [text[sp["start"]:sp["end"]] for sp in spans] == [literal]
    assert [p["start"] for p in data["auto_patch_set"]] == [text.rindex("ي")]


@pytest.mark.parametrize("target", [
    "./پوشه/كتاب.md", "<./پوشه/كتاب من.md>", './پوشه/(كتاب).md "عنوان"',
    r"./پوشه/كتاب\(قدیم\).md",
    "\n  ./پوشه/كتاب.md\n",
    "./پوشه/كتاب.md\n  \"عنوان\"\n",
    "./پوشه/كتاب\u00a0من.md",
    "./پوشه/كتاب\u202fمن.md",
])
def test_markdown_destinations_are_protected_but_labels_can_be_revised(target):
    text = f"[يك گزارش]({target}) و يك نکته."
    checked, error = api.call("check_mechanics", {"text": text})
    assert not error
    data = checked["data"]
    result, _ = api.call("validate_patches", {
        **data["validation_context"], "original_text": text, "patches": data["auto_patch_set"],
    })
    assert result["data"]["revised_text"] == f"[یک گزارش]({target}) و یک نکته."
    pos = text.index("كتاب")
    blocked, _ = api.call("validate_patches", {
        **data["validation_context"], "original_text": text, "patches": [
            {"patch_id": "path", "start": pos, "end": pos + 1, "before": "ك", "after": "ک"},
        ],
    })
    assert blocked["data"]["issues"][0]["code"] == "protected_span"


@pytest.mark.parametrize("target", ["./كتاب.md", "./كتاب\u00a0من.md", "./كتاب\u202fمن.md"])
def test_references_and_definition_preserve_the_same_label(target):
    text = f"[يك گزارش][منبع يك] و [منبع يك][] و [منبع يك].\n\n[منبع يك]: {target}"
    checked, _ = api.call("check_mechanics", {"text": text})
    data = checked["data"]
    result, _ = api.call("validate_patches", {
        **data["validation_context"], "original_text": text, "patches": data["auto_patch_set"],
    })
    assert result["data"]["revised_text"] == text.replace("يك گزارش", "یک گزارش")


@pytest.mark.parametrize("text,anchor,before,after", [
    ("[يك گزارش](./كتاب.md)", "[", "[", ""),
    ("[يك گزارش][منبع]\n\n[منبع]: ./كتاب.md", "[", "[", ""),
    ("[يك گزارش](https://example.org/docs)", "[", "", "\\"),
    ("[يك گزارش](./كتاب.md)", "گزارش", "", "\n\n"),
])
def test_validation_preserves_link_structure_as_well_as_the_destination(text, anchor, before, after):
    checked = mechanics.check(text)
    start = text.index(anchor)
    result, error = api.call("validate_patches", {
        **checked["validation_context"], "original_text": text,
        "patches": [{"patch_id": "label", "start": start, "end": start + len(before),
                     "before": before, "after": after}],
    })
    assert not error
    assert result["data"]["issues"] == [{"code": "markdown_link_structure", "start": 0,
                                         "end": checked["detected_protected_spans"][0]["end"]}]
    assert result["data"]["revised_text"] is None


def test_reference_definition_can_still_take_valid_markdown_indentation():
    text = "[گزارش][منبع]\n\n[منبع]: ./كتاب.md"
    checked = mechanics.check(text)
    start = text.index("[منبع]:")
    result, error = api.call("validate_patches", {
        **checked["validation_context"], "original_text": text,
        "patches": [{"patch_id": "indent", "start": start, "end": start, "before": "", "after": "  "}],
    })
    assert not error and result["data"]["valid"]
    assert result["data"]["revised_text"] == text[:start] + "  " + text[start:]


@pytest.mark.parametrize("link", ["[گزارش][source note]", "[source note][]", "[source note]"])
@pytest.mark.parametrize("definition,before_text,rejected", [
    ('[SOURCE  note]: ./other.md "عنوان"', True, True),
    ('[SOURCE  note]: ./old.md "عنوان تازه"', True, True),
    ('[SOURCE\u00a0note]: ./other.md "عنوان"', True, False),
    ("[SOURCE  note]: <./old.md> 'عنوان'", True, False),
    ('[SOURCE  note]: ./other.md "عنوان"', False, False),
])
def test_validation_checks_the_effective_reference_destination(link, definition, before_text, rejected):
    text = f'یادداشت.\n\n{link}\n\n[source note]: ./old.md "عنوان"'
    checked = mechanics.check(text)
    at, after = (0, definition + "\n\n") if before_text else (len(text), "\n\n" + definition)
    result, error = api.call("validate_patches", {
        **checked["validation_context"], "original_text": text,
        "patches": [{"patch_id": "definition", "start": at, "end": at, "before": "", "after": after}],
    })
    assert not error
    data = result["data"]
    if rejected:
        start = text.index(link)
        assert data["issues"] == [{"code": "markdown_reference_target", "start": start, "end": start + len(link)}]
        assert data["revised_text"] is None
    else:
        assert data["valid"] and data["revised_text"] == text[:at] + after + text[at:]


@pytest.mark.parametrize("text,before,after", [
    ("![شرح](photo.png)", "!", ""),
    ("[شرح](photo.png)", "", "!"),
    ("\\![شرح](photo.png)", "\\", ""),
    ("\\\\![شرح](photo.png)", "\\", ""),
    ("![شرح][ref]\n\n[ref]: photo.png", "!", ""),
    ("![شرح][]\n\n[شرح]: photo.png", "!", ""),
    ("![شرح]\n\n[شرح]: photo.png", "!", ""),
    ("[شرح][ref]\n\n[ref]: photo.png", "", "!"),
])
def test_validation_keeps_the_type_of_images_and_links(text, before, after):
    result, error = api.call("validate_patches", {
        **mechanics.check(text)["validation_context"], "original_text": text,
        "patches": [{"patch_id": "marker", "start": 0, "end": len(before), "before": before, "after": after}],
    })
    assert not error
    data = result["data"]
    assert not data["valid"] and data["revised_text"] is None
    assert data["issues"][0]["code"] == "markdown_link_structure"


@pytest.mark.parametrize("markup", [
    "![يك گزارش](photo.png)",
    "[![يك گزارش](photo.png)](https://example.com/)",
    "![يك گزارش][ref]\n\n[ref]: photo.png",
])
def test_image_description_is_editable_with_the_image_marker_intact(markup):
    text = "در شکل زیر ![نمونه](overview.png) و " + markup
    checked = mechanics.check(text, profile_id="professional")
    result, error = api.call("validate_patches", {
        **checked["validation_context"], "original_text": text, "patches": checked["auto_patch_set"],
    })
    assert not error
    assert result["data"]["valid"] and result["data"]["revised_text"] == text.replace("يك", "یک")


def test_markdown_footnote_keeps_the_identifier_and_edits_its_prose():
    text = "[^يادداشت]: اين يك توضیح است.\n\nبه آن نگاه کنید[^يادداشت]."
    checked, _ = api.call("check_mechanics", {"text": text})
    data = checked["data"]
    result, _ = api.call("validate_patches", {
        **data["validation_context"], "original_text": text, "patches": data["auto_patch_set"],
    })
    assert result["data"]["revised_text"] == "[^يادداشت]: این یک توضیح است.\n\nبه آن نگاه کنید[^يادداشت]."


@pytest.mark.parametrize("addition,rejected", [
    ("[^Source]: توضیح دیگر.", True),
    ("[^source]: توضیح دیگر.", True),
    ("[^other]: توضیح دیگر.", False),
    ("```markdown\n[^Source]: نمونهٔ کد.\n```", False),
])
@pytest.mark.parametrize("before_original", [False, True])
def test_validation_rejects_new_duplicate_footnotes(addition, rejected, before_original):
    text = "نکته‌ای در متن[^Source].\n\n[^Source]: يك توضیح."
    checked = mechanics.check(text)
    at, after = (0, addition + "\n\n") if before_original else (len(text), "\n\n" + addition)
    result, error = api.call("validate_patches", {
        **checked["validation_context"], "original_text": text,
        "patches": [{"patch_id": "note", "start": at, "end": at, "before": "", "after": after}],
    })
    assert not error
    data = result["data"]
    if rejected:
        assert data["issues"] == [{"code": "markdown_footnote_duplicate", "label": "source"}]
        assert data["revised_text"] is None
    else:
        assert data["valid"] and data["revised_text"] == text[:at] + after + text[at:]


@pytest.mark.parametrize("before,after,rejected", [
    ("    ادامهٔ توضیح.", "ادامهٔ توضیح.", True),
    ("بند اصلی.", "    بند اصلی.", True),
    ("ادامهٔ توضیح.\n\nبند اصلی.", "ادامهٔ پانوشت.\n\n    بند اصلی.", True),
    ("ادامهٔ توضیح.\n\nبند اصلی.", "ادامهٔ پانوشت.\n\nبند اصلی.", False),
    ("ادامهٔ توضیح.\n\nبند اصلی.", "ادامهٔ توضیح.\n\nبند بعدی.", False),
    ("ادامهٔ توضیح.", "پاراگراف دیگرِ یادداشت.", False),
    ("ادامهٔ توضیح.", "ادامهٔ توضیح.  ", False),
    ("\n\nبند اصلی.", "\nبند اصلی.", True),
    ("\n\nبند اصلی.", "\n# عنوان بعدی", False),
])
def test_footnote_paragraphs_remain_on_their_side_of_the_boundary(before, after, rejected):
    text = "گزارش[^note].\n\n[^note]: توضیح نخست.\n\n    ادامهٔ توضیح.\n\nبند اصلی."
    at = text.index(before)
    result, error = api.call("validate_patches", {
        **mechanics.check(text)["validation_context"], "original_text": text,
        "patches": [{"patch_id": "edit", "start": at, "end": at + len(before), "before": before, "after": after}],
    })
    assert not error
    data = result["data"]
    if rejected:
        assert data["issues"] == [{
            "code": "markdown_footnote_structure", "start": text.index("[^note]:"),
            "end": text.index("\n\nبند اصلی"),
        }]
        assert data["revised_text"] is None
    else:
        assert data["valid"]


def test_multiline_reference_definition_retains_its_target_and_title():
    definition = '[منبع يك]:\r\n  ./پوشه/كتاب.md\r\n  "عنوان يك"'
    text = f"{definition}\r\n\r\n[يك گزارش][منبع يك]."
    check, _ = api.call("check_mechanics", {"text": text})
    data = check["data"]
    result, _ = api.call("validate_patches", {
        **data["validation_context"], "original_text": text, "patches": data["auto_patch_set"],
    })
    assert result["data"]["revised_text"] == text.replace("يك گزارش", "یک گزارش")


@pytest.mark.parametrize("target", ["\n\nصفحه يك", "صفحه يك", "صفحه\tيك", "صفحه\x7fيك"])
def test_inline_destination_excludes_ascii_space_and_controls(target):
    text = f"[يك گزارش]({target}) و یک نکته."
    data = mechanics.check(text)
    assert not any(span["kind"] == "markdown_link" for span in data["detected_protected_spans"])
    assert any(p["start"] >= text.index("صفحه") for p in data["auto_patch_set"])


@pytest.mark.parametrize("text,expected", [
    ("يك نام\t، توضیح", "یک نام\t، توضیح"),
    ("۱۵\t٪", "۱۵\t٪"),
    ("اين\t;ادامه", "این\t;ادامه"),
    ("يك نام\t\r\nاين ستون\t\t\r\n", "یک نام\t\r\nاین ستون\t\t\r\n"),
    ("يك\tاين", "یک\tاین"),
])
def test_tab_separated_cells_keep_delimiters_and_allow_prose_edits(text, expected):
    checked = mechanics.check(text, profile_id="professional")
    result, error = api.call("validate_patches", {
        **checked["validation_context"], "original_text": text, "patches": checked["auto_patch_set"],
    })
    assert not error and result["data"]["revised_text"] == expected
    at = text.index("\t")
    blocked, _ = api.call("validate_patches", {
        **checked["validation_context"], "original_text": text,
        "patches": [{"patch_id": "tab", "start": at, "end": at + 1, "before": "\t", "after": ""}],
    })
    assert blocked["data"]["issues"][0]["code"] == "protected_span"
    assert blocked["data"]["issues"][0]["span"]["kind"] == "tab_separator"


@pytest.mark.parametrize("line_end", ["\n", "\r\n"])
def test_markdown_table_protects_column_bars_and_alignment_but_edits_cells(line_end):
    text = line_end.join(["نام | مقدار", ":--- | ---:", r"يك \| مورد | ۵", "", "يك توضیح."])
    checked = mechanics.check(text)
    context = {**checked["validation_context"], "original_text": text}
    result, error = api.call("validate_patches", {**context, "patches": checked["auto_patch_set"]})
    assert not error and result["data"]["revised_text"] == text.replace("يك", "یک")
    for at, before, after, issue in [
        (text.index(":---"), ":", "", "protected_span"),
        (text.rindex("|"), "|", "", "protected_span"),
        (text.index("مورد"), "", "|", "markdown_table_structure"),
        (text.index("\\|"), "\\", "", "markdown_table_structure"),
        (text.index("مورد"), "", line_end, "markdown_table_structure"),
    ]:
        result, _ = api.call("validate_patches", {**context, "patches": [
            {"patch_id": "table", "start": at, "end": at + len(before), "before": before, "after": after},
        ]})
        assert result["data"]["issues"][0]["code"] == issue
        assert result["data"]["revised_text"] is None


@pytest.mark.parametrize("operation", ["swap_escape", "prefix_cell", "suffix_cell", "edit_cell", "pad_row"])
def test_table_edits_keep_original_pipe_positions_and_roles(operation):
    row = "| الف \\| ب | ۱۰ |"
    text = "| گروه | پاسخ |\n| --- | --- |\n" + row
    start = text.index(row)
    if operation == "swap_escape":
        replacements = [(text.index("\\|"), "\\", ""), (text.index("| ۱۰"), "", "\\")]
    elif operation == "prefix_cell":
        replacements = [(start, "", "گروه الف ")]
    elif operation == "suffix_cell":
        replacements = [(len(text), "", " توضیح")]
    elif operation == "edit_cell":
        replacements = [(text.index("الف"), "الف", "گروه نخست")]
    else:
        replacements = [(start, "", "  "), (len(text), "", "  ")]
    data = mechanics.check(text)
    env, error = api.call("validate_patches", {
        **data["validation_context"], "original_text": text, "patches": [
            {"patch_id": str(i), "start": at, "end": at + len(before), "before": before, "after": after}
            for i, (at, before, after) in enumerate(replacements)
        ],
    })
    assert not error
    result = env["data"]
    if operation in {"edit_cell", "pad_row"}:
        expected = text
        for at, before, after in reversed(replacements):
            expected = expected[:at] + after + expected[at + len(before):]
        assert result["valid"] and result["revised_text"] == expected
    else:
        assert result["issues"] == [{"code": "markdown_table_structure", "start": start, "end": len(text)}]
        assert result["revised_text"] is None


def test_pipe_text_without_matching_alignment_row_is_editable():
    text = "نام | مقدار | نتیجه\n| --- | --- |\nيك توضیح."
    start = text.index("|")
    checked = mechanics.check(text)
    result, error = api.call("validate_patches", {
        **checked["validation_context"], "original_text": text,
        "patches": [{"patch_id": "pipe", "start": start, "end": start + 1, "before": "|", "after": "/"}],
    })
    assert not error and result["data"]["valid"]


@pytest.mark.parametrize("marker", ["  ", "\\", "\\" * 3])
@pytest.mark.parametrize("line_end", ["\n", "\r\n"])
def test_validation_preserves_explicit_markdown_hard_breaks(marker, line_end):
    text = f"يك سطر{marker}{line_end}اين سطر دوم است."
    checked = mechanics.check(text)
    context = {**checked["validation_context"], "original_text": text}
    result, _ = api.call("validate_patches", {**context, "patches": checked["auto_patch_set"]})
    assert result["data"]["revised_text"] == text.replace("يك", "یک").replace("اين", "این")
    at = text.index(marker)
    boundary = marker + line_end
    blocked, _ = api.call("validate_patches", {**context, "patches": [
        {"patch_id": "break", "start": at, "end": at + len(boundary), "before": boundary, "after": " "},
    ]})
    assert blocked["data"]["issues"][0]["span"]["kind"] == "markdown_hard_break"

    after = at + len(boundary)
    blocked, _ = api.call("validate_patches", {**context, "patches": [
        {"patch_id": "paragraph", "start": after, "end": after, "before": "", "after": line_end},
    ]})
    assert blocked["data"]["issues"] == [{"code": "markdown_hard_break_structure", "start": at, "end": after}]


@pytest.mark.parametrize("text", [
    "سطر نخست\\\\\nسطر دوم.",
    "سطر نخست  \n\nبند دوم.",
    "# عنوان  \nسطر دوم.",
    "عنوان  \n===\nشرح.",
])
def test_ordinary_block_boundaries_are_not_marked_as_hard_breaks(text):
    assert not any(s["kind"] == "markdown_hard_break" for s in mechanics.detect_protected(text))


@pytest.mark.parametrize("text,expected_action,expected", [
    ("متن ‌  \nپایان", "patch", "متن   \nپایان"),
    ("متن  \n‌\n\nاين متن.", "flag", "متن  \n‌\n\nاین متن."),
    ("‌  \nمتن\n\n‌  \nپایان\n\nاين متن.", "flag", "‌  \nمتن\n\n‌  \nپایان\n\nاین متن."),
])
def test_automatic_patches_preserve_effective_hard_breaks(text, expected_action, expected):
    data = mechanics.check(text)
    assert {f["action"] for f in data["findings"] if f["check"] == "M07"} == {expected_action}
    result, error = api.call("validate_patches", {
        **data["validation_context"], "original_text": text, "patches": data["auto_patch_set"],
    })
    assert not error
    assert result["data"]["valid"] and result["data"]["revised_text"] == expected


@pytest.mark.parametrize("header", [
    "---\nslug: پيش‌نويس\ntitle: يك گزارش\n---",
    "\ufeff---\r\n# metadata\r\nslug: كتاب\r\n---",
    '---\n"نمایه": يك\n...',
])
def test_opening_markdown_metadata_survives_check_and_validate(header):
    text = header + "\nمتن يك گزارش."
    check, _ = api.call("check_mechanics", {"text": text})
    data = check["data"]
    assert data["detected_protected_spans"][0] == {"start": 0, "end": len(header), "kind": "markdown_metadata"}
    result, _ = api.call("validate_patches", {
        **data["validation_context"], "original_text": text, "patches": data["auto_patch_set"],
    })
    assert result["data"]["revised_text"] == header + "\nمتن یک گزارش."
    start = next(i for i, ch in enumerate(header) if ch in "يك")
    before = text[start]
    result, _ = api.call("validate_patches", {
        **data["validation_context"], "original_text": text, "patches": [
            {"patch_id": "metadata", "start": start, "end": start + 1, "before": before,
             "after": {"ي": "ی", "ك": "ک"}[before]},
        ],
    })
    assert result["data"]["issues"][0]["code"] == "protected_span"


@pytest.mark.parametrize("text", [
    "---\nيك خط از بدنه\n---\nيك جمله.",
    "بند نخست.\n---\nعنوان: يك یادداشت\n---\nيك جمله.",
    "---\nslug: پيش‌نويس\nبدنه يك متن.",
])
def test_horizontal_rules_and_unclosed_metadata_leave_prose_editable(text):
    data = mechanics.check(text)
    assert not data["detected_protected_spans"]
    assert any(p["start"] == text.rindex("ي") for p in data["auto_patch_set"])


@pytest.mark.parametrize("source,expected", [
    ("```txt\nيك يادداشت.\n\nاين خطِ کد است.\n```\n\nاين متن.",
     "```txt\nيك يادداشت.\n\nاين خطِ کد است.\n```\n\nاین متن."),
    ("# يك عنوان\n\n[پرش](#يك-عنوان) برای اين متن.", "# يك عنوان\n\n[پرش](#يك-عنوان) برای این متن."),
    ("[مرجع]: ./كتاب.md\n\n[يك گزارش][مرجع].", "[مرجع]: ./كتاب.md\n\n[یک گزارش][مرجع]."),
    ("[^يادداشت]: توضیح.\n\nاین يك بند[^يادداشت].", "[^يادداشت]: توضیح.\n\nاین یک بند[^يادداشت]."),
])
def test_utf8_bom_preserves_first_line_markdown_and_original_offsets(source, expected):
    text = "\ufeff" + source
    data = mechanics.check(text)
    assert data["detected_protected_spans"][0] == {"start": 0, "end": 1, "kind": "utf8_bom"}
    for patch in data["auto_patch_set"]:
        assert text[patch["start"]:patch["end"]] == patch["before"]
    result, error = api.call("validate_patches", {
        **data["validation_context"], "original_text": text, "patches": data["auto_patch_set"],
    })
    assert not error
    assert result["data"]["valid"] and result["data"]["revised_text"] == "\ufeff" + expected


@pytest.mark.parametrize("start,end,after,valid", [
    (0, 0, "مقدمه.\n\n", False),
    (0, 1, "", False),
    (1, 1, "مقدمه.\n\n", True),
])
def test_patch_validation_keeps_the_utf8_bom_at_offset_zero(start, end, after, valid):
    text = "\ufeffمتن."
    check = mechanics.check(text)
    env, error = api.call("validate_patches", {
        **check["validation_context"], "original_text": text, "patches": [
            {"patch_id": "preface", "start": start, "end": end, "before": text[start:end], "after": after},
        ],
    })
    assert not error
    assert env["data"]["valid"] == valid
    if valid:
        assert env["data"]["revised_text"] == "\ufeff" + after + "متن."
    else:
        assert env["data"]["issues"][0]["code"] == "protected_span"


@pytest.mark.parametrize("text,expected", [
    ('<a href="./كتاب.md">يك گزارش</a>', '<a href="./كتاب.md">یک گزارش</a>'),
    ('<span title="عنوان يك" data-value="ك>ي">يك متن</span>', '<span title="عنوان يك" data-value="ك>ي">یک متن</span>'),
    ("<em>متن يك</em>يك نکته.", "<em>متن یک</em>یک نکته."),
    ("<code>يك شناسه</code> و يك نکته.", "<code>يك شناسه</code> و یک نکته."),
    ("<PRE>اين يك نمونه است.</pre>يك توضیح.", "<PRE>اين يك نمونه است.</pre>یک توضیح."),
    ("<!-- اين يك یادداشت است --> اين يك بند است.", "<!-- اين يك یادداشت است --> این یک بند است."),
])
def test_html_markup_stays_intact_and_visible_prose_can_touch_a_tag(text, expected):
    check, err = api.call("check_mechanics", {"text": text})
    assert not err
    data = check["data"]
    result, _ = api.call("validate_patches", {
        **data["validation_context"], "original_text": text, "patches": data["auto_patch_set"],
    })
    assert result["data"]["revised_text"] == expected
    assert data["detected_protected_spans"]
    span = data["detected_protected_spans"][0]
    start = span["start"] + 1
    blocked, _ = api.call("validate_patches", {
        **data["validation_context"], "original_text": text, "patches": [
            {"patch_id": "markup", "start": start, "end": start + 1, "before": text[start], "after": "X"},
        ],
    })
    assert blocked["data"]["issues"][0]["code"] == "protected_span"


def test_html_attributes_do_not_interrupt_a_prose_quotation():
    text = '«در <em title="عنوان">يك نقل</em> آمده» و يك پایان.'
    data = mechanics.check(text)
    assert [p["start"] for p in data["auto_patch_set"]] == [text.rindex("ي"), text.rindex("ك")]


@pytest.mark.parametrize("text,expected", [
    ("او گفت ”پایان”.", [None, None]),
    ("او گفت “خداحافظ”.", ["«", "»"]),
    ("«او گفت “فردا می‌آیم” و رفت.»", ["‘", "’"]),
    ("«بند نخست.\n\nاو گفت ‘فردا می‌آیم’ و رفت.»", []),
    ("‘او گفت «فردا می‌آیم» و رفت.’", []),
    ("او “API reference” را خواند.", []),
    ("او از “Beta نسخهٔ تازه” نام برد.", ["«", "»"]),
])
def test_quotation_recommendations_follow_matched_pairs(text, expected):
    data = mechanics.check(text)
    marks = [f for f in data["findings"] if f["check"] == "M09"]
    assert all(f["action"] == "flag" and f["rule_ids"] == ["PUN-007"] for f in marks)
    assert [f["candidate_patch"]["after"] if f["candidate_patch"] else None for f in marks] == expected


@pytest.mark.parametrize("heading", [
    'نمایشگر ۲۴" است.',
    'نمایشگر 24" است.',
    'نمایشگر ٢٤" است.',
    r'نمونهٔ \" در این سطر است.',
    'او گفت «اندازهٔ ۲۴" است».',
])
def test_literal_double_quote_does_not_hide_following_corrections(heading):
    text = heading + " اين يك گزارش است."
    check, err = api.call("check_mechanics", {"text": text})
    assert not err
    data = check["data"]
    assert all(f["check"] != "M09" for f in data["findings"])
    result, _ = api.call("validate_patches", {
        **data["validation_context"], "original_text": text, "patches": data["auto_patch_set"],
    })
    assert result["data"]["revised_text"] == heading + " این یک گزارش است."


@pytest.mark.parametrize("quotation", [
    '"يك نسخهٔ ۳"',
    r'"نمونهٔ \" يك متن ۳"',
    r'\\"يك نسخهٔ ۳"',
])
def test_closing_quote_after_digit_still_closes_real_quotation(quotation):
    text = "او گفت " + quotation + " و يك نکته."
    data = mechanics.check(text)
    assert [p["start"] for p in data["auto_patch_set"]] == [text.rindex("ي"), text.rindex("ك")]
    assert len([f for f in data["findings"] if f["check"] == "M09"]) == 2


@pytest.mark.parametrize("fence,separator", [
    ("- ```txt\n  متن يك\n\n  دو يك\n  ```", "\n\n"),
    ("1. نمونه:\n   - ```txt\n     متن يك\n     ```", "\n"),
    ("12. ~~~~txt\r\n    متن يك\r\n    ~~~\r\n    دو يك\r\n      ~~~~~", "\r\n"),
    ("+\t```txt\n\tمتن يك\n\t```", "\n"),
    ("* ```txt\n  متن يك", "\n\n"),
])
def test_fence_opened_on_a_list_marker_preserves_code_and_following_prose(fence, separator):
    text = fence + separator + "اين يك بند."
    checked, error = api.call("check_mechanics", {"text": text})
    assert not error
    data = checked["data"]
    result, _ = api.call("validate_patches", {
        **data["validation_context"], "original_text": text, "patches": data["auto_patch_set"],
    })
    assert result["data"]["revised_text"] == fence + separator + "این یک بند."
    start = text.index("ي")
    blocked, _ = api.call("validate_patches", {
        **data["validation_context"], "original_text": text,
        "patches": [{"patch_id": "code", "start": start, "end": start + 1, "before": "ي", "after": "ی"}],
    })
    assert blocked["data"]["issues"][0]["code"] == "protected_span"


def test_list_item_with_inline_backticks_leaves_continuation_editable():
    text = "- ```يك``` اين يك بند.\n  اين يك ادامه."
    data = mechanics.check(text)
    result, _ = api.call("validate_patches", {
        **data["validation_context"], "original_text": text, "patches": data["auto_patch_set"],
    })
    assert result["data"]["revised_text"] == "- ```يك``` این یک بند.\n  این یک ادامه."


@pytest.mark.parametrize("opener", ["«", '"', "“"])
def test_unmatched_quote_inside_protected_identifier_leaves_following_prose_editable(opener):
    identifier = opener + "يك"
    text = f"شناسه {identifier} و سپس يك گزارش منتشر شد."
    protected = [{"locator": {"text": identifier}, "kind": "name"}]
    checked, error = api.call("check_mechanics", {"text": text, "protected_spans": protected})
    assert not error
    data = checked["data"]
    result, _ = api.call("validate_patches", {
        **data["validation_context"], "original_text": text, "patches": data["auto_patch_set"],
    })
    assert result["data"]["revised_text"] == f"شناسه {identifier} و سپس یک گزارش منتشر شد."


def test_paired_quotation_is_still_recognized_with_a_protected_opening_mark():
    text = "او گفت «يك متن». سپس يك گزارش منتشر شد."
    mark = text.index("«")
    data = mechanics.check(text, protected_spans=[{"start": mark, "end": mark + 1, "kind": "user"}])
    assert [f["action"] for f in data["findings"] if f["check"] == "M01"] == [
        "flag", "flag", "patch", "patch",
    ]


def test_real_quotation_after_unmatched_protected_mark_keeps_its_advisory_boundary():
    text = "شناسه «باز. او گفت “طرح مورد استفاده قرار گرفت”. طرح مورد استفاده قرار گرفت."
    identifier = text.index("«")
    protected = [{"start": identifier, "end": identifier + len("«باز"), "kind": "name"}]
    result = mechanics.document_findings(text, "professional", protected)
    assert [f["start"] for f in result if f["check"] == "M15"] == [text.rindex("مورد استفاده")]


@pytest.mark.parametrize("block", [
    "    ```txt\n    يك کد.\n    ```",
    "        يك کد.",
])
def test_multiline_footnote_edits_continuation_and_preserves_nested_code(block):
    prefix = "بند نخست[^يادداشت].\n\n[^يادداشت]: اين يك یادداشت است.\n\n"
    suffix = "\n\n    اين يك ادامه است.\n\nاين يك بند."
    text = prefix + block + suffix
    data = mechanics.check(text)
    result, _ = api.call("validate_patches", {
        **data["validation_context"], "original_text": text, "patches": data["auto_patch_set"],
    })
    assert result["data"]["revised_text"] == (
        prefix.replace("اين يك", "این یک") + block + suffix.replace("اين يك", "این یک")
    )
    start = text.index("يك کد.")
    blocked, _ = api.call("validate_patches", {
        **data["validation_context"], "original_text": text,
        "patches": [{"patch_id": "code", "start": start, "end": start + 1, "before": "ي", "after": "ی"}],
    })
    assert blocked["data"]["issues"][0]["code"] == "protected_span"


def test_unclosed_footnote_fence_ends_before_dedented_prose():
    prefix = "بند نخست[^يادداشت].\n\n[^يادداشت]: توضیح.\n\n    ```txt\n    يك کد.\n"
    text = prefix + "اين يك بند دیگر."
    data = mechanics.check(text)
    result, _ = api.call("validate_patches", {
        **data["validation_context"], "original_text": text, "patches": data["auto_patch_set"],
    })
    assert result["data"]["revised_text"] == prefix + "این یک بند دیگر."


@pytest.mark.parametrize("formula", [
    r"$\text{يك}:۵%۲$",
    r"$\text{يك \$۵} = ۲$",
    "$$\r\n\\text{يك}=۱۲.۵\r\n$$",
])
def test_markdown_math_is_protected_but_prose_remains_editable(formula):
    text = "اين يك فرمول است: " + formula + " و يك توضیح."
    data = mechanics.check(text, profile_id="professional")
    revised, _ = api.call("validate_patches", {
        **data["validation_context"], "original_text": text, "patches": data["auto_patch_set"],
    })
    assert revised["data"]["revised_text"] == "این یک فرمول است: " + formula + " و یک توضیح."
    assert not [f for f in data["findings"] if f["check"] == "M03"]
    start = text.index("يك", text.index("$"))
    blocked, _ = api.call("validate_patches", {
        **data["validation_context"], "original_text": text,
        "patches": [{"patch_id": "math", "start": start, "end": start + 1, "before": "ي", "after": "ی"}],
    })
    assert blocked["data"]["issues"][0]["code"] == "protected_span"


@pytest.mark.parametrize("text", [
    "مبلغ $۵ و $۲۰ برای اين يك آزمایش است.",
    r"اين \$يك علامت\$ در متن است.",
    "$$\n\nاين يك بند.\n\n$$",
])
def test_currency_or_incomplete_dollar_markup_leaves_prose_editable(text):
    data = mechanics.check(text)
    assert not data["detected_protected_spans"]
    assert data["auto_patch_set"]


@pytest.mark.parametrize("literal", [
    '{#بخش:يادداشت .گروه data-name="يك عنوان"}',
    '{.گروه #بخش:يادداشت}',
    "[بنگرید @مرجع_يك; @پژوهش_كتاب، ص ۲]",
    "@مرجع_يك",
    "@{مرجع_يك.}",
])
def test_pandoc_anchors_and_citations_keep_their_exact_spelling(literal):
    text = f"## يك عنوان {literal}\n\nاين يك متن است."
    data = mechanics.check(text, profile_id="professional")
    revised, _ = api.call("validate_patches", {
        **data["validation_context"], "original_text": text, "patches": data["auto_patch_set"],
    })
    assert revised["data"]["revised_text"] == f"## یک عنوان {literal}\n\nاین یک متن است."
    start = text.index("ي", text.index(literal))
    blocked, _ = api.call("validate_patches", {
        **data["validation_context"], "original_text": text,
        "patches": [{"patch_id": "id", "start": start, "end": start + 1, "before": "ي", "after": "ی"}],
    })
    assert blocked["data"]["issues"][0]["code"] == "protected_span"


@pytest.mark.parametrize("source,expected", [
    (r"اين \@يك واژه است. اين \{#يادداشت} متن است.", r"این \@یک واژه است. این \{#یادداشت} متن است."),
    ("[يك نوشته دربارهٔ `@مرجع_يك`].", "[یک نوشته دربارهٔ `@مرجع_يك`]."),
    ("[يك بخش و @مرجع_يك](#بخش:يادداشت).", "[یک بخش و @مرجع_يك](#بخش:يادداشت)."),
])
def test_escaped_syntax_and_link_text_stay_editable(source, expected):
    data = mechanics.check(source)
    result, _ = api.call("validate_patches", {
        **data["validation_context"], "original_text": source, "patches": data["auto_patch_set"],
    })
    assert result["data"]["revised_text"] == expected


@pytest.mark.parametrize("heading,link", [
    ("# يك عنوان", "[برو](#يك-عنوان)"),
    ("## [يك عنوان](https://example.org/docs)", "[برو](#يك-عنوان)"),
    ("## [يك عنوان][manual]\n\n[manual]: https://example.org/docs", "[برو](#يك-عنوان)"),
    ("## __يك عنوان__", "[برو](#يك-عنوان)"),
    ("## يك &amp; فارسی", "[برو](#يك--فارسی)"),
    ("## *يك* _متن_ ##", "[برو](<#%D9%8A%D9%83-%D9%85%D8%AA%D9%86>)"),
    ("عنوان يك\r\n---------", "[برو][ref]\r\n\r\n[ref]: #عنوان-يك"),
    ("# يك عنوان\n\n# يك عنوان", "[برو](#يك-عنوان-1)"),
    ("# يك عنوان\n\n# یک عنوان", "[برو](#یک-عنوان)"),
])
def test_local_links_preserve_generated_heading_anchors(heading, link):
    text = heading + "\n\nاين يك توضیح است.\n\n" + link
    data = mechanics.check(text)
    result, _ = api.call("validate_patches", {
        **data["validation_context"], "original_text": text, "patches": data["auto_patch_set"],
    })
    assert result["data"]["revised_text"] == heading + "\n\nاین یک توضیح است.\n\n" + link
    start = text.index("ي")
    blocked, _ = api.call("validate_patches", {
        **data["validation_context"], "original_text": text,
        "patches": [{"patch_id": "anchor", "start": start, "end": start + 1, "before": "ي", "after": "ی"}],
    })
    assert blocked["data"]["issues"][0]["code"] == "protected_span"


@pytest.mark.parametrize("heading,link,fragment", [
    ("# بخش", "[ارجاع](#بخش)", "بخش"),
    ("بخش\n====", "[ارجاع](#بخش)", "بخش"),
    ("# بخش\n\nتوضیح نخست.\n\n# بخش", "[ارجاع][ref]\n\n[ref]: #بخش-1", "بخش-1"),
])
@pytest.mark.parametrize("before_original", [False, True])
def test_duplicate_heading_cannot_redirect_an_existing_section_link(heading, link, fragment, before_original):
    text = f"{heading}\n\nاین بخش اصلی است.\n\n{link}"
    target = text.rindex("بخش", 0, len(heading))
    at = 0 if before_original else text.index(link)
    addition = "# بخش\n\nبخش تازه.\n\n"
    checked = mechanics.check(text)
    result, error = api.call("validate_patches", {
        **checked["validation_context"], "original_text": text,
        "patches": [{"patch_id": "heading", "start": at, "end": at, "before": "", "after": addition}],
    })
    assert not error
    data = result["data"]
    if before_original:
        assert data["issues"] == [{"code": "markdown_heading_target", "fragment": fragment, "start": target}]
        assert data["revised_text"] is None
    else:
        assert data["valid"] and data["revised_text"] == text[:at] + addition + text[at:]


@pytest.mark.parametrize("heading,link", [
    ("# يك عنوان", "[برو](other.md#يك-عنوان)"),
    ("# يك عنوان", "[برو](#یک-عنوان)"),
    ("# يك عنوان {#نمونه}", "[برو](#نمونه)"),
])
def test_heading_edits_remain_available_without_a_matching_generated_anchor(heading, link):
    text = heading + "\n\n" + link
    data = mechanics.check(text)
    result, _ = api.call("validate_patches", {
        **data["validation_context"], "original_text": text, "patches": data["auto_patch_set"],
    })
    assert result["data"]["revised_text"] == heading.replace("يك", "یک") + "\n\n" + link
