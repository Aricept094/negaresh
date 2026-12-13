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
        for query in (label, f"«{label}»"):
            results = search(query, limit=len(expected))
            assert {hit["rule"]["id"] for hit in results} == expected, query


@pytest.mark.parametrize("query,expected,rationale", [
    ("« با »", "GRM-006", "alias"),
    ('"reference"', "DSC-002", "alias"),
    ("“حرف اضافه مركب”", "ORT-040", "alias"),
    ("«به وسيلهٔ»", "GRM-014", "alias"),
    ("«اين» و «آن»", "ORT-009", "title"),
    ("««این» و «آن»»", "ORT-009", "title"),
    ("«چه»", "ORT-010", "title"),
    ("« »", "PUN-007", "alias"),
    ("«ك»", "PUN-011", "alias"),
    ("«ي»", "PUN-011", "alias"),
    ("«كتاب علي»", "PUN-011", "example"),
    ("«كتاب‌هايم»", "ORT-017", "alias"),
])
def test_quoted_labels_preserve_title_and_keyboard_distinctions(query, expected, rationale):
    env, error = api.call("search_rules", {"query": query, "context_text": "نامه   رسید.", "limit": 1})
    assert not error
    hit = env["data"]["results"][0]
    assert (hit["id"], hit["match_rationale"]) == (expected, rationale)
    if rationale == "example":
        assert hit["matched_example"]["wrong"] == "كتاب علي"


@pytest.mark.parametrize("query", ["«نامه   رسید.»", "“نامه   رسید.”", '"نامه   رسید."'])
def test_wrapped_example_preserves_internal_spacing(query):
    env, error = api.call("search_rules", {"query": query, "context_text": "كتاب علي", "limit": 1})
    assert not error
    hit = env["data"]["results"][0]
    assert (hit["id"], hit["match_rationale"]) == ("PUN-012", "example")
    assert hit["matched_example"]["wrong"] == "نامه   رسید."
    assert hit["matched_example"]["right"] == "نامه رسید."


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


@pytest.mark.parametrize("expected,query,rank", [
    ("DSC-002", "در جملهٔ دوم نوشته‌ام «این باعث شد». خواننده نمی‌فهمد منظور کدام اتفاق است؛ چطور روشنش کنم؟", 1),
    ("DSC-007", "کتاب برای دانش‌آموزی است که هنوز مشتق نخوانده؛ توضیح مشتق را در متن اصلی بیاورم یا در کادر جدا؟", 1),
    ("DSC-011", "در معرفی انتقادی نوشته‌ام کتاب ضعیف است؛ آیا باید بگویم کدام بخش و چرا؟", 3),
    ("INT-007", "ترجمه روان است اما بعضی جمله‌های انگلیسی در فارسی نیامده‌اند؛ موقع ویرایش چه کنم؟", 1),
    ("GRM-040", "«مریم علی را خسته دید»؛ خواننده از کجا بفهمد خسته مریم بوده یا علی؟", 1),
    ("GRM-046", "از «عکس سارا و رضا» معلوم است یک عکس گرفته‌اند یا از هرکدام عکسی جدا داریم؟", 1),
    ("TRM-010", "اگر کلمات سخنران مهم نیست و فقط مقصود حرفش را می‌خواهم، باید جمله را داخل علامت نقل بگذارم؟", 1),
    ("DSC-002", "سطر بعد می‌گوید این سبب تأخیر شد، ولی پیش از آن دو اتفاق آمده است. از کجا روشن کنم منظور از این چیست؟", 1),
    ("DSC-007", "مخاطب پایهٔ هشتم هنوز لگاریتم نخوانده است؛ فرمول را در متن اصلی نگه دارم یا در کادر تکمیلی بگذارم؟", 1),
    ("DSC-011", "در نقد کتاب فقط نوشته‌ام استدلال ناموفق است. داوری را چطور با نمونه‌ای از فصل سوم توضیح بدهم؟", 1),
    ("INT-007", "چند جمله در ترجمه جا افتاده ولی بازخوانی فارسی آن را نشان نمی‌دهد؛ باید اصل انگلیسی را مقابله کنم؟", 1),
    ("GRM-040", "«حسن لیلا را مغموم دید»؛ معلوم نیست حالت فاعل را گفته‌ام یا مفعول را.", 1),
    ("GRM-046", "«گزارش بخش پژوهش و آموزش» یعنی یک گزارش مشترک یا از هر بخش یک گزارش جدا؟", 1),
    ("TRM-010", "به جای آوردن جمله‌های گوینده، می‌خواهم فقط خلاصهٔ حرفش را بگویم و نام او را هم نگه دارم.", 1),
    ("GRM-051", "می‌گویند بدون ضامن قرارداد نمی‌بندند. داشتن ضامن برای بستن قرارداد کافی است یا فقط لازم است؟", 1),
])
def test_everyday_editing_questions_retrieve_the_rule(expected, query, rank):
    env, error = api.call("search_rules", {
        "query": query, "context": {"profile_id": "professional"}, "limit": 3,
    })
    assert not error
    assert expected in [r["id"] for r in env["data"]["results"][:rank]]


@pytest.mark.parametrize("target,question", [
    ("DSC-009", "نویسنده می‌گوید شرکت مثل خانواده است، پس کارمند نباید استعفا دهد. ایراد این دلیل چیست؟"),
    ("DSC-009", "ساختمان مثل کشتی است، بنابراین باید همه از مدیر اطاعت کنند. ایراد این استدلال کجاست؟"),
    ("GRM-051", "بدون رسید پول پس نمی‌دهند. آیا رسید را نشان بدهم حتماً پولم را پس می‌دهند؟"),
    ("GRM-051", "بدون گذرنامه مسافر را نمی‌پذیرند. آیا اگر گذرنامه داشته باشم قطعاً سوار می‌شوم؟"),
    ("GRM-051", "بدون مهر درخواست ثبت نمی‌شود؛ اگر مهر بزنم حتماً ثبت می‌شود؟"),
])
def test_implicit_reasoning_questions_retrieve_the_rule(target, question):
    env, error = api.call("search_rules", {"query": question, "limit": 1})
    assert not error
    first = env["data"]["results"][0]
    assert (first["id"], first["match_rationale"]) == (target, "normalized")


@pytest.mark.parametrize("target,question", [
    ("DSC-009", "شرکت را به خانواده تشبیه کرده و از آن نتیجه گرفته که اعتراض بی‌احترامی است. آیا این استدلال درست است؟"),
    ("DSC-009", "دانشگاه مانند یک کارخانه است؛ پس باید استادان را با تعداد مقاله سنجید. این نتیجه‌گیری معتبر است؟"),
    ("DSC-009", "چون شهر مثل خانه است، باید شهردار مثل پدر تصمیم بگیرد. آیا این دلیل قانع‌کننده است؟"),
    ("DSC-009", "دو مدرسه به یک اندازه کلاس دارند. آیا از این شباهت می‌توان نتیجه گرفت که هزینه‌هایشان یکسان است؟"),
    ("DSC-009", "نویسنده می‌گوید کشور مثل کشتی است، پس همه باید فرمان ببرند. آیا چنین استدلالی درست است؟"),
    ("DSC-009", "دو دارو هم‌رنگ‌اند؛ پس اثرشان یکی است. اشکال این قیاس چیست؟"),
    ("DSC-009", "آیا از شباهت ظاهری دو ابزار می‌شود نتیجه گرفت که کاربردشان هم یکی است؟"),
    ("DSC-009", "Does the analogy support this conclusion?"),
    ("DSC-006", "در مقایسهٔ جمعیت تهران با شیراز چه چیزی را باید در طرف دوم تکرار کنم؟"),
    ("DSC-006", "در جمله «درآمد پزشکان بیشتر از معلمان است» دو طرف مقایسه هم‌جنس نیستند. چه بنویسم؟"),
    ("DSC-006", "در عبارت «حقوق علی از رضا بیشتر است» آیا باید حقوق را دوباره بیاورم؟"),
    ("DSC-006", "آیا در مقایسه دو گروه باید ساختار دو طرف یکسان باشد؟"),
    ("DSC-006", "در گزارش میانگین گروه اول را با خود گروه دوم مقایسه کرده‌اند. چه کلمه‌ای افتاده؟"),
    ("DSC-006", "آیا «در مقایسه با» و «نسبت به» را با هم بیاورم؟"),
    ("DSC-006", "قیمت مسکن در تهران را با شیراز مقایسه کردم. ساختار جمله درست است؟"),
])
@pytest.mark.parametrize("context", ["", "نامه   رسید."])
def test_search_distinguishes_analogy_from_comparison_wording(target, question, context):
    env, error = api.call("search_rules", {"query": question, "context_text": context, "limit": 1})
    assert not error
    result = env["data"]["results"][0]
    assert result["id"] == target
    assert result["action"] == ("flag" if target == "DSC-009" else "suggest")


@pytest.mark.parametrize("question", [
    "کلمهٔ «قیاس» را درست نوشته‌ام؟",
    "در قیاس با پارسال فروش بیشتر است. آیا عبارت «در قیاس با» درست است؟",
    "مثل دفعه قبل همه دیر رسیدند، پس جلسه عقب افتاد. آیا این استدلال درست است؟",
    "چون مثل همیشه باران آمد، خیابان خیس شد. آیا این نتیجه درست است؟",
    "گزارش را بیشتر از حد طولانی کردم. گزارش را دوباره بنویسم؟",
    "برای مقایسهٔ دو روش، هر دو بخش مقاله را حذف کنم؟",
    "در مقایسه با نسخه قدیم یک عبارت حذف شده است. این کار مجاز است؟",
    "نوشته مثل گزارش قبلی است، پس کوتاهش می‌کنم. برای درستی نتیجه‌گیری نیم‌فاصله لازم است؟",
])
def test_incidental_comparisons_do_not_override_an_exact_context_example(question):
    env, error = api.call("search_rules", {"query": question, "context_text": "نامه   رسید.", "limit": 1})
    assert not error
    assert env["data"]["results"][0]["match_rationale"] == "context_example"


@pytest.mark.parametrize("query", ["در قیاس با", "در قیاس با دیروز، فروش افت کرده. آیا این جمله درست است؟"])
def test_comparison_phrase_is_not_a_logical_analogy(query):
    env, error = api.call("search_rules", {"query": query, "limit": 1})
    assert not error
    assert env["data"]["results"][0]["id"] == "DSC-006"


@pytest.mark.parametrize("question", [
    "ورود منوط به ارائه کارت است. آیا ارائه کارت ورود را تضمین می‌کند؟",
    "گفته‌اند ثبت‌نام فقط با پرداخت هزینه انجام می‌شود. یعنی هرکس هزینه را پرداخت کند حتماً ثبت‌نام می‌شود؟",
    "فقط کسانی که در آزمون قبول شده‌اند به مصاحبه دعوت می‌شوند. پس هرکس قبول شود دعوت می‌شود؟",
    "تا فرم را پر نکنید درخواست بررسی نمی‌شود. اگر فرم را پر کنم حتماً درخواست بررسی می‌شود؟",
    "بدون امضا پرونده را قبول نمی‌کنند. آیا صرف امضا برای پذیرش پرونده بس است؟",
    "بدون کارت، ورود ممنوع است. آیا داشتن کارت ورود را تضمین می‌کند؟",
    "بدون کارت اجازه ورود نمی‌دهند. اگر کارت داشته باشم، حتماً اجازه ورود می‌دهند؟",
])
@pytest.mark.parametrize("context", ["", "نامه   رسید."])
def test_search_identifies_inference_from_a_prerequisite(question, context):
    env, error = api.call("search_rules", {"query": question, "context_text": context, "limit": 1})
    assert not error
    result = env["data"]["results"][0]
    assert (result["id"], result["action"]) == ("GRM-051", "flag")


@pytest.mark.parametrize("rule_id,question", [
    ("GRM-051", "بدون کارت ورود ممنوع است. آیا ورود فردا هم حتماً ممنوع است؟"),
    ("GRM-051", "بدون رسید پول پس نمی‌دهند. آیا فردا پول را حتماً به بانک ببرم؟"),
    ("GRM-051", "تا فردا هیچ نامه‌ای نمی‌رسد. فردا نامه حتماً می‌رسد؟"),
    ("GRM-051", "بدون مدرک، اجازه ثبت‌نام نمی‌دهند. آیا مدرک را حتماً اصلش را ببرم؟"),
    ("GRM-051", "بدون رسید پول پس نمی‌دهند. آیا کپی رسید به جای اصل آن کافی است؟"),
    ("GRM-051", "بدون معرفی‌نامه پذیرش نمی‌کنند. آیا کپی معرفی‌نامه کافی است؟"),
    ("DSC-009", "خط اول را مثل خط دوم بنویسم یا طول دو جمله فرق داشته باشد؟"),
    ("DSC-009", "نویسنده می‌گوید راه بسته است، پس دیر می‌رسیم. ایراد این دلیل چیست؟"),
    ("DSC-009", "دفتر مثل دیروز خلوت است. راه بسته است، پس دیر می‌رسیم. ایراد این دلیل چیست؟"),
    ("GRM-051", "بدون نشانی منبع ارجاع کامل نمی‌شود. آیا نشانی کتاب را پیش از نام نویسنده بیاورم؟"),
    ("GRM-051", "بدون رسید پول پس نمی‌دهند. آیا حتماً فردا باید به باجه بروم؟"),
    ("GRM-051", "بدون کارت اجازهٔ ورود نمی‌دهند. آیا کارت را حتماً باید به مسئول در نشان بدهم؟"),
])
def test_reasoning_queries_require_both_parts_of_the_cue(rule_id, question):
    env, error = api.call("search_rules", {"query": question, "limit": 5})
    assert not error
    assert not any(
        r["id"] == rule_id and r["match_rationale"] == "normalized"
        for r in env["data"]["results"]
    )


@pytest.mark.parametrize("target,question", [
    ("INT-011", "چند ارجاع برای اعتبار ظاهری مقاله آورده‌اند. حذفشان کنم؟"),
    ("INT-003", "برای این نقل از منبع اصلی استفاده نکردم؛ چطور بگویم با واسطه بوده؟"),
    ("INT-012", "بعد از انتشار دیدیم واحد جدول اشتباه است. اصلاحیهٔ چاپ اول را چگونه بنویسیم؟"),
    ("INT-006", "برای تحویل نسخهٔ نهایی، کدام اصلاح‌ها را باید به سفارش‌دهنده توضیح بدهم؟"),
])
def test_citation_and_publication_rules_are_distinct_from_adjacent_tasks(target, question):
    env, error = api.call("search_rules", {
        "query": question, "context": {"profile_id": "professional"}, "limit": 1,
    })
    assert not error
    assert env["data"]["results"][0]["id"] == target


@pytest.mark.parametrize("target,question", [
    ("INT-013", "ترجمه با ویراست دوم انجام شده و من ویراست سوم را دارم. کدام چاپ متن اصلی را برای مقابله بخواهم؟"),
    ("INT-007", "ترجمه روان است، ولی احتمال می‌دهم یک بند از اصل جا افتاده باشد."),
    ("INT-014", "در متن به پیوست اشاره شده اما آن را همراه فایل نفرستاده‌اند. پیش از تحویل چه چیزی باید بپرسم؟"),
    ("TRM-008", "عنوان جدول و واحد سرستون را کجا بنویسم؟"),
])
def test_intake_rules_stay_distinct_from_translation_review_and_table_format(target, question):
    env, error = api.call("search_rules", {
        "query": question, "context": {"profile_id": "professional"}, "limit": 1,
    })
    assert not error
    assert env["data"]["results"][0]["id"] == target


@pytest.mark.parametrize("target,question", [
    ("INT-015", "در فصل سوم همان نمونه‌های کتاب انگلیسی را به همان ترتیب آورده‌اند ولی اثر را تألیفی معرفی کرده‌اند. چگونه موضوع را با نویسنده مطرح کنم؟"),
    ("INT-015", "اگر دو متن فقط اصطلاحات رایج رشته را مشترک داشته باشند، می‌توان ادعا کرد یکی از دیگری اقتباس شده است؟"),
    ("INT-007", "ترجمه روان است ولی احتمال می‌دهم یک بند از اصل جا افتاده باشد."),
    ("INT-013", "اختلاف ویراست‌های متن مبدأ در مقابله چه اثری دارد؟"),
])
def test_adaptation_provenance_stays_distinct_from_review_of_a_declared_translation(target, question):
    env, error = api.call("search_rules", {
        "query": question, "context": {"profile_id": "academic"}, "limit": 1,
    })
    assert not error
    assert env["data"]["results"][0]["id"] == target


@pytest.mark.parametrize("target,limit,question", [
    ("INT-016", 2, "اگر یک پانوشت هم توضیح مؤلف را دارد و هم توضیح ویراستار را، انتساب هر بخش را چطور روشن کنم؟"),
    ("INT-016", 3, "پانویس ترجمه یک بند بیشتر از اصل دارد. می‌شود آن بند را به نام مترجم زد؟"),
    ("TRM-005", 1, "نشانهٔ پانویسِ مربوط به همهٔ جمله را پیش از علامت پایان بگذارم؟"),
])
def test_footnote_attribution_and_marker_placement_are_discoverable(target, limit, question):
    env, error = api.call("search_rules", {"query": question, "limit": limit})
    assert not error
    result = next(row for row in env["data"]["results"] if row["id"] == target)
    if target == "INT-016":
        assert result["status"] == "draft"


@pytest.mark.parametrize("target,limit,question", [
    ("DSC-012", 2, "تعریف عملیاتی عضو فعال فقط برای گزارش ماست. چگونه این محدوده را در خلاصه روشن کنم؟"),
    ("DSC-012", 2, "نویسنده از دید خودش یک مفهوم را تعریف کرده است. در بازگویی، این تعریف را به چه کسی نسبت بدهم؟"),
    ("DSC-005", 1, "چطور تعریف جامع و مانع بنویسم که نمونه‌های نامربوط را هم شامل نشود؟"),
])
def test_search_distinguishes_definition_scope_from_coverage(target, limit, question):
    env, error = api.call("search_rules", {
        "query": question, "limit": limit, "context": {"profile_id": "academic"},
    })
    assert not error
    result = next(row for row in env["data"]["results"] if row["id"] == target)
    if target == "DSC-012":
        assert result["status"] == "draft"
        assert result["action"] == "flag"


@pytest.mark.parametrize("target,limit,query", [
    ("INT-017", 2, "در متن تعداد ۴۳ نفر آمده و جدول برای همان گروه ۳۴ نفر دارد. پیش از اصلاح کدام ردیف را بررسی کنم؟"),
    ("INT-017", 2, "متن نرخ را با کل نمونه سنجیده اما درصد جدول بر اساس پاسخ‌های معتبر است. چطور اختلاف را گزارش کنم؟"),
    ("TRM-008", 1, "واحد پول را در هر خانهٔ جدول بیاورم یا در سرستون؟"),
    ("INT-014", 1, "محل ارجاع به شکل و جدول معلوم است، ولی فایل پیوست را نفرستاده‌اند. کار را چگونه گزارش کنم؟"),
])
def test_search_distinguishes_table_number_discrepancies_from_layout_and_missing_files(target, limit, query):
    env, error = api.call("search_rules", {"query": query, "limit": limit})
    assert not error
    result = next(row for row in env["data"]["results"] if row["id"] == target)
    if target == "INT-017":
        assert result["status"] == "draft" and result["action"] == "flag"


@pytest.mark.parametrize("query,has_context", [
    ("برای این تحلیل حد نصاب جداگانه‌ای تعیین کردیم. آن را چطور در خلاصه بنویسیم؟", True),
    ("در همین طرح هر دستگاه با دست‌کم دو خاموشی را دستگاه پرخطا در نظر گرفتیم. این را چطور گزارش کنیم؟", True),
    ("در گزارش خودمان به کسی که چهار مراجعه داشته «عضو پیگیر» می‌گوییم. در چکیده چه توضیحی بدهیم؟", True),
    ("In our survey, we chose a threshold for frequent responses. How should we phrase it?", True),
    ("برای این بررسی «حد نصاب» را پنج مورد گذاشتیم. در چکیده چگونه بنویسم؟", True),
    ("در این مطالعه از حد نصاب گذشتیم. چطور نتیجه را در خلاصه بنویسیم؟", False),
    ("برای مطالعهٔ خودمان نقطهٔ برش را چطور تعیین کنیم؟", False),
    ("برای چکیده عبارت «در همین طرح حد نصاب سه مورد تعیین کردیم» را عیناً نقل کنم؟", False),
    ("در گزارش خودمان شرکت‌کنندگان بیشتری از محدودهٔ سنی ۳۰ سال انتخاب شدند. چطور گزارش کنیم؟", False),
    ("In our study, the outcome exceeded the threshold. How should we report this result?", False),
    ("در این طرح تعیین کردیم که آستانهٔ دستگاه تغییر کرده است. چطور یافته را گزارش کنیم؟", False),
])
def test_search_identifies_implicit_local_definitions_without_boosting_threshold_mentions(query, has_context):
    env, error = api.call("search_rules", {"query": query, "limit": 4})
    assert not error
    hits = [(row["id"], row["match_rationale"]) for row in env["data"]["results"]]
    assert (("DSC-012", "definition_scope") in hits) == has_context, hits


@pytest.mark.parametrize("query,expected", [
    ("قاعدهٔ GRM-044 دربارهٔ «تا» چه می‌گوید؟", ["GRM-044"]),
    ("شرح «ort‑۰۰۳» را بدهید.", ["ORT-003"]),
    ("قاعدهٔ \u2066GRM\u200e-\u200f۰۴۴\u2069 چه می‌گوید؟", ["GRM-044"]),
    ("تفاوت INT-002 با GRM-۰۱۴ و دوباره int-002 چیست؟", ["INT-002", "GRM-014"]),
    ("این مورد را با GRM-۹۹۹ بررسی کن.", []),
])
def test_rule_ids_in_questions_take_precedence_over_context(query, expected):
    import json
    from negaresh.server import _chatgpt_call

    env, error = api.call("search_rules", {"query": query, "context_text": "نامه   رسید."})
    assert not error
    assert [(r["id"], r["match_rationale"]) for r in env["data"]["results"]] == [
        (rid, "rule_id") for rid in expected
    ]
    reply = _chatgpt_call("search", {"query": query})
    assert [r["id"] for r in json.loads(reply.content[0].text)["results"]] == expected


def test_embedded_ids_respect_category_and_limit_and_accept_typographic_hyphens():
    env, _ = api.call("search_rules", {
        "query": "تفاوت PUN-012 با GRM‐۰۲۸ و GRM–۰۲۹ چیست؟",
        "category": "grammar", "limit": 1,
    })
    assert [r["id"] for r in env["data"]["results"]] == ["GRM-028"]
    rule, error = api.call("get_rule", {"rule_id": "grm‐۰۲۸"})
    assert not error and rule["data"]["rule"]["id"] == "GRM-028"


@pytest.mark.parametrize("code", ["pre-GRM-044-A", "pre-\u2066GRM-044\u2069-A"])
def test_product_code_components_do_not_become_rule_citations(code):
    env, error = api.call("search_rules", {
        "query": f"کد دستگاه {code} و فاصلهٔ اضافه",
    })
    assert not error and env["data"]["results"]
    assert all(r["match_rationale"] != "rule_id" for r in env["data"]["results"])


@pytest.mark.parametrize("rule_id", ["\u2066GRM-۰۴۴\u2069", "GRM\u200e-\u200f۰۴۴"])
def test_get_rule_accepts_copied_direction_controls(rule_id):
    env, error = api.call("get_rule", {"rule_id": rule_id})
    assert not error
    assert env["data"]["rule"]["id"] == "GRM-044"


@pytest.mark.parametrize("query,expected", [
    ("«،»", "PUN-002"),
    ('";"', "PUN-005"),
    ("«»", "PUN-007"),
    ("(؟)", "PUN-008"),
    ("...", "PUN-014"),
    ("\u200c", "ORT-001"),
    ("«\u200d»", "PUN-012"),
    ("\u200e", "PUN-012"),
    ("\u00a0", "PUN-012"),
    ("\u202f", "PUN-012"),
    ("«؛» را کجا بگذارم؟", "PUN-005"),
    ('در متن فارسی "؟" را چطور بگذارم؟', "PUN-008"),
    ("نشانهٔ `\u200c` برای چیست؟", "ORT-001"),
    ("این نشانه “\u202f” چه کاربردی دارد؟", "PUN-012"),
    ("فاصلهٔ « ... » با کلمهٔ قبلی چقدر باشد؟", "PUN-014"),
])
def test_symbol_lookup_on_both_search_interfaces(query, expected):
    import json
    from negaresh.server import _chatgpt_call

    env, error = api.call("search_rules", {"query": query, "limit": 1})
    assert not error
    first = env["data"]["results"][0]
    assert (first["id"], first["match_rationale"]) == (expected, "alias")

    reply = _chatgpt_call("search", {"query": query})
    assert not reply.is_error
    assert json.loads(reply.content[0].text)["results"][0]["id"] == expected


def test_two_quoted_symbols_take_precedence_over_context_and_question_punctuation():
    env, error = api.call("search_rules", {
        "query": "فرق «،» و «؛» چیست؟", "context_text": "نامه   رسید.", "limit": 2,
    })
    assert not error
    assert {(r["id"], r["match_rationale"]) for r in env["data"]["results"]} == {
        ("PUN-002", "alias"), ("PUN-005", "alias"),
    }


def test_punctuation_inside_a_quoted_sentence_is_not_a_symbol_lookup():
    env, error = api.call("search_rules", {"query": "آیا «او آمد؛ بعد رفت.» جملهٔ مرکب است؟", "limit": 8})
    assert not error
    assert all(r["match_rationale"] != "alias" for r in env["data"]["results"])


@pytest.mark.parametrize("query,variant,listed,source", [
    ("املای درست اختاپوث چیست؟", "اختاپوث", "اختاپوس", "samiee-1386"),
    ("«انقوزه» یا «انغوزه»؟", "انقوزه", "انغوزه", "samiee-1386"),
    ("غلتیدن", "غلطیدن", "غلتیدن", "dastur-khat-1401"),
    ("در املای «غلطيدن» تردید دارم.", "غلطیدن", "غلتیدن", "dastur-khat-1401"),
])
def test_spelling_search_uses_both_directions_of_source_tables(query, variant, listed, source):
    env, error = api.call("search_rules", {"query": query, "context_text": "نامه   رسید.", "limit": 1})
    assert not error
    result = env["data"]["results"][0]
    assert (result["id"], result["match_rationale"]) == ("ORT-042", "spelling_variant")
    assert result["spelling_entries"] == [{"variant": variant, "listed_forms": [listed], "source": source}]


def test_spelling_search_keeps_accepted_uses_and_source_disagreements():
    accepted, _ = api.call("search_rules", {"query": "توالش", "limit": 1})
    result = accepted["data"]["results"][0]
    assert result["id"] == "ORT-045"
    assert "پذیرفته" in result["spelling_entries"][0]["accepted_use"]
    for query in ("تاس‌کباب", "املای درست «طاس‌كباب» چیست؟"):
        disagreement, _ = api.call("search_rules", {"query": query, "limit": 1})
        result = disagreement["data"]["results"][0]
        assert result["id"] == "ORT-042"
        assert result["spelling_entries"][0]["listed_forms"] == ["طاس‌کباب"]
        assert "سمیعی" in result["spelling_entries"][0]["source_note"]


@pytest.mark.parametrize("variant,listed,page", [("تارم", "طارم", "۲۲۸"), ("تاس", "طاس", "۲۲۲")])
def test_source_disagreements_are_discoverable_without_a_replacement(variant, listed, page):
    for form in (variant, listed):
        env, error = api.call("search_rules", {"query": form, "limit": 1})
        assert not error
        result = env["data"]["results"][0]
        assert result["id"] == "ORT-042"
        entry = result["spelling_entries"][0]
        assert entry["variant"] == variant and entry["listed_forms"] == [listed]
        assert f"ص {page}" in entry["source_note"]
    checked, error = api.call("check_mechanics", {"text": f"در متن «{variant}» نوشته‌اند."})
    assert not error
    advice = [f for f in checked["data"]["findings"] if f["check"] == "M14"]
    assert len(advice) == 1 and advice[0]["text"] == variant
    assert advice[0]["action"] == "flag" and advice[0]["candidate_patch"] is None


@pytest.mark.parametrize("query,rule,variant,listed,note", [
    ("در نام این جانور «اختاپوث» یا «اختاپوس» را بنویسیم؟", "ORT-042", "اختاپوث", "اختاپوس", None),
    ("در این فصل غلطیدن یا غلتیدن را به کار ببرم؟", "ORT-042", "غلطیدن", "غلتیدن", None),
    ("کدام‌یک درست است، «طارم» يا «تارم»؟", "ORT-042", "تارم", "طارم", "source_note"),
    ("برای این نام کدام درست است، “طوالش” یا “توالش”؟", "ORT-045", "توالش", "طوالش", "accepted_use"),
    ("در متن پزشکی شرائین یا شرايين بنویسم؟", "ORT-042", "شرائین", "شرایین", None),
])
def test_spelling_search_resolves_two_listed_forms_in_a_question(query, rule, variant, listed, note):
    env, error = api.call("search_rules", {"query": query, "limit": 1})
    assert not error
    result = env["data"]["results"][0]
    assert (result["id"], result["match_rationale"]) == (rule, "spelling_variant")
    entry, = result["spelling_entries"]
    assert entry["variant"] == variant and entry["listed_forms"] == [listed]
    if note:
        assert entry[note]


@pytest.mark.parametrize("query", [
    "فرق معنایی «اختاپوث» با ماهی چیست؟",
    "در عبارت «تاس» یا «طاس» به چه معنی آمده است؟",
    "در چاپ قدیم «انغوزه» یا «انقوزه» آمده است؟",
    "در این جمله «تاس» یا «غلتیدن» را بنویسم؟",
    "اگر «انغوزه» یا «انغوزه» را بنویسیم چه می‌شود؟",
    "برای این خوراک «اذوقه» یا «ازوقه» بنویسم؟",
    "گوینده گفت «کدام درست است» و بعد گفت «تارم» یا «طارم».",
])
def test_prose_about_a_listed_word_does_not_raise_spelling_guidance_without_a_spelling_question(query):
    env, error = api.call("search_rules", {"query": query, "limit": 8})
    assert not error
    assert all("spelling_entries" not in r for r in env["data"]["results"])


@pytest.mark.parametrize("target,question", [
    ("TRM-012", "سطح عنوان‌های فصل و زیرعنوان را چگونه مشخص کنم تا با تغییر قلم به هم نریزند؟"),
    ("TRM-013", "در نمایشگر فایل شمارهٔ ۴۰ را می‌بینم ولی روی خود صفحه ۳۲ چاپ شده است، در ارجاع درونی کدام شماره را بیاورم؟"),
    ("TRM-009", "مدخل نمایه برای دو نام از یک نفر را چگونه مرتب کنم؟"),
    ("TRM-003", "نام نویسنده در جمله آمده است؛ آیا در ارجاع درون‌متنی نام را تکرار کنم؟"),
])
def test_production_rules_distinguish_heading_structure_and_page_verification(target, question):
    env, error = api.call("search_rules", {"query": question, "context": {"profile_id": "professional"}, "limit": 1})
    assert not error
    assert env["data"]["results"][0]["id"] == target


@pytest.mark.parametrize("target,depth,question", [
    ("TRM-014", 1, "ارجاع احمدی ۱۳۹۸ در متن هست، اما در فهرست دو منبع با همین نام و سال داریم. نسخهٔ درست را چطور مشخص کنم؟"),
    ("TRM-014", 2, "برای ارجاعی که در فهرست منابع مدخل ندارد چه کنم؟"),
    ("TRM-014", 2, "در مقاله سال نقل‌شده ۱۴۰۱ است ولی در کتاب‌شناسی ۱۴۰۲ آمده است. کدام را درج کنم؟"),
    ("TRM-003", 1, "نام نویسنده در جمله آمده است؛ آیا در ارجاع درون‌متنی نام را تکرار کنم؟"),
    ("TRM-004", 1, "فهرست کتاب‌شناسی را بر اساس نام خانوادگی بچینم یا نام کتاب؟"),
    ("INT-011", 1, "هر ارجاع باید چه نقشی در نوشته داشته باشد؟"),
])
def test_reference_matching_stays_distinct_from_citation_format_and_bibliography_order(target, depth, question):
    env, error = api.call("search_rules", {"query": question, "context": {"profile_id": "academic"}, "limit": depth})
    assert not error
    assert target in [r["id"] for r in env["data"]["results"]]


@pytest.mark.parametrize("question", [
    "در چکیده به رحیمی ۱۴۰۲ استناد شده، ولی این اثر در فهرست مآخذ نیست. چه چیزی را از نویسنده بپرسم؟",
    "تاریخ نشر در نشانیِ متن ۱۳۷۸ و در فهرست منابع برای همین اثر ۱۳۸۰ است. چطور آن را بررسی کنم؟",
    "در منابع دو مقاله از یک پژوهشگر در یک سال دیده می‌شود؛ ارجاع به کدام مقاله است؟",
    "An in-text citation uses a different year than the bibliography entry.",
])
def test_search_prioritizes_reference_mismatches_over_bibliography_format(question):
    env, error = api.call("search_rules", {
        "query": question, "context_text": "نامه   رسید.", "context": {"profile_id": "academic"}, "limit": 1,
    })
    assert not error
    result = env["data"]["results"][0]
    assert (result["id"], result["match_rationale"]) == ("TRM-014", "reference_mismatch")


@pytest.mark.parametrize("query", [
    "در شرح نتایج ۲۱٪ و در جدول ۱۲٪ آمده، کدام را نگه دارم؟",
    "تعداد بیماران در جدول با خلاصه مقاله نمی‌خواند.",
    "در متن ۳۴ نفر و در جدول ۲ برای همین گروه ۴۳ نفر آمده است.",
    "The abstract says 37 patients but Table 2 says 35. Which is right?",
])
def test_table_discrepancy_outranks_unrelated_context(query):
    env, error = api.call("search_rules", {"query": query, "context_text": "نامه   رسید.", "limit": 1})
    assert not error
    result = env["data"]["results"][0]
    assert (result["id"], result["match_rationale"], result["action"]) == ("INT-017", "table_mismatch", "flag")


@pytest.mark.parametrize("query", [
    "در متن ۲۱٫۰٪ و در جدول 21% نوشته‌ام. علامت درصد را چگونه بنویسم؟",
    "در جدول ۲ تعداد ۳۵ نفر آمده و در متن ۱۲٪ نوشته شده است.",
    "در جدول ۲ برای دو گروه ۱۰ نفر و ۲۰ نفر داریم. در متن اعداد را با رقم بیاورم؟",
    "The abstract says 37 patients but Table 2 reports 35 percent.",
    "The text reports 10 percent and Table 10 shows 10.00%.",
    "تفاوت قلم جدول با متن چقدر باشد؟",
    "تعداد سطرهای جدول با تعداد سطرهای متن متفاوت است. فونت را عوض کنم؟",
    "تعداد کلمات در چکیده و جدول متفاوت است. محدودیت واژه‌ها چیست؟",
    "در متن ۱۰ نفر و در جدول ۲۰ نفر داریم. اعداد را فارسی بنویسم یا لاتین؟",
])
def test_table_formatting_does_not_trigger_numeric_disagreement(query):
    env, error = api.call("search_rules", {"query": query, "limit": 5})
    assert not error
    assert all(r["match_rationale"] != "table_mismatch" for r in env["data"]["results"])


@pytest.mark.parametrize("target,query", [
    ("GRM-052", "بعد از «اگر» همیشه مضارع التزامی لازم است؟"),
    ("GRM-052", "در «اگر فردا خبری شد» چرا برای آینده ماضی ساده آورده‌اند؟"),
    ("GRM-052", "فرق «اگر رسیده باشد» با «اگر رسیده بود» چیست؟"),
    ("GRM-053", "در جملهٔ «مترجمی می‌خواستیم که متن را تحویل بدهد» چرا فعل دوم گذشته نیست؟"),
    ("GRM-053", "«دنبال کسی بودم که گزارش را بنویسد» با «دنبال کسی بودم که گزارش را نوشته بود» چه تفاوتی دارد؟"),
    ("STY-023", "می‌شود برای پرهیز از تکرار به جای «صرفه‌جو» بنویسم «خسیس»؟"),
    ("STY-023", "فرق «پیگیری» و «سماجت» در لحن چیست؟"),
    ("STY-023", "دو کلمه هم‌معنی‌اند ولی یکی بار منفی دارد. در ویرایش چه کنم؟"),
])
def test_draft_guidance_for_mood_and_connotation_stays_advisory(target, query):
    env, error = api.call("search_rules", {"query": query, "limit": 1})
    assert not error
    result = env["data"]["results"][0]
    assert (result["id"], result["status"], result["action"]) == (target, "draft", "flag")
    assert result["severity"] == "advisory" and result["citations"]


@pytest.mark.parametrize("target,query", [
    ("GRM-015", "در جمله شرطی خلاف واقع ماضی بعید درست است؟"),
    ("GRM-015", "برای شرط محال در گذشته چه زمانی بیاورم؟"),
    ("GRM-015", "کاش دیروز به مهمانی بروم درست است؟"),
    ("USG-028", "در نقل قول «گفت» را با «ادعا کرد» عوض کنم؟"),
    ("PUN-002", "پس از «اگر» ویرگول می‌گذاریم؟"),
    ("PUN-002", "پیش از «که» باید ویرگول بگذارم؟"),
    ("PUN-002", "بعد از منادا کاما می‌آید؟"),
    ("PUN-001", "قبل از ویرگول فاصله لازم است؟"),
    ("PUN-005", "بعد از جمله نقطه‌ویرگول لازم است؟"),
])
def test_condition_and_synonym_rules_leave_adjacent_topics_discoverable(target, query):
    env, error = api.call("search_rules", {"query": query, "limit": 1})
    assert not error
    assert env["data"]["results"][0]["id"] == target


@pytest.mark.parametrize("target,query", [
    ("INT-018", "فرق نباید و لازم نیست چیست؟"),
    ("INT-018", "«الزامی نیست» را می‌شود به «ممنوع است» تغییر داد؟"),
    ("INT-018", "در دستورالعمل «بهتر است» را «باید» بنویسم؟"),
    ("DSC-013", "از درستی هر دو مقدمه می‌شود نتیجه گرفت که نتیجه هم درست است؟"),
    ("DSC-013", "اگر مقدمات درست باشند ممکن است نتیجه غلط باشد؟"),
    ("DSC-013", "Is the conclusion valid if the premises are true?"),
])
@pytest.mark.parametrize("context", ["", "نامه   رسید."])
def test_obligation_and_inference_preserve_evidence_class(target, query, context):
    env, error = api.call("search_rules", {"query": query, "context_text": context, "limit": 1})
    assert not error
    result = env["data"]["results"][0]
    assert (result["id"], result["action"], result["status"]) == (target, "flag", "draft")
    if target == "INT-018":
        assert result["evidence_class"] == "editorial_synthesis" and not result["citations"]
    else:
        assert result["evidence_class"] == "sourced"
        assert any("samiee-1386" in c and "۱۰۳" in c for c in result["citations"])


@pytest.mark.parametrize("query", [
    "چطور در مقدمهٔ مقاله به نتیجهٔ درست پژوهش اشاره کنم؟",
    "بهتر است چه بنویسم؟ آیا باید نام منبع را بیاورم؟",
    "آیا باید «لازم نیست» را در گیومه بنویسم؟",
    "«نباید» و «لازم نیست» را با چه وجهی بنویسم؟",
    "فرق «باید» با «نباید» در جای نون نفی چیست؟",
    "آیا «اختیاری» را باید با یای فارسی بنویسم؟",
])
def test_incidental_modal_words_and_article_introductions_leave_context_in_control(query):
    env, error = api.call("search_rules", {"query": query, "context_text": "نامه   رسید.", "limit": 1})
    assert not error
    assert env["data"]["results"][0]["id"] == "PUN-012"


@pytest.mark.parametrize("target,query", [
    ("GRM-037", "«باید تا حالا رسیده باشد» یعنی موظف است برسد؟"),
    ("GRM-017", "آیا بعد از «نباید» فعل التزامی می‌آید؟"),
    ("STY-010", "در نگارش راهنمای کاربر هر گام را چطور بنویسم؟"),
    ("DSC-009", "آیا شباهت دو گروه برای نتیجه‌گیری کافی است؟"),
    ("DSC-013", "برخی اعضای انجمن مترجم و برخی ویراستارند. آیا حتماً کسی هر دو کار را انجام می‌دهد؟"),
    ("INT-018", "استفاده از فرم اختیاری است. می‌توان نوشت از فرم استفاده نکنید؟"),
])
def test_distinguish_grammar_and_instructions_from_logical_force(target, query):
    env, error = api.call("search_rules", {"query": query, "limit": 1})
    assert not error
    assert env["data"]["results"][0]["id"] == target


@pytest.mark.parametrize("query,expected", [
    ("برای نویسنده علت تغییر بند آخر را چطور توضیح بدهم؟", "INT-006"),
    ("دلیل ویرایش جملهٔ نتیجه‌گیری را چطور مستند کنم؟", "INT-006"),
    ("علت تغییر فعل‌ها را به ویراستار چطور نشان بدهم؟", "INT-006"),
    ("علت تغییر دمای آب را در گزارش چطور توضیح بدهم؟", "PUN-012"),
])
def test_edit_reporting_distinguishes_text_changes_from_changes_in_the_subject(query, expected):
    env, error = api.call("search_rules", {"query": query, "context_text": "نامه   رسید.", "limit": 1})
    assert not error
    assert env["data"]["results"][0]["id"] == expected


@pytest.mark.parametrize("target,query", [
    ("INT-019", "آیا «مشخص نیست طرح تصویب شده باشد» را می‌شود «طرح تصویب نشده است» نوشت؟"),
    ("INT-019", "«معلوم نیست جلسه برگزار شده باشد» یعنی «جلسه برگزار نشده است»؟"),
    ("INT-019", "آیا «همه نیامدند» با «هیچ‌کس نیامد» یک معنا دارد؟"),
    ("TRM-015", "اگر سه شعبه روی هم دوازده گزارش فرستادند، می‌شود نوشت هر شعبه چهار گزارش فرستاد؟"),
    ("TRM-015", "در «هر دانش‌آموز دو برگه دریافت می‌کند» حذف هر چه اثری دارد؟"),
    ("TRM-015", "در «برای هر نفر دو نسخه» اگر «هر» را برداریم چه تغییری می‌کند؟"),
    ("TRM-015", "هرکدام از سه شعبه دو گزارش دارند، جمع کل چند تاست؟"),
    ("DSC-014", "ملاک تقسیم‌بندی را چطور با هدف گزارش بسنجیم؟"),
    ("DSC-014", "وقتی معیار طبقه‌بندی با نیاز خواننده ارتباط ندارد چه کنم؟"),
])
@pytest.mark.parametrize("context", ["", "نامه   رسید."])
def test_scope_and_classification_drafts_remain_advisory(target, query, context):
    env, error = api.call("search_rules", {"query": query, "context_text": context, "limit": 1})
    assert not error
    result = env["data"]["results"][0]
    assert (result["id"], result["action"], result["severity"], result["status"]) == (
        target, "flag", "advisory", "draft"
    )
    if target == "INT-019":
        assert result["evidence_class"] == "editorial_synthesis" and not result["citations"]
    else:
        source, pages = {"TRM-015": ("anvari-givi-2", "۱۸۹–۱۹۰"), "DSC-014": ("samiee-1386", "۱۱۵")}[target]
        assert result["evidence_class"] == "sourced"
        assert any(source in c and pages in c for c in result["citations"])


@pytest.mark.parametrize("target,query", [
    ("GRM-022", "اگر «فقط» را قبل از تعداد افراد بگذارم معنی جمله عوض می‌شود؟"),
    ("GRM-022", "فقط ده نفر شماره‌شان را نوشتند یا ده نفر فقط شماره‌شان را نوشتند؟"),
    ("GRM-005", "«برخی» به فعل مفرد نیاز دارد یا جمع؟"),
    ("GRM-050", "در «هیچ به اصفهان رفته‌ای؟» باید فعل را منفی کرد؟"),
    ("GRM-050", "در پرسش با «هرگز» باید فعل منفی باشد؟"),
    ("GRM-012", "در جملهٔ «همه نیامدند» نون نفی کجا می‌آید؟"),
    ("GRM-043", "در پرسش منفی بله یعنی قبول یا رد؟"),
    ("ORT-013", "دو بسته هر کدام پنج جلد کتاب دارند، «هرکدام» را چطور بنویسم؟"),
    ("ORT-013", "«هیچ‌کس» نیم‌فاصله دارد؟"),
    ("PUN-002", "در «فقط ده نفر آمدند یا ده نفر فقط ثبت‌نام کردند» ویرگول لازم است؟"),
    ("DSC-005", "در تقسیم‌بندی موضوع چگونه از خلط ملاک‌ها جلوگیری کنیم؟"),
    ("DSC-005", "دسته‌بندی متن به بندها چگونه باشد؟"),
    ("DSC-005", "در تقسیم‌بندی یک بار بر اساس محل و بار دیگر بر اساس زمان گروه ساخته‌ام؛ اشکال چیست؟"),
    ("TRM-011", "شرکت‌کنندگان دوبه‌دو وارد شدند. کل افراد چند نفر بوده‌اند؟"),
])
def test_scope_words_do_not_hide_more_specific_questions(target, query):
    env, error = api.call("search_rules", {"query": query, "limit": 1})
    assert not error
    assert env["data"]["results"][0]["id"] == target


@pytest.mark.parametrize("query", [
    "برای هر نفر دو فرم داریم. در مجموع چند پرونده ثبت شده است؟",
    "«همه» را درست نوشته‌ام؟ «هیچ» یعنی چه؟",
    "معلوم نیست. می‌شود نوشت «طرح تصویب نشده است»؟",
    "در «هر کلاس در مجموع دو نماینده دارد» باید نیم‌فاصله بگذارم؟",
    "«هیچ‌کس» در پرسش با فعل منفی نیم‌فاصله دارد؟",
])
def test_scope_cues_cannot_override_context_across_questions_or_for_spelling(query):
    env, error = api.call("search_rules", {"query": query, "context_text": "نامه   رسید.", "limit": 1})
    assert not error
    assert env["data"]["results"][0]["id"] == "PUN-012"


def test_multiple_publication_years_alone_do_not_imply_a_citation_mismatch():
    question = "دو مدخل در کتاب‌شناسی سال ۱۳۸۰ و ۱۳۹۰ دارند. ترتیب مدخل‌ها به چه صورت است؟"
    env, error = api.call("search_rules", {"query": question, "limit": 1})
    assert not error
    assert env["data"]["results"][0]["id"] == "TRM-004"
