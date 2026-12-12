"""Precision and recall of the mechanical checks on realistic sentences.

The safety property: on correct text the checker may raise flags, but it must
never offer an automatic patch. Cases come from the red-team run of 2026-11-17.
"""

import pytest

from negaresh import api

Z = "‌"

CORRECT = [
    f"در این پژوهش، داده{Z}ها با روش مطالعهٔ میدانی گردآوری شد.",
    f"نتایج نشان می{Z}دهد که میزان خطا کاهش یافته است.",
    "طایر قدسی در شعر حافظ نماد روح است.",
    f"مطالعه{Z}ای که در سال ۱۴۰۱ انجام شد، دو گروه را مقایسه کرد.",
    f"میانگین سنی شرکت{Z}کنندگان ۳۴٫۵ سال بود (انحراف معیار: ۲٫۱).",
    "وزیر امور خارجه روز دوشنبه به مسکو سفر کرد.",
    f"رئیس{Z}جمهور گفت: «ما به مذاکره ادامه می{Z}دهیم.»",
    f"بند (الف) تبصرهٔ ۲ این ماده اجرا می{Z}شود.",
    "۱) خواهان\n۲) خوانده\n۳) وکیل",
    "برای نصب، دستور `pip install negaresh` را اجرا کنید.",
    "فایل‌های با پسوند .py را در پوشهٔ src بگذارید.",
    "نشانی سایت https://example.com/fa?q=سلام&x=1 است.",
    "با ما از راه info@example.ir در تماس باشید.",
    "فناوری .NET را مایکروسافت ساخته است.",
    "مقدار p برابر .05 بود.",
    "در فایل config.yaml مقدار timeout: 30 را تنظیم کنید.",
    "دستور زیر را اجرا کنید:\n    python -m negaresh  --help\n",
    "کتاب «The Old Man and the Sea» اثر همینگوی است.",
    f"بشنو این نی چون شکایت می{Z}کند    از جدایی{Z}ها حکایت می{Z}کند",
    "ساقیا برخیز و درده جام را\nخاک بر سر کن غم ایام را",
    "بیا اینجا ها! نگفتم بهت؟",
    "ها ها ها، چه بامزه!",
    "قال رسول الله: «إنما الأعمال بالنيات».",
    "آیهٔ ﴿إِنَّا لِلَّهِ وَإِنَّا إِلَيْهِ رَاجِعُونَ﴾ را خواند.",
    "قیمت این کالا ۵۰۰۰ ﷼ است.",
    "پیامبر ﷺ فرمود.",
    "سطر اول  \nسطر دوم",
    "لباسم تر شد.",
    "ساعت ۱۰:۳۰ جلسه آغاز شد.",
    "منبع: [۱] و [۲].",
    f"دکتر میرزایی میزبان این نشست بود و میدانی برای گفت{Z}وگو فراهم کرد.",
    "Persian ZWNJ in Hindi: क्‌ष",
    "هوش مصنوعی :)",
]

# (text, check that must fire)
ERRORS = [
    ("او هر روز به مدرسه می رود.", "M08"),
    ("ما نمی دانیم.", "M08"),
    ("این کار را میکنم.", "M08"),
    ("نمی توان این را پذیرفت.", "M08"),
    ("این موضوع مهم می باشد.", "M08"),
    ("صدایش را می شنود.", "M08"),
    ("او برمی گردد.", "M08"),
    ("کتاب ها را خواندم.", "M08"),
    ("بزرگ ترین شهر.", "M08"),
    ("علي به كتابخانه رفت.", "M01"),
    ("موسى آمد.", "M01"),
    ("سلام ،خوبی؟", "M04"),
    ("سلام،خوبی؟", "M04"),
    ("فارسی ,انگلیسی", "M05"),
    ("پایان .", "M04"),
    ("گفت « سلام » و رفت.", "M13"),
    ("«سلام", "M13"),
    ('او گفت "سلام".', "M09"),
    ("قیمت ٥٠ تومان است.", "M03"),
    ("سال 1402 و ۱۴۰۳", "M03"),
    ("ســلام", "M10"),
    ("سلام‏ دنیا", "M11"),
    (f"کتاب{Z}{Z}ها", "M07"),
    ("این اطاق بزرگ است.", "M14"),
    ("ﻻ", "M02"),
]


def _check(text, profile="academic"):
    env, err = api.call("check_mechanics", {"text": text, "context": {"profile_id": profile}})
    assert not err
    return env["data"]


@pytest.mark.parametrize("text", CORRECT)
def test_no_automatic_patch_on_correct_text(text):
    for profile in ("academic", "general_nonfiction", "literary", "conversational"):
        patches = [f for f in _check(text, profile)["findings"] if f["action"] == "patch"]
        assert not patches, (profile, [(f["check"], f["text"], f["candidate_patch"]) for f in patches])


@pytest.mark.parametrize("text,check", ERRORS)
def test_common_error_is_found(text, check):
    assert check in {f["check"] for f in _check(text)["findings"]}


def test_arabic_quotation_is_flag_only():
    data = _check("قال رسول الله: «إنما الأعمال بالنيات».", "literary")
    assert data["findings"] and all(f["action"] == "flag" for f in data["findings"])


def test_auto_patch_set_validates_cleanly():
    text = "سلام  .  این متن ، با كتاب و علي نوشته شد ;آری"
    data = _check(text)
    assert data["auto_patch_set"]
    env, err = api.call("validate_patches", {"text_revision": data["text_revision"], "patches": data["auto_patch_set"]})
    assert not err and env["data"]["valid"], env["data"]["issues"]
    assert not env["data"]["warnings"]


def test_patch_touching_protected_span_is_rejected():
    text = "نشانی http://x.ir/a b"
    data = _check(text)
    url_end = text.index(" b")
    for patch in ({"start": url_end, "end": url_end, "before": "", "after": "Q"},
                  {"start": url_end, "end": url_end + 1, "before": " ", "after": ""}):
        env, _ = api.call("validate_patches", {"text_revision": data["text_revision"],
                                               "patches": [{"patch_id": "x", **patch}]})
        assert not env["data"]["valid"]


def test_insertion_at_end_of_replacement_is_rejected():
    text = "کتاب ها"
    data = _check(text)
    env, _ = api.call("validate_patches", {"text_revision": data["text_revision"], "patches": [
        {"patch_id": "a", "start": 4, "end": 5, "before": " ", "after": Z},
        {"patch_id": "b", "start": 5, "end": 5, "before": "", "after": "X"},
    ]})
    assert not env["data"]["valid"]


def test_long_finding_text_is_shortened():
    data = _check("الف" + Z * 500 + "ب")
    assert all(len(f["text"]) <= 160 for f in data["findings"])


SAMIEE_CONVENTIONS = [
    "این را گفت . . . و رفت.",
    "چه گفت... ؟",
    "نشانه‌های «، ؟!» را ببینید.",
    "(Lyons 1977, p. 45) را ببینید؛ نیز ۱۲ مورد دیگر.",
    'در کتاب "Persian Grammar" آمده است.',
]


@pytest.mark.parametrize("text", SAMIEE_CONVENTIONS)
def test_samiee_conventions_are_not_patched_or_flagged_as_digits(text):
    data = _check(text)
    assert not [f for f in data["findings"] if f["action"] == "patch"]
    assert not [f for f in data["findings"] if f["check"] in ("M03", "M09")]


# M15 (usage phrases): flags only, and not on ordinary senses of the same words
M15_SILENT = [
    "جهت ثابتی نداشت.",
    "نظرات داوران را خواندیم.",
    "این نمودار نشانگر روند افزایش است.",
    "درمان طولانی‌مدت لازم بود.",
    "این دارو غیر قابل استفاده است.",
    "آن نمونه را به آزمایشگاه فرستادیم.",
    "راننده مسافران را پیاده کرد.",
    "او می‌رود که نان بخرد.",
    "او به نظر بیمار می‌نماید.",
    "این خانه از نعمت آب برخوردار است.",
    "او را به عنوان رئیس برگزیدند.",
    "خبرها را از رادیو دنبال کردم.",
    "او سال‌ها برای فرزندانش رنج می‌برد.",
]
M15_FIRES = [
    ("این مقاله توسط او نوشته شد.", "GRM-014"),
    ("این موضوع مورد بررسی قرار گرفت.", "USG-021"),
    ("در رابطه با این موضوع سخن گفت.", "USG-009"),
    ("این ادعا غیر قابل انکار است.", None),
    ("این ادعا غیرقابل انکار است.", None),
    ("این شهر از آلودگی برخوردار است.", "USG-018"),
    ("جهت اطلاع شما نوشتم.", "USG-009"),
    ("طرح را پیاده کردند.", "USG-016"),
    ("گروه به چکاد رسید.", "STY-012"),
]


@pytest.mark.parametrize("text", M15_SILENT)
def test_m15_silent_on_ordinary_words(text):
    assert not [f for f in _check(text)["findings"] if f["check"] == "M15"]


@pytest.mark.parametrize("text,rule", M15_FIRES)
def test_m15_flags_phrase(text, rule):
    hits = [f for f in _check(text)["findings"] if f["check"] == "M15"]
    assert hits and all(f["action"] == "flag" for f in hits)
    if rule:
        assert any(rule in f["rule_ids"] for f in hits)


def test_m15_off_in_literary_profile():
    assert not [f for f in _check("این مقاله توسط او نوشته شد.", "literary")["findings"] if f["check"] == "M15"]


# M16 (sentence shapes of translated or machine Persian): flags only, silent on natural prose
M16_FIRES = [
    ("نتایج حاصل از تحلیل داده‌ها نشان داد که اضطراب کاهش یافت. یافته‌ها حاکی از آن بود که سن مؤثر است.", "STY-020"),
    ("لازم به ذکر است که جلسه لغو شد.", "STY-020"),
    ("این روش مورد بررسی دقیق قرار گرفت.", "STY-004"),
    ("جلسه روز دوشنبه برگزار گردید.", "STY-004"),
    ("قیمت‌ها در حال افزایش است.", "GRM-016"),
    ("او را به عنوان مدیر کل برگزیدند.", "USG-024"),
    ("فروش به طور قابل توجهی افزایش یافت.", "USG-024"),
    ("سن نقش مهمی در این زمینه ایفا می‌کند.", "USG-023"),
    ("این ابزار کمک می‌کند تا وقت کمتری صرف شود.", "USG-023"),
    ("این اعتبار کمک می‌کند تا ۵ دانش‌آموز ثبت‌نام کنند.", "USG-023"),
    ("این ابزار کمک می‌کند تا صبحانه را زودتر آماده کنید.", "USG-023"),
    ("سعی می‌کند تا متن را بهتر کند.", "USG-023"),
    ("من کمک می‌کنم تا این کار را انجام دهید.", "USG-023"),
    ("همچنین داده‌ها گردآوری شد. علاوه بر این، پرسش‌نامه پر شد.", "GRM-029"),
    ("نکتهٔ مهم این است که بودجه کم است.", "STY-020"),
    ("قیمت‌ها در حالِ افزایش است.", "GRM-016"),
    ("بررسی‌های لازم صورت گرفت.", "STY-004"),
    ("شرکت قصد دارد تا خدمات تازه‌ای ارائه کند.", "USG-023"),
    ("در این راستا، کارگاهی برگزار شد.", "GRM-029"),
    ("او را به عنوان بهترین بازیکن سال معرفی کردند.", "USG-024"),
    ("گروه در حال بررسی نتایج است.", "GRM-016"),
    ("پژوهشگران این روش را به عنوان روشی ناکارآمد در نظر گرفتند.", "USG-024"),
    ("این ابزار در حال تبدیل شدن به بخشی از کار روزانه است.", "GRM-016"),
    ("در دنیای امروز، آموزش اهمیت زیادی دارد.", "STY-020"),
]
M16_SILENT = [
    "پس از مداخله، میانگین نمرهٔ اضطراب کاهش یافت؛ این کاهش در زنان شدیدتر بود.",
    "در حال حاضر مدیر بخش است.",
    "در حالی که باران می‌بارید، به خانه رسیدیم.",
    "او به خانه برگردد بهتر است.",
    "داده‌ها گردآوری شد. پرسش‌نامه را هم شرکت‌کنندگان پر کردند. همچنین مصاحبه‌ای انجام شد.",
    "فردا جلسه برگزار می‌شود و نتیجه را خواهیم دید.",
    "مشکل این است که بودجه کم است.",
    "پرسش این بود که چه کسی مسئول است.",
    "پرونده هنوز در حال بررسی است.",
    "این کشور در حال توسعه است.",
    "امیدوارم او به وطن باز گردد.",
    "او را به عنوان سفیر به پاریس فرستادند.",
    "نقش اول را بازیگری جوان بازی کرد.",
    "پدرم به من کمک کرد تا صبح درس خواندم.",
    "شرکت قصد دارد تا پایان سال صبر کند.",
    "او تصمیم دارد تا وقتی پاسخ نیامده صبر کند.",
    "بانک کمک می‌کند تا ۲۰ خرداد هزینه‌ها پوشش داده شود.",
    "صندوق کمک کرد تا بیست و سه روز دیگر پروژه ادامه یابد.",
    "شرکت قصد دارد تا ۱۴۰۵/۰۵/۲۱ صبر کند.",
    "سن به عنوان یک عامل خطر در مدل در نظر گرفته شد.",
    "این گزارش در حال حاضر در دست بررسی است.",
]


@pytest.mark.parametrize("text,rule", M16_FIRES)
def test_m16_flags_machine_shape(text, rule):
    hits = [f for f in _check(text)["findings"] if f["check"] == "M16"]
    assert hits and all(f["action"] == "flag" for f in hits)
    assert any(rule in f["rule_ids"] for f in hits), [(f["text"], f["rule_ids"]) for f in hits]


@pytest.mark.parametrize("text", M16_SILENT + CORRECT)
def test_m16_silent_on_natural_prose(text):
    assert not [f["text"] for f in _check(text)["findings"] if f["check"] == "M16"]


def test_m16_off_in_literary_profile():
    assert not [f for f in _check("جلسه برگزار گردید.", "literary")["findings"] if f["check"] == "M16"]


# alreq review (2026-11-19): foreign letters, decomposed forms, numbers, units,
# curly quotes, bidi controls and the heh with hamza encoding.
L = "‎"
NEW_FLAGS = [
    ("این کتاب ھست", "M01", None),            # Urdu heh doachashmee
    ("واژهٔ ڤ در فارسی نیست", "M01", None),            # Kurdish ve
    ("آ" "ب سرد است".replace("آ", "آ"), "M02", None),  # decomposed alef madda
    ("او گفت “سلام” و رفت.", "M09", None),
    ("قیمت ۱,۲۳۴ تومان است.", "M03", "PUN-003"),
    ("وزن ۳.۵ کیلو بود.", "M03", "PUN-003"),
    ("عدد ۱.۲۳۴ آمد.", "M03", "PUN-003"),
    ("جمعیت ۱۲،۳۴۵ نفر است.", "M03", "PUN-003"),
    ("رشد ۲% بود.", "M03", "PUN-003"),
    ("رشد ۲ ٪ بود.", "M04", "PUN-003"),
    ("دما -۵ درجه بود.", "M03", "PUN-003"),
    ("وزن ۵کیلو بود.", "M06", "TRM-001"),
    ("فایل‌های PDF ها را بفرست.", "M08", None),
    ("سلام" + L + "دنیا", "M11", None),
    ("متن ‮وارونه‬ است", "M11", None),
    ("واژهٔ ⁦AI را", "M11", None),
    ("Python زبانی است که برنامه‌نویسان زیادی آن را دوست دارند.", "M11", None),
    ("سلام﻿دنیا", "M11", None),
    ("خانهٔ من".replace("هٔ", "ۀ"), "M12", None),
]


@pytest.mark.parametrize("text,check,rule", NEW_FLAGS)
def test_alreq_check_fires(text, check, rule):
    hits = [f for f in _check(text)["findings"] if f["check"] == check]
    assert hits, [(f["check"], f["text"]) for f in _check(text)["findings"]]
    if rule:
        assert any(rule in f["rule_ids"] for f in hits)


ALREQ_CLEAN = [
    "He said “hello” there.",
    "تاریخ ۱۴۰۳.۰۵.۱۲ است.",
    "عدد ۱۲٬۳۴۵ و ۱۲٫۵ و ۲٪ درست است.",
    "growth 2% is fine",
    "دما " + L + "−۵ درجه بود.",
    "از ۱۵۰۰-۲۰۰۰ کیلو",
    "دهه ۵۰ها و ۵ساله و ۱۵م",
    "فایل‌های PDF‌ها را بفرست.",
    "سال ۱۳۰۰ ه‍.ش",
    "واژهٔ " + L + "AI" + L + " را",
    "واژهٔ ⁦AI⁩ را",
    "This is English text with one واژه.",
    "خانهٔ من",
    "مدیر نوشت: «کارکنان گفته‌اند ‘این طرح اجراشدنی نیست’».",
]


@pytest.mark.parametrize("text", ALREQ_CLEAN)
def test_alreq_correct_text_is_silent(text):
    new = {"M01", "M02", "M03", "M04", "M06", "M08", "M09", "M11", "M12"}
    hits = [(f["check"], f["text"]) for f in _check(text)["findings"] if f["check"] in new]
    assert not hits, hits


def test_heh_hamza_forms_count_as_one_style():
    text = "خانۀ من و نامهٔ او"
    msgs = [f["message"] for f in _check(text)["findings"] if f["check"] == "M12"]
    assert len(msgs) == 1 and "U+06C0" in msgs[0]
    assert not any("ناهمسانی" in m for m in msgs)


@pytest.mark.parametrize("number,preferred", [
    ("۱٬۲۳۴.۵", "۱٬۲۳۴٫۵"),
    ("۱,۲۳۴.۵۶", "۱٬۲۳۴٫۵۶"),
    ("۱،۲۳۴٫۵۶", "۱٬۲۳۴٫۵۶"),
    ("۲.۵٬۰۰۰", None),
    ("۳٫۴,۵۶۷", None),
    ("۱.۲۳۴", None),
    ("۱,۲۳۴", None),
    ("۱،۲۳۴", None),
    ("۰,۱۲۳", None),
    ("۰٬۱۲۳", None),
    ("۰.۱۲۳", "۰٫۱۲۳"),
    ("۱۲۳۴.۵۶۷", "۱۲۳۴٫۵۶۷"),
    ("۱.۲۳۴٫۵۶", "۱٬۲۳۴٫۵۶"),
    ("۱,۲۳۴,۵۶۷", "۱٬۲۳۴٬۵۶۷"),
    ("۱,۲۳۴,۵۶۷.۸۹", "۱٬۲۳۴٬۵۶۷٫۸۹"),
    ("۱,۲۳۴،۵۶۷", None),
    ("۱٬۲۳۴,۵۶۷٫۸۹", None),
    ("۱۲,۵", None),
    ("۰۰۷.۲۵", None),
])
def test_numeric_separator_advice_uses_the_entire_value(number, preferred):
    text = f"در متن {number} ثبت شد."
    data = _check(text)
    findings = [f for f in data["findings"] if f["check"] == "M03"]
    assert len(findings) == 1
    finding = findings[0]
    assert finding["action"] == "flag" and finding["rule_ids"] == ["PUN-003"]
    assert text[finding["start"]:finding["end"]] == number
    candidate = finding["candidate_patch"]
    assert (candidate["after"] if candidate else None) == preferred


@pytest.mark.parametrize("text", [
    "در فصل ۲.۳ توضیح آمده است.",
    "شمارهٔ سند ۰۰۷.۲۵ ثبت شد.",
    "در تاریخ: ۱۴۰۳.۱.۵ انجام شد.",
    "نسخهٔ v۲.۵ نصب شد.",
    "نسخهٔ ۱.۰۰۲.۰۰۳ نصب شد.",
    "کد ۱۲.۵ در گزارش ثبت شد.",
    "شناسهٔ آزمون ۱۲.۵ در جدول آمده است.",
    "شمارۀ سفارش: ۱۲.۵ ثبت شد.",
    "شماره‌ی سفارش: ۱۲.۵ ثبت شد.",
    "شمارهٔ سری ساخت ۰١.۲۵ روی جعبه است.",
    "شماره درخواست ۱٢.۳۴ ثبت شد.",
    "Build ٢٫٥-rc١ را نصب کنید.",
    "نسخهٔ ٠٢\u200e.\u200e٥ را باز کنید.",
    "مقدار x-٥ را در فرمول جای‌گذاری کنید.",
    "كد: -۱۲.۵ در گزارش آمده است.",
    "رقم ۱٬۲۳۴٫۵۶ ثبت شد.",
])
def test_numeric_separator_advice_preserves_identifiers_and_canonical_values(text):
    assert not [f for f in _check(text)["findings"] if f["check"] == "M03"]


def test_numeric_separator_advice_keeps_measurements_after_a_label_editable():
    findings = [f for f in _check("نتیجهٔ آزمایش: ۱۲.۵ میلی‌لیتر بود.")["findings"] if f["check"] == "M03"]
    assert [(f["text"], f["candidate_patch"]["after"]) for f in findings] == [("۱۲.۵", "۱۲٫۵")]


@pytest.mark.parametrize("number", ["۱۲3", "۱۲٫5", "١۲3", "1٬۲۳۴", "3۵%"])
def test_mixed_digit_warning_covers_the_whole_number(number):
    data = _check(f"نتیجه {number} بود.")
    findings = [(f["text"], f["rule_ids"], f["candidate_patch"]) for f in data["findings"] if f["check"] == "M03"]
    assert findings == [(number.removesuffix("%"), ["PUN-010"], None)]


@pytest.mark.parametrize("text", [
    "کد AB۱۲3 و شمار ۱۴۰۲ ثبت شد.",
    "نسخهٔ v١.٢ نصب شد.",
    "در تاریخ 2024/01/12 گزارش ۱۴۰۳ بایگانی شد.",
    "در سند ۱۴۰۲ کد PDF100 درج شد.",
])
def test_digit_consistency_leaves_labeled_values_and_product_codes_alone(text):
    assert not [f for f in _check(text)["findings"] if f["check"] == "M03"]


@pytest.mark.parametrize("text,number,replacement", [
    ("مقدار ۱۲ و 12.5 ثبت شد.", "12.5", None),
    ("مقدار ٥٠٫٥ ثبت شد.", "٥٠٫٥", "۵۰٫۵"),
])
def test_digit_consistency_reports_complete_decimal_values(text, number, replacement):
    findings = [f for f in _check(text)["findings"] if f["check"] == "M03"]
    assert len(findings) == 1
    finding = findings[0]
    assert finding["text"] == number and finding["rule_ids"] == ["PUN-010"]
    assert (finding["candidate_patch"]["after"] if finding["candidate_patch"] else None) == replacement


@pytest.mark.parametrize("text", [
    "در هندی क्‌‌ष آمده است.",
    "نگارش A‌‌B در رشتهٔ داده.",
    "نشانهٔ 👩‌‌💻 در متن آمده است.",
    "صورت نمایشی a‌́b است.",
])
def test_half_space_check_preserves_joiners_in_other_scripts(text):
    assert not [f for f in _check(text)["findings"] if f["check"] == "M07"]


@pytest.mark.parametrize("text,before,after,action", [
    ("در فارسی می‌‌روم.", "‌‌", "‌", "patch"),
    ("در متن PDF‌‌ها دیده شد.", "‌‌", "‌", "patch"),
    ("این ‌‌ جمله است.", "‌‌", "", "patch"),
    ("این واژه‌ است.", "‌", "", "patch"),
    ("او گفت «بیرون‌؟».", "‌", "", "flag"),
])
def test_half_space_check_handles_the_whole_run_and_respects_quotations(text, before, after, action):
    hits = [f for f in _check(text)["findings"] if f["check"] == "M07"]
    assert len(hits) == 1
    finding = hits[0]
    assert finding["action"] == action
    assert text[finding["start"]:finding["end"]] == before
    assert finding["candidate_patch"]["after"] == after


@pytest.mark.parametrize("text", [
    "در متن 👩‍💻 آمده است.",
    "ایموجی 👩🏽‍⚕️ در گزارش است.",
    "پرچم 🏳️‍🌈 دیده شد.",
    "در هندی क्‍ष آمده است.",
    "\ufeffدر آغاز متن.",
    "\u200f Python زبانی است که برنامه‌نویسان زیادی آن را دوست دارند.",
    "\u2066Python\u2069 زبانی است که برنامه‌نویسان زیادی آن را دوست دارند.",
    "Linux это система с открытым исходным кодом.",
])
def test_control_check_respects_valid_shaping_and_direction_context(text):
    assert not [f for f in _check(text)["findings"] if f["check"] == "M11"]


@pytest.mark.parametrize("text,mark", [
    ("در متن الف‍ب آمده است.", "\u200d"),
    ("در میان\ufeffمتن.", "\ufeff"),
    ("در متن A‍B ثبت شد.", "\u200d"),
    ("\u2066Python زبانی است که برنامه‌نویسان زیادی آن را دوست دارند.", "\u2066"),
])
def test_control_check_still_reports_unexpected_or_unmatched_controls(text, mark):
    findings = [f for f in _check(text)["findings"] if f["check"] == "M11"]
    assert [(f["text"], f["start"]) for f in findings] == [(mark, text.index(mark))]


@pytest.mark.parametrize("text,expected", [
    ("سلام ،خوبی؟", "سلام، خوبی؟"),
    ("کار تمام شد !حالا برویم.", "کار تمام شد! حالا برویم."),
    ("گفت :سلام.", "گفت: سلام."),
    ("گفت:«سلام».", "گفت: «سلام»."),
    ("او آمد ؛سپس رفت.", "او آمد؛ سپس رفت."),
    ("مثال  ,نکته.", "مثال، نکته."),
])
def test_punctuation_spacing_is_corrected_in_one_pass(text, expected):
    checked, err = api.call("check_mechanics", {"text": text, "context": {"profile_id": "professional"}})
    assert not err
    data = checked["data"]
    result, _ = api.call("validate_patches", {
        **data["validation_context"], "original_text": text, "patches": data["auto_patch_set"],
    })
    assert result["data"]["revised_text"] == expected
    assert not [f for f in _check(expected)["findings"] if f["check"] in {"M04", "M05"}]


def test_unspaced_sentence_period_gets_an_advisory_patch():
    hits = [f for f in _check("باران آمد.جاده بسته شد.")["findings"] if f["check"] == "M04"]
    assert [(f["text"], f["action"], f["candidate_patch"]["after"]) for f in hits] == [(".", "flag", ". ")]


@pytest.mark.parametrize("text", [
    "بخش ۲.۳ است.",
    "به ص.۵ نگاه کنید.",
    "مثال الف.ب.پ فارسی است.",
    "زمان ۱۲:۳۰ است.",
    "قیمت ۱،۲۳۴ تومان است.",
    "این را گفت . . . و رفت.",
])
def test_punctuation_spacing_preserves_numbers_abbreviations_and_ellipses(text):
    assert not [f for f in _check(text)["findings"] if f["check"] == "M04"]


@pytest.mark.parametrize("presentation,replacement,action", [
    ("ﮐﺘﺎﺏ", "کتاب", "patch"),
    ("ﻻ", "لا", "patch"),
    ("ﯪ", "ئا", "flag"),
    ("﷼", "ریال", "flag"),
    ("ﷺ", "صلى الله عليه وسلم", "flag"),
])
def test_presentation_forms_use_their_actual_unicode_expansions(presentation, replacement, action):
    hits = [f for f in _check(f"صورت {presentation} در متن.")["findings"] if f["check"] == "M02"]
    assert len(hits) == 1
    finding = hits[0]
    assert finding["action"] == action and finding["text"] == presentation
    assert finding["candidate_patch"]["after"] == replacement


def test_canonical_composition_precedes_base_letter_replacement():
    text = "نشانه ئ در متن."
    check, err = api.call("check_mechanics", {"text": text})
    assert not err
    data = check["data"]
    assert not [f for f in data["findings"] if f["check"] == "M01"]
    result, _ = api.call("validate_patches", {
        **data["validation_context"], "original_text": text, "patches": data["auto_patch_set"],
    })
    assert result["data"]["revised_text"] == "نشانه ئ در متن."


def test_combining_mark_reordering_is_normalized_at_exact_offsets():
    text = "در متن م\u0651\u064e آمده است."
    indexed = text.index("م\u0651")
    data = _check(text)
    found = [f for f in data["findings"] if f["check"] == "M02"]
    assert len(found) == 1
    finding = found[0]
    assert (finding["start"], finding["end"], finding["action"]) == (indexed, indexed + 3, "patch")
    assert finding["candidate_patch"]["after"] == "م\u064e\u0651"
    result, _ = api.call("validate_patches", {
        **data["validation_context"], "original_text": text, "patches": data["auto_patch_set"],
    })
    revised = result["data"]["revised_text"]
    assert revised == "در متن م\u064e\u0651 آمده است."
    assert not [f for f in _check(revised)["findings"] if f["check"] == "M02"]


def test_reordered_combining_marks_are_review_only_in_quotations_and_ignored_in_code():
    text = "او گفت «م\u0651\u064e» و برای کد `م\u0651\u064e` را نشان داد."
    found = [f for f in _check(text)["findings"] if f["check"] == "M02"]
    assert len(found) == 1 and found[0]["action"] == "flag"



def test_style_advisories_exclude_quoted_phrasing_and_repetition():
    text = "او گفت «این مورد استفاده قرار گرفت و ارسال خواهد شد و تحویل خواهد شد». این گزارش مورد استفاده قرار گرفت و منتشر خواهد شد."
    findings = [f for f in _check(text)["findings"] if f["check"] in {"M15", "M16"}]
    assert [(f["check"], f["start"], f["text"]) for f in findings] == [
        ("M15", text.rindex("مورد استفاده"), "مورد استفاده قرار گرفت"),
    ]


@pytest.mark.parametrize("literal", ["«نقل‌قول»", "`قطعه‌کد`"])
def test_structure_wildcard_preserves_a_match_after_protected_text(literal):
    text = f"نقش {literal} نقش مهمی ایفا کرد."
    findings = [f for f in _check(text, "professional")["findings"] if f["check"] == "M16"]
    assert [(f["start"], f["text"], f["rule_ids"]) for f in findings] == [
        (text.rindex("نقش"), "نقش مهمی ایفا", ["USG-023"]),
    ]
    crossing = f"نقش {literal} مهمی ایفا کرد."
    assert not [f for f in _check(crossing, "professional")["findings"] if f["check"] == "M16"]


@pytest.mark.parametrize("line_end", ["\n", "\r\n"])
@pytest.mark.parametrize("spaces", ["  ", "   ", "    "])
def test_trailing_spaces_that_encode_a_markdown_line_break_survive(line_end, spaces):
    text = "متن آغاز." + spaces + line_end + "اين يك متن. "
    data = _check(text)
    result, error = api.call("validate_patches", {
        **data["validation_context"], "original_text": text, "patches": data["auto_patch_set"],
    })
    assert not error
    assert result["data"]["revised_text"] == "متن آغاز." + spaces + line_end + "این یک متن."


@pytest.mark.parametrize("text", [
    "باقی‌ماندهٔ ۵%۲ برابر ۱ است.",
    "باقی‌ماندهٔ ۵ % -۲ برابر ۱ است.",
    "نتیجهٔ ۶ % (۳ + ۲) برابر ۱ است.",
    "نتیجهٔ ۶ % ((۳ + ۲)) برابر ۱ است.",
    "در فرمول نتیجه = ۱۵ % denominator است.",
    "در فرمول نتیجه = ۱۵ % (n + ۱) است.",
    "در رابطهٔ ۱۵ % تعداد = باقیمانده، مقدار سمت راست را بنویسید.",
    "نتیجه = ۱۵ % (تعداد + ۱) است.",
    "باقی‌ماندهٔ ۱۵ % شمارنده را حساب کنید.",
    "در عبارت ۱۵ % β علامت عملگر است.",
    "باقی‌ماندهٔ ۱۵ % divisor را حساب کنید.",
    "در رابطهٔ ۱۵ % divisor = y، پاسخ را بنویسید.",
    "عملگر ۱۵ % num_items را بررسی کنید.",
    "مقدار ۵ -۶ است.",
    "مقدار ۱۰^-۳ است.",
])
def test_numeric_typography_does_not_reinterpret_arithmetic_operators(text):
    assert not [f for f in _check(text)["findings"] if f["check"] == "M03"]


def test_persian_percent_spacing_preserves_the_equation_and_fixes_prose():
    text = "در معادله، مقدار = ۱۵  ٪ شمارنده است. (افزایش ۱۵  ٪ درآمد ثبت شد.)"
    findings = [f for f in _check(text)["findings"] if f["check"] in {"M03", "M04", "M06"}]
    assert len(findings) == 1
    finding = findings[0]
    assert finding["start"] == text.rindex("  ٪")
    assert (finding["check"], finding["text"], finding["candidate_patch"]["after"]) == ("M04", "  ", "")


def test_standalone_minus_and_percent_still_receive_advice():
    found = [f for f in _check("مقدار -۶ و افزایش ۵ % ثبت شد.")["findings"] if f["check"] == "M03"]
    assert [(f["text"], f["candidate_patch"]["after"]) for f in found] == [
        ("-", "\u200e−"), (" %", "٪"),
    ]


@pytest.mark.parametrize("text,original", [
    ("رشد ۱۵ % GDP ثبت شد.", " %"),
    ("در بررسی افزایش ۱۵% CI گزارش شد.", "%"),
    ("رشد ۱۵\u00a0% بود.", "\u00a0%"),
    ("رشد ۱۵\u202f% بود.", "\u202f%"),
    ("رشد ۱۵ % درآمد (خالص) ثبت شد.", " %"),
    ("(رشد ۱۵ % درآمد) ثبت شد.", " %"),
])
def test_percentage_advice_keeps_prose_percentages_editable(text, original):
    found = [f for f in _check(text)["findings"] if f["check"] == "M03"]
    assert [(f["text"], f["action"], f["candidate_patch"]["after"]) for f in found] == [
        (original, "flag", "٪"),
    ]


def test_percentage_advice_does_not_consume_a_tab_between_table_cells():
    assert not [f for f in _check("۱۵\t%\tگروه الف")["findings"] if f["check"] == "M03"]


@pytest.mark.parametrize("text", [
    "او نوشت «12 نامه رسید». خود ما ۱۸ نامه شمردیم.",
    "او نوشت «۱۲ نامه رسید». خود ما 18 نامه شمردیم.",
    "در متن ۱۲ نامه و در کد `18` ثبت شد.",
])
def test_document_digit_consistency_excludes_quoted_and_literal_numerals(text):
    assert not [f for f in _check(text)["findings"] if f["check"] == "M03"]


@pytest.mark.parametrize("text", [
    "او گفت «خانه‌ی نخست روشن بود» و سپس به خانهٔ دوم رفت.",
    "او گفت «خانهٔ نخست روشن بود» و سپس به خانه‌ی دوم رفت.",
    "نشانهٔ درست را در متن بنویسید ولی کد `خانه‌ی` دست‌نخورده بماند.",
])
def test_ezafe_style_consistency_excludes_quotations_and_code(text):
    assert not [f for f in _check(text)["findings"] if f["check"] == "M12"]
