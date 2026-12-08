"""Evaluate rule retrieval on editor questions across registers and exact ID lookups."""
import pytest

from negaresh import api


REVIEW_QUESTIONS = [
    ("ORT-045", "برای سقف گنبد تاق بنویسم یا طاق؟"),
    ("INT-009", "دو سند برای سال تأسیس عدد متفاوتی نوشته‌اند"),
    ("GRM-050", "آیا هرگز باید با فعل منفی بیاید؟"),
    ("GRM-049", "بچه‌ها خوششان آمد یا آمدند؟"),
    ("DSC-010", "چراغ سمت راست کدام قطعه است؟"),
    ("GRM-051", "آیا تأیید مدیر برای پذیرش کافی است یا فقط شرط لازم است؟"),
    ("INT-010", "تیتر خبر وعده را قطعی جلوه می‌دهد"),
    ("DSC-011", "چطور برای نمره‌ای که به کتاب می‌دهم دلیل بیاورم؟"),
    ("TRM-011", "آیا ده پانزده نفر یعنی حداکثر پانزده نفر؟"),
    ("GRM-046", "مدیر مدرسه و درمانگاه یک نفر است یا دو نفر؟"),
]

ADDITIONAL_QUESTIONS = [
    ("INT-009", "سال انتشار در شناسنامه و در فهرست کتابخانه یکی نیست. کدام تاریخ را ثبت کنم؟"),
    ("GRM-050", "«هرگز» در جملهٔ پرسشی هم فعل را منفی می‌کند؟"),
    ("INT-010", "در متن خبر فقط از احتمال ادغام می‌گویند ولی از تیتر برمی‌آید که ادغام انجام شده است."),
    ("DSC-011", "نقد فیلم را با چه معیاری بنویسم تا خواننده بفهمد چرا این امتیاز را داده‌ام؟"),
    ("GRM-051", "داشتن مدرک برای ثبت‌نام لازم است. آیا از این جمله برمی‌آید که هر دارندهٔ مدرک پذیرفته می‌شود؟"),
    ("ORT-045", "املای طاق در شرح معماری بنا چیست؟"),
]


REGISTER_QUESTIONS = [
    ("academic", "INT-001", "پژوهشگر نوشته «شاید». می‌شود این قید را از نتیجه برداشت؟"),
    ("academic", "DSC-008", "دو متغیر با هم بالا رفته‌اند. می‌توانم بنویسم اولی باعث افزایش دومی شده؟"),
    ("literary", "INT-005", "در داستان مادربزرگ به نوه‌اش می‌گوید «بیا بریم». این لحن را رسمی کنم؟"),
    ("journalistic", "INT-003", "مصاحبه‌شونده یک فعل را اشتباه گفته است. عین حرفش را داخل گیومه اصلاح کنم؟"),
    ("technical_instructional", "DSC-010", "وقتی می‌نویسم «پیچ سمت چپ»، خواننده از کدام طرف به دستگاه نگاه می‌کند؟"),
    ("conversational", "USG-012", "در پیام به دوستم بنویسم سه تا بلیت گرفتم یا سه بلیت گرفتم؟"),
    ("general_nonfiction", "INT-009", "دو زندگینامه دربارهٔ زادروز یک شاعر هم‌نظر نیستند. چه تاریخی بنویسم؟"),
    ("persuasive_marketing_social", "INT-008", "روی جلد کتاب چه بنویسم که خریدار بداند این کتاب به دردش می‌خورد؟"),
    ("professional", "GRM-051", "گفته‌اند «در باز نمی‌شود مگر اینکه کارت بزنید». آیا کارت زدن حتماً در را باز می‌کند؟"),
    ("academic", "GRM-051", "چه فرقی میان لازم بودن یک شرط و کافی بودن آن در نتیجه‌گیری هست؟"),
    ("technical_instructional", "STY-010", "اگر هر سطر راهنما سه کار جدا از خواننده بخواهد چطور مراحل را بچینم؟"),
    ("literary", "STY-009", "در این شعر سه بار «برگرد» آمده تا آهنگش حفظ شود. تکرار را کم کنم؟"),
    ("academic", "INT-007", "ترجمه روان است، ولی احتمال می‌دهم یک بند از اصل جا افتاده باشد."),
    ("professional", "INT-006", "مشتری می‌خواهد بفهمد کجاها متنش را عوض کرده‌ام و چرا."),
    ("journalistic", "INT-010", "سخنگو گفته امیدوار است قطار امسال راه بیفتد. تیتر «قطار امسال راه می‌افتد» دقیق است؟"),
    ("general_nonfiction", "GRM-026", "از کجا بفهمم ضمیر «او» به کدام یک از دو نفر برمی‌گردد؟"),
]


# These questions were written before revising the ranking and topic vocabulary.
PARAPHRASE_QUESTIONS = [
    ("literary", "INT-005", "ویراستار می‌خواهد همهٔ شخصیت‌های رمان مثل راوی حرف بزنند. لحن هر شخصیت چه می‌شود؟"),
    ("academic", "DSC-008", "از همراهی دو پدیده می‌توان رابطهٔ علّی نتیجه گرفت؟"),
    ("academic", "INT-001", "اگر «احتمالاً» را برداریم، ادعای مقاله محکم‌تر از داده‌ها نمی‌شود؟"),
    ("professional", "INT-006", "تحویل نسخهٔ ویرایش‌شده کافی است یا باید تغییرات را برای صاحب اثر توضیح داد؟"),
    ("technical_instructional", "DSC-010", "چپ و راست قطعات را از دید تعمیرکار می‌نویسند یا از روبه‌روی دستگاه؟"),
    ("journalistic", "INT-003", "در متن مصاحبه می‌شود لغزش زبانی گوینده را بی‌خبر از او درست کرد؟"),
    ("conversational", "USG-012", "«چهار تا سیب» توی حرف روزمره ایراد دارد؟"),
    ("general_nonfiction", "INT-009", "منبع اول سال تولد را ۱۲۹۵ و منبع دوم ۱۲۹۶ ضبط کرده است. چطور گزارش کنم؟"),
    ("academic", "GRM-051", "از این‌که بدون گذرنامه نمی‌توان سفر کرد نتیجه می‌شود گذرنامه به‌تنهایی کافی است؟"),
    ("literary", "STY-009", "شاعر واژهٔ «باز» را برای ضرباهنگ چند بار آورده. حذفش کنم؟"),
    ("technical_instructional", "STY-010", "دستور نصب را چطور به گام‌هایی تقسیم کنم که کاربر بتواند هر کدام را جدا انجام دهد؟"),
    ("persuasive_marketing_social", "INT-008", "برای معرفی رمان به کسی که هنوز آن را نخوانده چه اطلاعاتی بیاوریم؟"),
    ("professional", "ORT-003", "چرا در دفتر ها بین اسم و علامت جمع فاصله افتاده؟"),
    ("professional", "PUN-007", "در پایان نقل مستقیم نقطه را کدام طرف گیومه بگذارم؟"),
    ("academic", "PUN-003", "برای بخش اعشاری عدد از کدام علامت استفاده کنم؟"),
    ("journalistic", "INT-010", "فرق خبر افتتاح با قول افتتاح در عنوان روزنامه چطور معلوم شود؟"),
]


COUNTER_AND_EXCEPTION_QUESTIONS = [
    ("conversational", "USG-012", "می‌خوام بنویسم «۹ تا خرما بردار». آوردن تا اشکالی دارد؟"),
    ("academic", "USG-012", "در شرح نمونه‌ها «هفده تا پرسشنامه» مناسب است؟"),
    ("general_nonfiction", "PUN-013", "در بازهٔ چهار تا هشت سال به جای «تا» خط تیره بنویسم؟"),
    ("literary", "STY-009", "تکرار یک نام در دو مصراع برای حفظ موسیقی کلام بوده. نگهش دارم؟"),
    ("general_nonfiction", "ORT-032", "واژه‌های تکراری مثل کم‌کم را با نیم‌فاصله می‌نویسند؟"),
    ("academic", "GRM-044", "تا وقتی که باران بند نیامده بیرون نرو. این «تا» زمان را می‌رساند یا شرط را؟"),
    ("professional", "INT-006", "برای مقایسهٔ قبل و بعد و گفتن علت اصلاحات چه گزارشی به نویسنده بدهم؟"),
    ("academic", "GRM-051", "ثبت پرونده لازمهٔ بررسی است. آیا از این الزام می‌شود نتیجه گرفت که هر پرونده‌ای بررسی خواهد شد؟"),
]


EDITORIAL_INTEGRITY_QUESTIONS = [
    ("professional", "INT-006", "برای تحویل نسخهٔ نهایی، کدام اصلاح‌ها را باید به سفارش‌دهنده توضیح بدهم؟"),
    ("academic", "INT-006", "استاد می‌خواهد بداند چرا عبارت نتیجه‌گیری را عوض کرده‌ام. چه چیزهایی را ثبت کنم؟"),
    ("literary", "INT-006", "چطور علت بازنویسی بخش‌هایی از داستان را به نویسنده نشان بدهم؟"),
    ("professional", "INT-005", "مشتری فقط غلط‌گیری خواسته. می‌توانم متنش را از نو بنویسم؟"),
    ("academic", "INT-001", "«در نمونهٔ ما» را حذف کنم تا نتیجه کلی‌تر به نظر برسد؟"),
    ("professional", "INT-004", "شمارهٔ قرارداد در نقل سند باید همان بماند؟"),
    ("journalistic", "INT-003", "غلط دستوری سخنران را در گیومه تصحیح کنم؟"),
    ("technical_instructional", "GRM-051", "تأیید ناظر پیش از شروع لازم است. آیا هرجا تأیید گرفتیم اجازهٔ شروع داریم؟"),
    ("professional", "INT-009", "دو شاهد زمان وقوع را متفاوت ذکر کرده‌اند؛ آیا تاریخ میانه‌ای بنویسم؟"),
    ("literary", "STY-009", "نویسنده عمداً یک پرسش را سه بار برای تأکید آورده؛ کمش کنم؟"),
]


@pytest.mark.parametrize("questions,first,five", [
    ([("professional", rid, q) for rid, q in REVIEW_QUESTIONS], 9, 10),
    ([("professional", rid, q) for rid, q in ADDITIONAL_QUESTIONS], 5, 6),
    (REGISTER_QUESTIONS, 11, 16),
    (PARAPHRASE_QUESTIONS, 14, 16),
    (COUNTER_AND_EXCEPTION_QUESTIONS, 7, 8),
    (EDITORIAL_INTEGRITY_QUESTIONS, 7, 10),
])
def test_question_retrieval(questions, first, five):
    ranks = {}
    for profile, target, query in questions:
        env, error = api.call("search_rules", {"query": query, "context": {"profile_id": profile}, "limit": 5})
        assert not error
        ids = [rule["id"] for rule in env["data"]["results"]]
        ranks[query] = ids.index(target) + 1 if target in ids else None
    assert sum(rank == 1 for rank in ranks.values()) >= first, ranks
    assert sum(rank is not None for rank in ranks.values()) >= five, ranks


def test_every_rule_id_round_trips_through_both_search_interfaces():
    import json
    from negaresh.corpus import load
    from negaresh.server import _chatgpt_call

    for rid in load().rules:
        env, err = api.call("search_rules", {"query": rid})
        assert not err and [r["id"] for r in env["data"]["results"]] == [rid]
        result = _chatgpt_call("search", {"query": rid.lower()})
        assert [r["id"] for r in json.loads(result.content[0].text)["results"]] == [rid]


def test_verbatim_titles_and_aliases_remain_discoverable():
    from collections import defaultdict
    from negaresh.corpus import load
    from negaresh.search import search

    lookup = defaultdict(set)
    for rule in load().rules.values():
        for label in [rule["title_fa"], rule["title_en"], *rule["aliases"]]:
            lookup[label].add(rule["id"])
    for label, expected in lookup.items():
        results = search(label, limit=1)
        assert results and results[0]["rule"]["id"] in expected, label


def test_counter_lookup_keeps_conversational_exception():
    result = api.call("search_rules", {"query": "٤ تا خرما", "context": {"profile_id": "conversational"}})[0]
    first = result["data"]["results"][0]
    assert first["id"] == "USG-012" and not first["applies_to_profile"] and first["exceptions"]

@pytest.mark.parametrize("query,category", [("GRM-۹۹۹", None), ("ORT-۰۰۳", "grammar")])
def test_id_lookup_does_not_replace_a_missing_citation_with_context(query, category):
    env, _ = api.call("search_rules", {"query": query, "category": category, "context_text": "نقل مستقیم"})
    assert env["status"] == "no_match"
    found = api.call("get_rule", {"rule_id": "ort-۰۰۳"})[0]["data"]["rule"]
    assert found["id"] == "ORT-003"


def test_example_lookup_preserves_literal_spacing_and_counterexample():
    result = api.call("search_rules", {"query": "نامه   رسید."})[0]["data"]["results"][0]
    assert result["id"] == "PUN-012" and result["match_rationale"] == "example"
    assert result["matched_example"]["wrong"] == "نامه   رسید."
    assert result["matched_example"]["right"] == "نامه رسید."


@pytest.mark.parametrize("query,expected", [
    ("گفته‌اند بدون کارت ورود ممنوع است. آیا هر کسی کارت دارد حتماً حق ورود دارد؟", "GRM-051"),
    ("اگر قرارداد می‌گوید فقط به شرط پرداخت بررسی می‌کنیم، می‌توان نوشت پرداخت به‌تنهایی نتیجه را قطعی می‌کند؟", "GRM-051"),
    ("گفته‌اند درخواست بدون مهر ثبت نمی‌شود. از کجا معلوم درخواست مهرشده ثبت شود؟", "GRM-051"),
    ("تا وقتی برف می‌آید جاده بسته است؛ این تا شرط است یا زمان؟", "GRM-044"),
])
def test_prerequisite_and_temporal_clause_retrieval(query, expected):
    env, error = api.call("search_rules", {"query": query, "context": {"profile_id": "professional"}, "limit": 3})
    assert not error
    ids = [rule["id"] for rule in env["data"]["results"]]
    assert expected in ids
    if expected == "GRM-044":
        assert ids[0] == expected


@pytest.mark.parametrize("query", [
    "چه فرقی میان نقل‌قول مستقیم و بازگویی هست؟",
    "چه فرقی میان «نقل   قول مستقیم» و بازگویی هست؟",
])
def test_phrase_matches_across_written_separators(query):
    env, _ = api.call("search_rules", {"query": query})
    first = env["data"]["results"][0]
    assert first["id"] == "INT-003" and first["match_rationale"] == "normalized"


@pytest.mark.parametrize("query,rule_id", [("گیومه‌بندی", "PUN-007"), ("عدد. و معدود", "GRM-019")])
def test_partial_word_and_cross_sentence_matches_stay_lexical(query, rule_id):
    env, _ = api.call("search_rules", {"query": query})
    hit = next(r for r in env["data"]["results"] if r["id"] == rule_id)
    assert hit["match_rationale"] == "lexical"


@pytest.mark.parametrize("query,context,rule_id", [
    ("نشانه گذاری", "نامه   رسید.", "PUN-012"),
    ("دستور", "پنج کتاب‌ها", "GRM-019"),
    ("نشانه‌گذاری", "نخست; دوم", "PUN-003"),
])
def test_exact_example_in_context_focuses_a_broad_search(query, context, rule_id):
    plain, _ = api.call("search_rules", {"query": query, "limit": 1})
    contextual, _ = api.call("search_rules", {"query": query, "context_text": context, "limit": 1})
    assert plain["data"]["results"][0]["id"] != rule_id
    first = contextual["data"]["results"][0]
    assert first["id"] == rule_id
    assert first["match_rationale"] == "context_example"
    assert first["matched_example"]["wrong"] == context


def test_context_adds_a_specific_rule_without_an_exact_example():
    q = {"query": "نشانه گذاری", "category": "punctuation", "limit": 3}
    context = "برای دو بخش جمله، اینجا نقطه بگذارم یا نقطه‌ویرگول؟"
    plain, _ = api.call("search_rules", q)
    contextual, _ = api.call("search_rules", {**q, "context_text": context})
    assert "PUN-005" not in [r["id"] for r in plain["data"]["results"]]
    result = contextual["data"]["results"]
    assert "PUN-005" in [r["id"] for r in result]
    assert all(r["category"] == "punctuation" for r in result)


def test_context_keeps_explicit_rule_lookup_and_no_match_behavior():
    for query in ("ORT-001", "نیم فاصله"):
        plain, _ = api.call("search_rules", {"query": query, "limit": 1})
        contextual, _ = api.call("search_rules", {"query": query, "context_text": "نخست; دوم", "limit": 1})
        assert contextual["data"]["results"][0]["id"] == plain["data"]["results"][0]["id"]
    fallback, _ = api.call("search_rules", {"query": "🧩", "context_text": "نامه   رسید.", "limit": 1})
    assert fallback["data"]["results"][0]["id"] == "PUN-012"


def test_cli_search_accepts_context():
    import json
    import subprocess
    import sys

    response = subprocess.run(
        [sys.executable, "-m", "negaresh.cli", "search", "نشانه گذاری", "--context", "نامه   رسید.",
         "--category", "punctuation", "--profile", "professional", "--limit", "1"],
        capture_output=True, check=True,
    )
    results = json.loads(response.stdout)["data"]["results"]
    assert [r["id"] for r in results] == ["PUN-012"]
    assert results[0]["category"] == "punctuation" and results[0]["applies_to_profile"]
