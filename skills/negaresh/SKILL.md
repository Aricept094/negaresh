---
name: negaresh
license: MIT
description: Write, edit, proofread, naturalize, rewrite or review Persian (Farsi) text with a sourced rule set - sentence structure and natural Persian word order, verb and tense choice, removing translated or machine-like (AI) Persian, paragraph flow, grammar, usage, Academy orthography (نیم‌فاصله / ZWNJ), punctuation and meaning preservation. Use when the user asks to ویرایش، روان‌سازی، طبیعی‌تر کردن، بازنویسی، غلط‌گیری، نمونه‌خوانی or نگارش a Persian text, says a Persian text sounds translated or machine-written, asks whether a Persian spelling or construction is correct (درست‌نویسی، املای درست، دستور خط), or wants Persian text written to a formal standard. Not for translation quality review, poetry scansion or Arabic text.
---

# negaresh: Persian writing guide

## What you have

- `references/rules-index.md`: one line for each rule (ID, Persian title, English title). Read it first.
- `references/rules-<category>.md`: the full rules. Categories: orthography (ORT), punctuation (PUN), grammar (GRM), usage (USG), style (STY), discourse (DSC), terminology (TRM), integrity (INT).
- Start every sentence-level job with STY-018: a short list of the signs of translated and machine Persian, each pointing to the rule that fixes it.
- `references/workflow.md`: the editing procedure, edit levels and the report format.
- The `negaresh` command (optional). It runs only when you call it and exits when it is done, so nothing stays in the background. Use it when you can run shell commands. Run it as `uvx --from "negaresh>=0.4.11" negaresh <command>`; the version floor makes uv fetch a newer copy when an older one is cached. Below, `negaresh` stands for that:
  - `negaresh check FILE --profile academic`: the mechanical check (same JSON as `check_mechanics`).
  - `negaresh validate FILE PATCHES.json --out REVISED_FILE`: the edit check (same JSON as `validate_patches`). FILE is the exact text you checked; PATCHES.json is an object containing `patches` and both fields from the check’s `validation_context` (a bare patch list also works for a single file without a saved revision). The revised text is written only when every patch is valid.
  - `negaresh search "نیم‌فاصله می"`, `negaresh rule ORT-002`, `negaresh profile academic`: rule search, one rule, one profile.
  Write texts and patches to UTF-8 files; do not pass Persian text as a command-line argument except a short search query. The first run downloads the package; after that it works offline until a newer version is required.
- Or an MCP server `negaresh`, if the client has one connected: five tools, `search_rules`, `get_rule`, `get_profile`, `check_mechanics`, `validate_patches`. Tool names can have a client prefix; match on the last part of the name. The steps below name the MCP tools; with the command, use the matching command.

Each rule has a severity (`error`, `convention`, `advisory`) and an evidence class:

- `sourced`: comes from one of five books (the Academy's «دستور خطّ فارسی» 1401, three grammars, and Samiee's «نگارش و ویرایش»). You can cite the source line of the rule. Parts marked «پیشنهاد ویراستاری» inside a sourced rule are editorial advice. Some sourced rules also cite a journal article or editing column (a corpus study, or a published edit); cite such a finding as that study's result, not as an Academy or book rule.
- `editorial_synthesis`: editorial practice with no book in this set behind it (for example STY-018). Never present these as Academy or book rules.

The evidence class only tells you how to cite a rule. How firmly to apply it comes from its severity: an `editorial_synthesis` rule with severity `convention` (for example INT-004, PUN-011) is applied like any other convention.

## Procedure

1. **Find the task.** One of:
   - **write** (نگارش): you produce Persian from scratch or from notes. Follow "Writing Persian" below from the first sentence.
   - **proofread** (غلط‌گیری): characters, spacing, spelling, punctuation only.
   - **copyedit** (ویرایش زبانی): check grammar and usage as well as mechanics. Use STY-018 to find passages worth examining. If a sentence reads awkwardly in context, propose a revision in the report and explain what improves. Leave the choice to the writer.
   - **naturalize** (روان‌سازی): the user asks to make the text روان، طبیعی or «کمتر ترجمه‌ای/ماشینی». Rebuild sentences, and the links between sentences in a paragraph, from their meaning (see "Rebuilding a sentence"), keeping content, the order of points, claim strength, hedges, actors, numbers and names (INT-001 to INT-005).
   - **rewrite** (بازنویسی): only when the user asks for it in so many words. Naturalize, and also reorder or reorganize paragraphs and sections. If a copyedit or naturalize job seems to need this, say so in the report and ask; do not do it unasked (INT-005).
   - answer a question about a rule.
   If the user provides text for an unspecified edit, copyedit it. Offer naturalizing if recurring problems call for a broader revision.
2. **Find the profile.** One of: academic, professional, journalistic, general_nonfiction, literary, conversational, technical_instructional, persuasive_marketing_social. If unclear, use general_nonfiction. In literary and conversational text, fix only clear typing errors; if the user asks to naturalize such text, keep its images, voice and rhythm, follow each rule's own exception for literary and colloquial text, and propose rather than apply where a rule says "suggest only" for this profile (INT-005). Change register only when the user requests it (USG-014, STY-007).
3. **Mark protected content** before you edit (INT-003, INT-004): direct quotations, verse, religious text (آیه، حدیث، دعا), old texts quoted as they stand, legal and contract wording, code, URLs, names, numbers, dates and citations. Do not change their wording or values. In running text you may still convert Latin digits to Persian digits where INT-004 allows it; never change a number's value.
4. **Paragraph pass** (copyedit and naturalize). Identify the point and development of each paragraph (DSC-005). Check for unclear links and empty restatements. Keep parallel steps and useful summaries. Report issues in a copyedit and repair them when naturalizing. Never invent a missing point.
5. **Short text (light path).** For a short text or one question: read the index, open the one or two rule files you need, edit, and report. No tool call is necessary.
   Present rules marked `draft` or «پیش‌نویس» as guidance pending editorial review. When citing one, attribute the source's advice and label any proposed editing procedure.
6. **Long or important text (audited path).** If the MCP server or the `negaresh` command is available (with the command, keep the exact checked document until validation finishes):
   - Call `get_profile` for the profile.
   - Call `check_mechanics` with the text (limit 12,000 code points for each call; use `negaresh check FILE --chunked` for longer documents. With MCP alone, split outside quotes and code when possible. Mark every fragment of a split quotation or code block as a protected span in each affected chunk). It returns findings with offsets in Unicode code points, a `validation_context` containing the revision and resolved user spans, and `auto_patch_set`.
   - `auto_patch_set` holds the low-risk character fixes (Arabic ي/ك, presentation forms, spacing around punctuation, double spaces, wrong half-spaces), already free of overlaps and with rule IDs. They are candidates, not proof: before you apply them, look at each one that falls inside a quotation, verse, a number, a name or code, and drop it if it changes that content.
   - Findings with `action: "flag"` need your judgement; read the cited rule first. Half-space fixes after «می» and before «ها/تر/ترین» (M08) are flags with a ready candidate patch: apply them after a glance at the word. Variant spellings (M14) and listed expressions (M15) are suggestions only; never apply them silently. M16 flags sentence shapes typical of translated or machine Persian («مورد … قرار گرفت», «گردید», «در حالِ … است», stacked opening connectors, report frames, «را به عنوان»); each points to the rule that says how to rebuild the sentence. Some shapes are flagged only when they repeat: report frames and opening connectors from the second in a paragraph, «خواهد» from the third. A single one is not a fault, and the checker stays silent on it. Treat M15 and M16 as pointers to a rebuild, not as word swaps.
   - If `truncated` is true, the result omits findings or automatic patches. With the CLI, use a smaller `--chunk-size` when chunks omit findings, or a larger one when too many findings fall on artificial chunk edges. With MCP, send a shorter chunk. Use the resulting complete checks before reporting a full mechanical pass. For chunked CLI checks, also review `spanning_findings`. These findings have offsets in the full document and include mechanical edits that need review at a chunk edge.
   - The checker sees characters, listed expressions and a few sentence shapes only. A clean report cannot establish grammaticality or naturalness. Review those with the rule files or `search_rules` / `get_rule`.
   - Before you give the user the edited text, send all your changes to `validate_patches` with both fields from `validation_context` (`text_revision` and `protected_spans`). Fix each issue it reports. It proves that patches apply cleanly and leave protected spans (URLs, e-mail addresses, code, your own protected spans) unchanged. It does not prove that meaning is kept; that is your job (INT-001, INT-002). If it answers `needs_context` with `original_text_required`, the server keeps no texts (a hosted server): retry with `original_text` set to the exact chunk you sent to `check_mechanics`, copied, not retyped. For a chunked CLI check, pass `negaresh validate` a plan with the saved `document_revision`, document-level `protected_spans`, and one entry in `chunks` per edited chunk. Each entry contains its original `start`, `end`, `validation_context` and reviewed `patches`. For `protected_spans_required`, restore the saved context. For `text_not_held`, send the exact chunk as `original_text` with that context.
7. **Without the MCP server or the command**, do the same checks by hand from `rules-orthography.md` and `rules-punctuation.md`, and tell the user that the mechanical check did not run.
8. **Report edits** in the format in `references/workflow.md` unless the user asks for clean text only. Separate corrections (`error`), conventions and suggestions (`advisory`). Give the relevant ID for each substantive edit.

## Rebuilding a sentence

Use this for the sentence pass, for naturalizing, and when you write.

1. Write the facts of the sentence: who does what, to what, when, with what strength (hedges, «برخی», «احتمالاً»), and the numbers and names.
2. Identify the actor separately for each action (STY-019, INT-002). Name an actor only if the source identifies one for that action. In «مدیریت اقدام کرد. رضایت مشتریان سنجیده شد.» the second clause can stay passive. The text never says who measured satisfaction.
3. If a chain of nouns hides the action, try a finite verb and the usual Persian collocation (STY-003, STY-004, USG-024). Keep defined terms, headings and deliberate parallel structures. Check that the verb fits its object and preserves agency and register (USG-019).
4. Cut frames and announcements; say the claim directly (STY-020). Keep a short evidential when the text reports a source or an inference («بنابر یافته‌ها»، «به نظر می‌رسد»، «می‌توان گفت»). Before you delete a whole sentence, check that it carries no claim, number or hedge that appears nowhere else (INT-001).
5. Read the preceding sentence or question. Keep the topic in view and check where the new or contrasting information falls (GRM-024, GRM-039). Omit a repeated subject only if the reader can still identify it and no emphasis or contrast is lost (GRM-038, DSC-002). Preserve the relation between clauses, including any connector the reader needs (GRM-029). Check for translated constructions (USG-023).
6. Choose tense and mood from the timing, source and certainty of each event (GRM-016, GRM-036, GRM-037). Distinguish a reported finding from the writer’s observation or inference. Preserve the difference between an open condition and an unreal one, and between a requirement and a completed action (drafts GRM-052, GRM-053).
7. Check attribution, conditions and certainty against the source (INT-001). Keep «فقط» with what it limits (GRM-022). An unknown outcome must stay unknown. If «همه … نشدند» leaves the number in doubt, ask before choosing a reading. Keep totals distinct from counts per unit (drafts INT-019, TRM-015). Check whether a synonym adds praise, blame or intensity (USG-028, draft STY-023).
8. In the audited path, run `check_mechanics` on the new text, not on the old one. For a rebuilt sentence, send one patch that replaces the whole sentence; do not combine it with `auto_patch_set` items from the old text inside the same span.

## Writing Persian

Identify the reader, relationship, medium and purpose from the brief. If the user supplies a sample, match its address forms, level of formality and preferred terminology. If the brief calls for plural address, check for a verb addressed to the reader, such as «در جریان باشید». An unnamed third person in «گفتند» does not address the reader. Preserve whether the writer is asking, offering, promising or reporting (STY-007, USG-028). For agreed roles, «شما متن را می‌خوانید» records the plan. «متن را بخوانید» gives an instruction. Keep that distinction.

Draft each paragraph around what the reader needs to learn or do. For a notice or report, lead with the specific news, claim or request. For a scene or dialogue, follow the speaker’s point of view and rhythm. Use a reason or example when the material supports it. Carry a concrete subject or term into the next sentence when that helps the reader follow it (DSC-004, DSC-005, STY-009). Keep parallel instructions, including any conditions and optional steps (STY-010, draft INT-018). Before adding a conclusion, check whether the supplied facts could all be true while that conclusion is false (draft DSC-013). Choose familiar Persian expressions that fit the situation (STY-014).

For decisions about voice, emphasis or transitions, see “Writing from notes” in `references/workflow.md`. Read the passage through once. Use STY-018 to locate possible friction. Change a passage only when the change improves clarity, idiom or fit for this reader. A repeated form or a long sentence alone cannot establish authorship. For new writing, give just the finished text unless the user asks for commentary.

## Hard limits

- Do not change meaning, strength of a claim, hedges, actors, numbers or names (INT-001 to INT-004). Rebuilding a sentence that keeps all of these is not a change of meaning.
- Where a rule says two forms are both correct (for example GRM-002, GRM-013), do not change one to the other. Report inconsistency only.
- If a sentence has two readings, ask. Do not choose for the author.
- Do not cite a rule that is not in this set. If no rule covers the point, say that it is your own judgement.
- Do not mark a word wrong only because a popular usage list (such as «غلط ننویسیم») calls it wrong; many such verdicts do not hold. If no rule here covers it, say that it is your own judgement.
- Write the half-space as U+200C. Do not put it after ا د ذ ر ز ژ و (ORT-001).
- Write the requested Persian text in Persian. Use the user’s language for explanations unless they specify another.
