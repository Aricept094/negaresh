# negaresh (نگارش)

[![ci](https://github.com/Aricept094/negaresh/actions/workflows/ci.yml/badge.svg)](https://github.com/Aricept094/negaresh/actions/workflows/ci.yml) [![PyPI](https://img.shields.io/pypi/v/negaresh.svg)](https://pypi.org/project/negaresh/) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

![negaresh: a Persian writing guide for AI assistants and editors](https://raw.githubusercontent.com/Aricept094/negaresh/main/docs/assets/social-preview.png)

A Persian (Farsi) writing guide for AI assistants and editors. It has three parts that work together or alone:

- **A rule set** for Iranian standard Persian. It covers sentence structure, verb tense and mood, paragraph flow, translated prose, grammar, usage, punctuation, numbers, citations, Academy orthography, and meaning preservation. Each rule has guidance and examples. The [generated rule index](skills/negaresh/references/rules-index.md) gives the current totals and labels draft rules.
- **A skill** (standard Agent Skills `SKILL.md` folder) for Claude, Codex and other agents: how to write, copyedit, proofread or naturalize (روان‌سازی) a Persian text with the rules.
- **An MCP server** (stdio and Streamable HTTP) for Claude, ChatGPT, Codex, Gemini CLI, Cursor, VS Code and any MCP client: deterministic checks (Arabic letters and letters of other languages, digits and number separators, spacing, half-spaces, quotes, invisible direction marks, variant spellings, listed calques, and sentence shapes typical of machine Persian), rule search, and validation of edits before they are applied.

A Persian section is [below](#به-فارسی).

## At a glance

A typical machine-written sentence, the checker's findings, and the edit. Each change names the rule and the book it comes from.

**Before**

> لازم به ذکر است که این طرح در جلسهٔ دیروز مورد بررسی قرار گرفت و نتایج آن به زودی اعلام می گردد. كارشناسان گزارش ها را خوانده اند.

**After**

> این طرح در جلسهٔ دیروز بررسی شد و نتایج آن به‌زودی اعلام می‌شود. کارشناسان گزارش‌ها را خوانده‌اند.

| Change | Rule | Source | Found by |
| --- | --- | --- | --- |
| «لازم به ذکر است که» removed: the sentence is complete without it | STY-020 | Samiee, «نگارش و ویرایش», pp. 176–178 | checker (M16) |
| «مورد بررسی قرار گرفت» → «بررسی شد» | USG-021 | Samiee, pp. 154–161 | checker (M15) |
| «می گردد» → «می‌شود» | STY-004, ORT-002 | Samiee, pp. 175–177; Academy «دستور خطّ فارسی», pp. 39–40 | checker (M16, M08) |
| «كارشناسان» (Arabic «ك») → «کارشناسان» | PUN-011 | Unicode and W3C Persian layout notes (editorial rule) | checker (M01, automatic fix) |
| «گزارش ها» → «گزارش‌ها» | ORT-003 | Academy, pp. 40–41 | checker (M08) |
| «خوانده اند» → «خوانده‌اند», «به زودی» → «به‌زودی» | ORT-016, ORT-007 | Academy, pp. 38 and 42–43 | the model, with the rules |

The checker found six of the eight changes on its own and fixes only the safe one (the Arabic letter) by itself; the rest are flags for the model or the editor to decide. The edited sentence gets no findings. A longer, paragraph-level example is in [Example: before and after](#example-before-and-after).

## به فارسی

«نگارش» راهنمای نوشتن فارسی معیار برای دستیارهای هوش مصنوعی و ویراستاران است. ۱۹۳ قاعدهٔ بررسی‌شده دارد دربارهٔ ساخت جمله و ترتیب طبیعی اجزا، زمان و وجه فعل، پیوند بندها، زدودن نثر ترجمه‌ای و ماشینی، دستور، کاربرد، نشانه‌گذاری و دستور خط فرهنگستان. در این مجموعه، ۱۸۷ قاعده منبع‌دارند و شش قاعده جمع‌بندی ویراستاری‌اند.

منابع: «دستور خطّ فارسی» فرهنگستان (ویراست ۱۴۰۱)، «دستور زبان فارسی ۱ و ۲» انوری و احمدی گیوی، «دستور زبان فارسی امروز» ارژنگ و «نگارش و ویرایش» سمیعی. متن کتاب‌ها در این بسته نیست و مهارت و سرور نمی‌توانند آن‌ها را بخوانند؛ فقط قاعده‌ها را به کار می‌برند.

سه بخش دارد:

- **مهارت (skill)** برای Claude و دستیارهای دیگر: نوشتن، ویرایش، غلط‌گیری و روان‌سازی متن فارسی با همین قاعده‌ها.
- **بررسی‌کنندهٔ خودکار** که روی رایانهٔ خودتان اجرا می‌شود و برای کار به اینترنت نیاز ندارد. در Claude Code مهارت فقط هنگام نیاز آن را اجرا می‌کند و چیزی در پس‌زمینه نمی‌ماند؛ در ابزارهای دیگر به صورت سرور MCP وصل می‌شود. حرف عربی، نیم‌فاصله، فاصله‌گذاری، رقم، گیومه و چند ساخت رایج نثر ماشینی را پیدا می‌کند و پیش از اعمال اصلاح‌ها، آن‌ها را می‌سنجد.
- **خود قاعده‌ها** به صورت JSON و کتاب قاعده‌ها به فارسی ([docs/RULEBOOK.md](https://github.com/Aricept094/negaresh/blob/main/docs/RULEBOOK.md)).

نصب در Claude Code:

```
/plugin marketplace add Aricept094/negaresh
/plugin install negaresh@negaresh
```

در Claude.ai فایل `negaresh-skill.zip` را از [آخرین نسخه](https://github.com/Aricept094/negaresh/releases/latest) بگیرید و در Settings → Capabilities → Skills بارگذاری کنید. نصب در ابزارهای دیگر در بخش [Install](#install) آمده است.

پس از نصب کافی است بنویسید «این متن را ویرایش کن»، «روانش کن» یا «غلط‌گیری کن».

## Sources

The rules were built from five books: the Academy's «دستور خطّ فارسی» (1401), Anvari and Ahmadi-Givi's «دستور زبان فارسی» 1 and 2, Arzhang's «دستور زبان فارسی امروز», and Samiee's «نگارش و ویرایش». The author bought the books, scanned them with OCR, extracted the rules, and rewrote and tuned them to the author's needs. The books are not included, and the skill and server cannot read or search them; the skill applies the rules, not the books.

Some rules also cite journal articles and editing columns: corpus studies of written and spoken Persian and of translated Persian, and published before-and-after edits. Their findings are summarized in the author's own words. A human editor checked each cited finding against the article. Full titles of the books and articles are in [NOTICE.md](https://github.com/Aricept094/negaresh/blob/main/NOTICE.md).

## What it does

| Task | Ask for | What happens |
| --- | --- | --- |
| Write | «این را به فارسی بنویس» / "write this in Persian" | The model uses the reader, purpose and medium to choose the register. It preserves emphasis, attribution and uncertainty while drafting from the supplied facts. |
| Copyedit | «ویرایش کن» | Grammar, usage and spelling are fixed. Sentences with machine or translated shapes get a proposed rebuild. |
| Naturalize | «روانش کن»، «طبیعی‌ترش کن»، «ترجمه‌ای است» | Sentences and paragraphs are rebuilt from their meaning. Facts, hedges, actors, numbers and names are kept. |
| Proofread | «غلط‌گیری کن» | Characters, spacing, half-spaces, spelling and punctuation only. |
| Ask | «این درست است؟» | The rule is found and cited. |

## Example: before and after

A paragraph from an academic introduction, naturalized with the skill (profile: academic). The mechanical check found nothing in either version; the changes are sentence rebuilds that the rules ask for. Citations, hedges and technical terms are unchanged.

**Before**

> اختلال مصرف تنباکو و نیکوتین همچنان یکی از مهم‌ترین اختلالات مزمن و عودکننده در طب اعتیاد به شمار می‌رود. در بسیاری از بیماران، حتی با وجود انگیزه جدی برای ترک، تداوم مصرف تنها ناشی از وابستگی فیزیولوژیک نیست، بلکه پیامد تعامل پیچیده میان ولع مصرف (craving)، یادگیری شرطی، نشانه‌های محیطی و نقص در کنترل اجرایی است (1, 2).
>
> در این میان، ولع القاشده با نشانه (cue-induced craving) از اهمیت ویژه‌ای برخوردار است، زیرا بسیاری از موارد عود بالینی در پاسخ به محرک‌های دیداری، بویایی، اجتماعی و موقعیتی مرتبط با سیگار رخ می‌دهند، حتی زمانی که علائم حاد ترک چندان برجسته نیستند (3, 4). از این رو، درک و تعدیل واکنش‌پذیری به نشانه (cue reactivity) نه‌تنها از منظر نظری، بلکه از دیدگاه درمانی نیز اهمیت بسزایی دارد.
>
> مطالعات مرتبط با واکنش‌پذیری به نشانه در سال‌های اخیر نشان داده‌اند که مواجهه با محرک‌های مرتبط با سیگار می‌تواند به‌طور هم‌زمان، هم در سطح ذهنی موجب افزایش میل آنی به مصرف شود و هم در سطح عصبی، شبکه‌های مرتبط با برجستگی محرک، ارزش‌گذاری پاداش، ادراک درونی و کنترل شناختی را درگیر کند (5, 6).

**After**

> اختلال مصرف تنباکو و نیکوتین همچنان یکی از مهم‌ترین اختلالات مزمن و عودکننده در طب اعتیاد به شمار می‌رود. بسیاری از بیماران حتی با انگیزهٔ جدی برای ترک به مصرف ادامه می‌دهند، و علت آن تنها وابستگی فیزیولوژیک نیست، بلکه تعامل پیچیدهٔ ولع مصرف (craving)، یادگیری شرطی، نشانه‌های محیطی و نقص در کنترل اجرایی است (1, 2).
>
> ولع القاشده با نشانه (cue-induced craving) اهمیت ویژه‌ای دارد، زیرا بسیاری از عودهای بالینی در پاسخ به محرک‌های دیداری، بویایی، اجتماعی و موقعیتی مرتبط با سیگار رخ می‌دهند، حتی وقتی علائم حاد ترک چندان برجسته نیستند (3, 4). از این رو درک و تعدیل واکنش‌پذیری به نشانه (cue reactivity) هم از نظر نظری و هم برای درمان اهمیت بسزایی دارد.
>
> مطالعات سال‌های اخیر دربارهٔ واکنش‌پذیری به نشانه نشان داده‌اند که مواجهه با محرک‌های مرتبط با سیگار می‌تواند هم‌زمان در سطح ذهنی میل آنی به مصرف را افزایش دهد و در سطح عصبی شبکه‌های دخیل در برجستگی محرک، ارزش‌گذاری پاداش، ادراک درونی و کنترل شناختی را درگیر کند (5, 6).

**What changed, and why**

| Before | After | Rule |
| --- | --- | --- |
| «در بسیاری از بیماران ... تداوم مصرف ... ناشی از ... نیست، بلکه پیامد ... است» | «بسیاری از بیماران ... به مصرف ادامه می‌دهند، و علت آن ... نیست، بلکه ... است» | STY-019, STY-003: the patients become the subject and get a verb; the abstract noun «تداوم مصرف» goes. The contrast «تنها ... نیست، بلکه» stays. |
| «از اهمیت ویژه‌ای برخوردار است» | «اهمیت ویژه‌ای دارد» | STY-019: a padded verb replaced by the plain one. |
| «در این میان،» at the start of a paragraph | (removed) | GRM-029: an opening connector with no real turn. «زیرا» and «از این رو» mark real cause and result and stay. |
| «موجب افزایش ... شود» | «... را افزایش دهد» | STY-004: a long verb phrase replaced by the verb. |
| «به‌طور هم‌زمان» | «هم‌زمان» | STY-004: «به طورِ + adjective» shortened. |
| «مطالعات مرتبط با ...»، «شبکه‌های مرتبط با ...» | «مطالعات ... دربارهٔ ...»، «شبکه‌های دخیل در ...» | STY-009: «مرتبط با» appeared four times. The technical term «محرک‌های مرتبط با سیگار» keeps its wording. |
| «مطالعات ... در سال‌های اخیر نشان داده‌اند» | «مطالعات سال‌های اخیر ... نشان داده‌اند» | GRM-039: the time phrase sits next to the noun it limits, not between subject and verb. |
| «نه‌تنها از منظر نظری، بلکه از دیدگاه درمانی نیز» | «هم از نظر نظری و هم برای درمان» | USG-023: a simpler pair. The original is also correct if the "not only… but also" stress is wanted. |
| «بسیاری از موارد عود»، «حتی زمانی که» | «بسیاری از عودها»، «حتی وقتی» | STY-001: words that add nothing. |
| «انگیزه جدی»، «پیچیده میان»، «از این رو،» | «انگیزهٔ جدی»، «پیچیدهٔ»، «از این رو» | ORT-019: the ezafe mark after a silent «ه»; no comma after a short connector. |

## Requirements

- For the MCP server: Python 3.11 or later and [uv](https://docs.astral.sh/uv/) (`uvx` must be on the PATH). The server needs no network access while it runs.
- The skill and the rule set need nothing.

## Install

The server is on [PyPI](https://pypi.org/project/negaresh/) and in the [official MCP Registry](https://registry.modelcontextprotocol.io/) as `io.github.Aricept094/negaresh`. The command is the same everywhere:

```
uvx negaresh serve
```

### Claude Code (plugin)

The plugin installs the skill. It starts no server: when a check is needed, the skill runs `uvx --from "negaresh>=0.4.11" negaresh check` or `… validate`, which exits as soon as it is done. The version floor makes uv fetch a CLI that includes the reviewed rule set and spelling corrections. In Claude Code:

```
/plugin marketplace add Aricept094/negaresh
/plugin install negaresh@negaresh
```

Or from a terminal:

```bash
claude plugin marketplace add Aricept094/negaresh
```

```bash
claude plugin install negaresh@negaresh
```

If you want the MCP tools in every session instead, add the server yourself (it then runs for as long as each session is open):

```bash
claude mcp add negaresh -- uvx negaresh serve
```

### Claude Desktop

Add the server to `claude_desktop_config.json` (Settings → Developer → Edit Config) and restart the app:

```json
{
  "mcpServers": {
    "negaresh": {
      "command": "uvx",
      "args": ["negaresh", "serve"]
    }
  }
}
```

For the skill, upload `negaresh-skill.zip` from the [latest release](https://github.com/Aricept094/negaresh/releases/latest) under Settings → Capabilities → Skills.

### Claude.ai

Upload `negaresh-skill.zip` from the [latest release](https://github.com/Aricept094/negaresh/releases/latest) under Settings → Capabilities → Skills. The skill works without the server.

### ChatGPT

Two ways, both in [clients/chatgpt](https://github.com/Aricept094/negaresh/blob/main/clients/chatgpt/README.md): an MCP connector in developer mode (run the server with `--http` behind an HTTPS tunnel), or a custom GPT with the rule files as knowledge.

### Codex CLI

```bash
codex mcp add negaresh -- uvx negaresh serve
```

For the skill, copy `skills/negaresh` to `~/.codex/skills/negaresh`.

### Gemini CLI

```bash
gemini extensions install https://github.com/Aricept094/negaresh
```

### Cursor

[Install in Cursor](cursor://anysphere.cursor-deeplink/mcp/install?name=negaresh&config=eyJjb21tYW5kIjoidXZ4IiwiYXJncyI6WyJuZWdhcmVzaCIsInNlcnZlIl19), or add the JSON block above to `~/.cursor/mcp.json`.

### VS Code

[Install in VS Code](https://insiders.vscode.dev/redirect/mcp/install?name=negaresh&config=%7B%22command%22%3A%22uvx%22%2C%22args%22%3A%5B%22negaresh%22%2C%22serve%22%5D%7D), or:

```bash
code --add-mcp "{\"name\":\"negaresh\",\"command\":\"uvx\",\"args\":[\"negaresh\",\"serve\"]}"
```

### Any other MCP client

- stdio: `uvx negaresh serve`
- Streamable HTTP: `uvx negaresh serve --http --port 8000`, then connect to `http://127.0.0.1:8000/mcp`. Use `--allowed-host <name>` for a proxy or tunnel host.
- With pip: `pip install negaresh`, then `negaresh serve`.
- Development version from GitHub: `uvx --from git+https://github.com/Aricept094/negaresh negaresh serve`.

### Skill only (any client that reads Agent Skills)

The skill is a standard `SKILL.md` folder: [`skills/negaresh`](https://github.com/Aricept094/negaresh/tree/main/skills/negaresh). Copy it into the client's skills folder (`~/.claude/skills/`, `~/.codex/skills/`, or the client's own location).

### Rule set only

- `corpus/rules/*.json`: the rules as JSON (one array per category).
- `docs/RULEBOOK.md`: the full rule book in Persian.
- `corpus/lexicon/`: variant spellings, listed expressions and sentence-shape patterns.

## MCP tools

| Tool | Use |
| --- | --- |
| `search_rules` | Find rules by Persian or English words. |
| `get_rule` | One rule in full. |
| `get_profile` | Conventions for a kind of text (academic, journalistic, literary, ...). |
| `check_mechanics` | Checks M01 to M16. It returns findings with exact offsets, candidate patches, and a low-risk `auto_patch_set`. |
| `validate_patches` | Checks that a set of edits applies cleanly and leaves URLs, code and other protected text unchanged. |
| `search`, `fetch` | Over HTTP only: the search-and-read pair that ChatGPT connectors use. |

Pass both fields from `check_mechanics.data.validation_context` to `validate_patches` alongside the patches. HTTP clients also send the exact checked chunk as `original_text`. The stdio server can reuse up to eight checked revisions. Quoted material can generate review findings, but automatic patches leave it intact.

All tools are read-only. The server stores no text on disk. Each call takes up to 12,000 Unicode code points.

## Command line

```bash
negaresh doctor
```

The diagnostic output includes the installed package, corpus, and mechanics revisions. `negaresh doctor`, `negaresh corpus-info`, and the MCP `get_profile` summary report rule counts by review status and evidence class.

```bash
negaresh check draft.txt --profile academic
```

For names, quoted passages, or other protected text, pass `--protect spans.json` to `check`. The file contains a JSON list such as `[{"locator":{"text":"نام دقیق"},"kind":"name"}]`. Offsets and locators refer to the full input file. For a long document, add `--chunked`. Chunking prefers whole paragraphs with LF or CRLF line endings. The checker scans the original document once, then reports findings in chunks. Findings that cross a chunk boundary or need an edit at a protected artificial edge appear in `spanning_findings` with document-relative offsets. The result reports `truncated`, `findings_omitted`, and `auto_patch_set_omitted` for the whole document. If findings are omitted inside a chunk, use a smaller `--chunk-size`. If many findings fall on artificial edges, try a larger chunk size to reduce the number of splits. Save the returned `document_revision` and `protected_spans`. Each item in `chunks` gives its original document offsets, exact `original_text`, and the usual `check` result with chunk-relative offsets. Use each item’s text and validation context together when validating its edits. Fragments of an oversized quote or code block are protected through validation. Markdown link destinations and reference identifiers, including footnote identifiers, are preserved even when the definition is in another chunk. The visible link text and footnote prose remain editable. A complete YAML metadata block at the beginning of a Markdown document is also protected. HTML tags, attributes, and comments are protected along with the contents of HTML code, preformatted, script, and style blocks. The checker also preserves dollar-delimited formulas, Pandoc citation keys and explicit anchor attributes. Simple Markdown headings are preserved when a same-file link relies on their generated anchor.

```bash
negaresh validate draft.txt patches.json --out revised.txt
```

Before saving, the CLI checks whether the destination was created, removed, or modified during validation. For an in-place save, use the source path as `--out`. The CLI also checks that its bytes still match the original it validated.

Existing tabs are protected as separators, including tabs before punctuation and tabs that mark empty cells at the end of a row. Text beside them remains editable.

For Markdown pipe tables with a matching header and alignment row, validation keeps each separator at its original cell boundary and preserves leading and trailing pipes and alignment. It also rejects edits that pull the following paragraph into the table. You can still edit cell contents.

In Markdown prose, validation preserves explicit line breaks written with two or more trailing spaces or an unescaped backslash.

An initial UTF-8 byte-order mark is preserved. It occupies the first code-point offset and leaves first-line Markdown recognition intact.

The checker validates its automatic patch set before returning it, including the combined set for a chunked document. Changes it withholds from that set are flagged for review.

For edits saved after a check, put `text_revision` and `protected_spans` from its `data.validation_context` in `patches.json` alongside `patches`. A change anywhere in the draft then fails validation. A bare list validates against the file supplied at invocation.

The CLI rejects duplicate field names in patch plans and protected-span JSON files.

For a chunked document, use the same validate command with a JSON object containing the saved `document_revision`, `protected_spans` and a `chunks` list. For each chunk you edit, copy its `start`, `end`, and `check.validation_context` (as `validation_context`) and add a `patches` list containing the edits you reviewed. Omit untouched chunks. The command checks the whole document revision, validates the selected edits together, and writes the rebuilt document only after all checks pass. Saved chunk offsets remain usable after chunking changes if the original text and protection context still match.

To apply a reviewed `candidate_patch` from `spanning_findings`, add it to the plan’s `document_patches` list with a unique `patch_id`. Keep its document-relative offsets. Use `"chunks": []` if all your edits are in `document_patches`. Validation checks the document patches together with any chunk patches for overlap and protected text.

Validation also rechecks Markdown link structure after combining edits. It allows edits to visible labels and image descriptions, and rejects edits that detach a destination or change an existing link into an image or vice versa. Introducing an earlier reference definition also fails when it changes an existing link’s destination or title. Validation also rejects edits that redirect a generated heading anchor or add a duplicate definition for an existing footnote ID.

In a Markdown footnote, you can revise the note’s prose. Validation rejects changing the indentation or blank separator in a way that moves existing text between the note and the document body.

Validation also checks that closed Markdown code fences keep their boundaries and indentation after adjacent prose edits.

```bash
negaresh search "نیم‌فاصله می"
```

For a broad topic, add the sentence you are editing so search can rank more specific rules. MCP clients can pass the same sentence as `context_text` to `search_rules`. Use `--profile`, `--category`, or `--limit` to set the register, restrict the rule category, or cap the result count. Use a rule ID on its own or cite one or more rule IDs in a question. Search returns the cited rules in the order you mention them. You can also paste a punctuation mark or an invisible character such as a half-space on its own, or quote it in a question such as «؛» را کجا بگذارم؟

You can paste a rule title, alias, or example inside quotation marks, as in `«نامه   رسید.»`. Search accepts Arabic keyboard forms of ک and ی in titles and aliases. It preserves the letters and internal spacing of examples.

Search for a listed spelling on its own or ask a spelling question such as `در نام این گیاه «انقوزه» یا «انغوزه» را بنویسم؟`. The CLI and `search_rules` include matching table entries, their sources, and any notes about accepted uses or differences between sources.

```bash
negaresh search "نشانه گذاری" --context "نامه   رسید." --category punctuation --limit 3
```

```bash
negaresh rule ORT-002
```

```bash
negaresh profile academic
```

Each command prints the same JSON as the matching MCP tool, runs once and exits. `validate` takes the exact text you checked and a JSON file with a list of patches (or `{"patches": [...], "protected_spans": [...]}`), and writes the revised text only when every patch is valid.

## Rule families

| Prefix | Family | Main sources |
| --- | --- | --- |
| ORT | Orthography and spacing | Academy «دستور خطّ فارسی» (1401) |
| GRM | Grammar, word order, tense and mood | Anvari and Ahmadi-Givi 1 and 2, Arzhang, Samiee, corpus studies |
| USG | Usage and calques | The three grammars, Samiee |
| STY | Style and sentence building | Samiee, editorial synthesis, translation studies |
| PUN | Punctuation and characters | Samiee |
| TRM | Numbers, dates, citations, notes, names | Samiee, Arzhang, Anvari and Ahmadi-Givi 2 |
| INT | Meaning preservation | Samiee, editorial synthesis |
| DSC | Paragraphs and discourse | Samiee, Anvari and Ahmadi-Givi 2 |

Each rule has a severity (`error`, `convention`, `advisory`), an evidence class, and a review status. `sourced` rules cite the supporting sources. `editorial_synthesis` rules reflect editorial judgment and may cite sources for context. Rules marked `draft` are pending editorial review.

## Edit the rules

1. Edit the JSON in `corpus/rules/`.
2. Run `python tools/build.py`. It validates the corpus and regenerates the bundle, the skill references and the rule book.
3. Run `pytest`.

When changing writing instructions, compare outputs with the [Persian writing evaluation briefs](docs/PERSIAN_WRITING_EVAL.md). Check meaning and attribution separately from reader preference.

Do not edit generated files: `src/negaresh/data/corpus.json`, `skills/negaresh/references/rules-*.md`, `docs/RULEBOOK.md`.

Run `python tools/build.py --check` to verify the generated files. For a release, commit the intended changes, then run `python tools/package.py`. It builds the wheel and archives from the committed snapshot at `HEAD`.

<!-- mcp-name: io.github.Aricept094/negaresh -->

## Limits

- The mechanical checker sees characters, listed expressions and a few sentence shapes. No finding does not mean that the prose is natural. Sentence and paragraph rebuilding is done by the model with the rules.
- The «می» half-space check uses a closed list of verb stems.

## Licence

MIT. See [LICENSE](https://github.com/Aricept094/negaresh/blob/main/LICENSE).
