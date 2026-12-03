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


@pytest.mark.parametrize("questions,first,five", [
    ([("professional", rid, q) for rid, q in REVIEW_QUESTIONS], 9, 10),
    ([("professional", rid, q) for rid, q in ADDITIONAL_QUESTIONS], 4, 5),
    (REGISTER_QUESTIONS, 10, 15),
    (PARAPHRASE_QUESTIONS, 13, 16),
    (COUNTER_AND_EXCEPTION_QUESTIONS, 6, 7),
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
