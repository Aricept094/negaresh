# Editing workflow and report format

## Writing from notes

These are editorial examples. Choose the ones that fit the brief. Keep the checks internal and deliver the text in the requested language and format.

- **Address and purpose.** A colleague might write «سلام، می‌شود تا ظهر نظرتان را دربارهٔ طرح بگویید؟» A notice for reviewers might say «لطفاً تا ظهر نظر خود را دربارهٔ طرح ثبت کنید.» Use the second wording only if the task actually requires a recorded response. Warmth can come from the request itself. Keep the writer's choice of تو or شما and match the verb to it (STY-007).
- **Topic and contrast.** When two people divide a task, «من پیش‌نویس را می‌نویسم و شما نمونه‌ها را انتخاب می‌کنید» makes the division audible. With one writer continuing, «پیش‌نویس را نوشتم و برایتان فرستادم» needs no second pronoun. To correct a mistaken attribution, «نامه را مریم فرستاد» can be the right answer to «نامه را سارا فرستاد؟» Keep the focus the preceding question calls for (GRM-024, GRM-038, GRM-039).
- **Continuity.** In «رضا پیش‌نویس را به فرهاد داد. فرهاد دو بند آخر را کوتاه کرد.» the second name prevents a mistaken reading. If the notes only say «دو بند آخر کوتاه شد»، leave the editor unnamed. If a reader cannot tell what «این» refers to, name the event or object using information already in the text (DSC-002, INT-002).
- **Evidence.** «به گفتهٔ دبیر شورا، اگر اعتبار برسد، شاید کار در خرداد شروع شود.» Keep the source, condition and uncertainty together. «کار در خرداد شروع می‌شود» is a commitment the speaker never made. In a research report, distinguish what was measured from the author's explanation. Missing evidence cannot supply a reason or a causal link (INT-001, DSC-008, STY-020).
- **Scope.** «فقط دو نفر نامشان را نوشتند» limits the number of people. «دو نفر فقط نامشان را نوشتند» limits what they wrote. Keep the same focus (GRM-022). «هنوز معلوم نیست درخواست پذیرفته شده باشد» leaves the outcome open. If a sentence leaves you unsure whether anyone succeeded, ask «آیا کسی پذیرفته شد؟» before making the result explicit (draft INT-019).
- **Counts and categories.** «دو کلاس روی هم شش نماینده دارند» gives a total. It cannot tell you whether each class has three representatives (draft TRM-015). Ask what the reader will do with the groups. A library may sort books by subject for readers and by size when planning shelf space (draft DSC-014).
- **Voice and rhythm.** Read adjacent sentences together. Keep a familiar phrase when the replacement sounds strained or changes the speaker's stance. «پافشاری کرد» and «لجبازی کرد» invite different judgments (draft STY-023). Parallel instructions such as «پرونده را باز کنید. شماره را بنویسید. پرونده را ببندید.» need no extra transitions or invented variation (STY-010).

## Edit levels

| Level | Persian name | What changes | Rule families |
| --- | --- | --- | --- |
| proofreading | غلط‌گیری / نمونه‌خوانی | spelling, spacing, half-space, punctuation marks, characters | ORT, PUN |
| copyediting | ویرایش زبانی | the above, plus grammar and usage errors and consistency; a sentence pass that **proposes** rebuilt sentences for STY-018 signs; a paragraph pass that reports (DSC-005) | ORT, PUN, GRM, USG, TRM, STY-006; STY-018 and the rules it points to, as proposals |
| naturalizing | روان‌سازی | the above, with sentence rebuilds and paragraph links (connectors, repeated closers) **applied**, keeping the order of points; on request, or when the user says the text sounds translated or machine-written | all, with INT rules first |
| substantive | بازنویسی | naturalizing plus reordering and reorganizing paragraphs and sections; only when the user asks for بازنویسی (INT-005) | all, with INT rules first |

At every level the INT rules apply.

When the user supplies the source alongside a Persian translation for editing, use INT-007 to check meaning and scope the report to the passages compared.

When checking a report against its tables, use draft rule INT-017 to match each cited number to the relevant row, column, unit, and denominator. Report unresolved differences to the author with both values and their locations.

## Order of work

For naturalizing and substantive editing, settle the wording before polishing it.

1. Protected content.
2. Per paragraph: one line for its point and its mode of development (DSC-005), and the facts, speakers, evidence, uncertainty and conditions attached to each claim (INT-001, INT-002, GRM-036).
3. Use STY-018 to find passages worth revisiting. Rebuild a sentence from the facts when a change helps the reader. Retain sentences that already fit the voice and purpose.
4. Run `check_mechanics` on the new text and apply its fixes (steps 2 to 7 of the list below).
5. Compare the new text with the fact list (INT-001, INT-002), not with the old wording.

For proofreading and copyediting:

1. Protected content: mark quotations, verse, religious and legal text, code, URLs, names, numbers, dates and citations (INT-003, INT-004).
2. Characters: Arabic ي/ك, digits, invisible characters (PUN-010 to PUN-012).
3. Spacing and half-space (ORT-001 to ORT-019, ORT-028 to ORT-043).
4. Spelling: hamza, tanvin, variant spellings (ORT-020 to ORT-027, ORT-042).
5. Punctuation (PUN-001 to PUN-009, PUN-013 to PUN-018).
6. Grammar: agreement, «را», participial verbs, ellipsis, negation (GRM).
7. Usage: plurals, tanvin on Persian words, prepositions, register (USG).
8. For copyediting, propose sentence changes where an STY-018 cue points to a real problem. Check paragraph links, missing points and redundant summaries (DSC-005, DSC-004).
9. Last read: compare with the original for meaning, actors, hedges and numbers (INT-001, INT-002).

## Severity and what to do

- `error`: correct it, and list it.
- `convention`: correct it in formal profiles; keep the author's consistent choice where a house style is in force.
- `advisory`: suggest it; do not apply it silently in proofreading.

## Report format

Give the edited text first. Then:

```
تغییرها
۱. «گزارشات» ← «گزارش‌ها» — USG-002 (پیشنهاد)
۲. «کتابی را که خریدم گم شد» ← «کتابی که خریدم گم شد» — GRM-009 (خطا)

اصلاح‌های مکانیکی: ۱۴ مورد (نیم‌فاصله، فاصلهٔ نشانه‌ها، ی/ک عربی)

پرسش از نویسنده
- «پسر هنرمند»: مقصود پسرِ هنرمند است یا پسری که هنرمند است؟ (GRM-026)
```

For a rebuilt sentence (proposed or applied), give the pair and the moves:

```
جملهٔ ۳
پیش: «تحلیل رگرسیون مورد استفاده قرار گرفت تا نقش متغیرها مورد بررسی قرار گیرد.»
پس: «برای سنجیدن سهم متغیرها از رگرسیون استفاده شد.»
کارها: فعل به‌جای «مورد … قرار گرفتن» (STY-004)؛ هدف پیش از فعل (GRM-039)؛ کنشگر افزوده نشد (INT-002)
```

Rules for the report:

- Count plain mechanical fixes; do not list each one unless the user asks.
- Give a rule ID for each listed change. If no rule covers it, write «نظر ویراستار».
- Mark rules of class `editorial_synthesis` as «پیشنهاد»; do not call them a rule of the Academy.
- Put open questions last. Do not resolve an ambiguity for the author.
- If the mechanical check did not run, say so.

## Calling the tools

- `check_mechanics`: `{"text": "...", "context": {"profile_id": "academic"}}`. Optional `protected_spans`: `[{"start": 10, "end": 42}]` or a locator.
- `validate_patches`: `{"text_revision": "sha256:...", "patches": [{"patch_id": "p1", "start": 7, "end": 8, "before": " ", "after": "‌", "rule_ids": ["ORT-003"]}]}`. Offsets are Unicode code points in the original text. You can pass the items of `auto_patch_set` as they are, plus your own patches with new `patch_id`s; two patches may not touch the same characters. Copy both `text_revision` and `protected_spans` from the check’s `validation_context`. For `original_text_required` (HTTP) or `text_not_held` (stdio), resend the exact checked chunk as `original_text` with those fields.
- In a chunked CLI edit plan, add reviewed candidates from `spanning_findings` to `document_patches`. Give each candidate a unique `patch_id` and keep its document-relative offsets. Use an empty `chunks` list if there are no chunk edits.
- With the `negaresh` command, put the same revision, spans and patch list in a JSON object and run `uvx --from "negaresh>=0.4.11" negaresh validate FILE PATCHES.json --out REVISED_FILE` on the exact file you checked.
- `check_mechanics` check IDs: M01 Arabic letters, M02 presentation forms, M03 digits, M04 spacing around punctuation, M05 Latin punctuation, M06 spaces, M07 half-space misuse, M08 half-space with «می»، «ها»، «تر/ترین», M09 straight quotes, M10 kashida, M11 invisible characters, M12 mixed ezafe marks, M13 brackets and guillemets, M14 variant spellings, M15 listed expressions to replace (calques, padded or archaic expressions), M16 sentence shapes typical of translated or machine Persian (flags that point to a rebuild rule). No M15 or M16 finding does not mean the sentences are natural.
- `search_rules`: `{"query": "را پیش از که", "category": "grammar"}`. `get_rule`: `{"rule_id": "GRM-009"}`.
