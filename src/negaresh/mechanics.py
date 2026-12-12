"""Bounded mechanical checks (M01-M16).

Offsets are Unicode code points in logical order, end exclusive. The input
text is never modified. Every patch is a candidate for review.
"""

from __future__ import annotations

import re
import unicodedata
from bisect import bisect_left, bisect_right
from collections.abc import Iterator
from typing import Any

from .corpus import Corpus, load
from .markdown import (
    CITATION_KEY, FOOTNOTE_MARKER, LIST_FENCE_OPENER, MATH_DELIMITERS, PANDOC_ATTRIBUTES,
    CodeFence, FootnoteRegion, MarkdownStructure,
    footnote_body, footnote_region, front_matter_end, linked_headings, list_fence_end, markdown_hard_breaks,
    markdown_tables, protected_links,
)
from .patches import ProtectedRanges, checked_revision, validated_automatic_ids
from .textutil import ARABIC_DIGITS, DIACRITICS, LETTER_CLASS, NON_JOINING, PERSIAN_DIGITS, ZWNJ, is_persian_letter

MECHANICS_VERSION = "4"
MAX_FINDINGS = 200
MAX_AUTO_PATCHES = 256  # validate_patches accepts at most 256 patches
DEFAULT_PATCH_CHECKS = {"M01", "M02", "M06", "M07"}

L = LETTER_CLASS
# Scan block openers before inline literals. A fence closes only on a line
# containing the same marker, at least as long as its opener.
_HTML_ATTRIBUTES = r"""(?:[^<>"']|"[^"]*"|'[^']*')*"""
_HTML_MARKUP = (
    rf"(?P<html_markup><!--.*?-->"
    rf"|(?i:<(?P<html_literal>code|pre|script|style)(?=[\s>]){_HTML_ATTRIBUTES}(?<!/)>"
    rf".*?</(?P=html_literal)\s*>)"
    rf"|</?[A-Za-z][A-Za-z0-9:-]*(?=[\s/>]){_HTML_ATTRIBUTES}>)"
)
_PROTECT_RE = re.compile(
    r"^ {0,3}(?P<bt>`{3,})(?!`)[^`\n]*(?=\n|\Z).*?(?:(?P<bt_close>^ {0,3}(?P=bt)`*)[ \t]*\r?$|\Z)"
    r"|^ {0,3}(?P<tilde>~{3,})(?!~)[^\n]*(?=\n|\Z).*?(?:(?P<tilde_close>^ {0,3}(?P=tilde)~*)[ \t]*\r?$|\Z)"
    rf"|{LIST_FENCE_OPENER}"
    rf"|(?P<footnote>{FOOTNOTE_MARKER})"
    r"|^ {0,3}>[^\n]*(?:\n(?![ \t]*\r?$| {0,3}(?:[#>`~]|[-+*] |\d+[.)] ))[^\n]+)*"
    rf"|{_HTML_MARKUP}"
    rf"|{MATH_DELIMITERS}"
    rf"|{PANDOC_ATTRIBUTES}|(?P<citation>{CITATION_KEY})"
    r"|~~~.*?~~~|(?<!`)(?P<ticks>`+)(?!`)(?:(?!\n[ \t\r]*\n).)+?(?<!`)(?P=ticks)(?!`)|^(?: {4}|\t)[^\n]*|https?://[^\s<>«»]+|www\.[^\s<>«»]+"
    r"|(?<![\w.+-])[\w.+-]+@[\w-]+\.[\w.-]+",
    re.S | re.M,
)

# Closed-class verb stems authored for this project (not taken from any word list).
_PRESENT = (
    "کن شو رو آی گوی دار خواه توان دان بین ده گیر آور بر خور زن نویس خوان ساز مان رس گذار گذر کش یاب پرس "
    "شناس فهم افت ایست نشین خیز پذیر فرست آموز کوش جوی خر فروش ریز سوز دو پر شکن بند گشای نمای افزای کاه "
    "خند گری ترس جنگ چرخ گرد پوش شوی پز بخش سنج انجام نام رسان گذران کشان بای شای ارز پرداز انداز اندیش "
    "باش شنو میر آفرین آزمای آمیز انگیز باز پیوند تاب تراش جه چین خواب دوز ران روی زای سپار ستای شمار فشار کار گزین گنج لرز نگر ورز"
).split()
_PAST = (
    "کرد شد رفت آمد گفت داشت خواست توانست دانست دید داد گرفت آورد برد خورد زد نوشت خواند ساخت ماند رسید "
    "گذاشت گذشت کشید یافت پرسید شناخت فهمید افتاد ایستاد نشست خاست پذیرفت فرستاد آموخت کوشید جست خرید "
    "فروخت ریخت سوخت دوید پرید شکست بست گشود نمود افزود کاست خندید گریست ترسید جنگید چرخید گشت پوشید شست "
    "پخت بخشید سنجید انجامید نامید رساند گذراند کشاند بود بایست شایست ارزید پرداخت انداخت اندیشید آفرید آزمود "
    "شنید مرد آمیخت انگیخت باخت پیوست تابید تراشید جهید چید خوابید دوخت راند رویید زاد سپرد ستود شمرد فشرد کاشت گزید گنجید لرزید نگریست ورزید"
).split()
_VERB_REST = (
    "(?:(?:" + "|".join(sorted(_PRESENT, key=len, reverse=True)) + ")(?:یم|ید|ند|م|ی|د)"
    "|(?:" + "|".join(sorted(_PAST, key=len, reverse=True)) + ")(?:یم|ید|ند|م|ی)?"
    "|توان)"
)
_ZWNJ_SPACE_SUFFIX_RE = re.compile(r"([ \t]+)(ها|تر)")
_MI_SPACE_RE = re.compile(rf"(?<![{L}{ZWNJ}])((?:بر|در|باز|فرا|فرو)?ن?می) (?={_VERB_REST}(?![{L}{ZWNJ}]))")
_MI_JOINED_RE = re.compile(rf"(?<![{L}{ZWNJ}])((?:بر|در|باز|فرا|فرو)?ن?می)(?={_VERB_REST}(?![{L}{ZWNJ}]))")
_HA_RE = re.compile(rf"([{L}]) (ها(?:ی(?:ی|م|ت|ش|مان|تان|شان)?)?)(?![{L}{ZWNJ}])")
_TARIN_RE = re.compile(rf"([{L}]) (ترین|تر)(?![{L}{ZWNJ}])")

_CONTROL_NAMES = {
    "‎": "LEFT-TO-RIGHT MARK", "‏": "RIGHT-TO-LEFT MARK", "‪": "LRE", "‫": "RLE",
    "‬": "PDF", "‭": "LRO", "‮": "RLO", "⁦": "LRI", "⁧": "RLI", "⁨": "FSI",
    "⁩": "PDI", "﻿": "BYTE ORDER MARK", "­": "SOFT HYPHEN", " ": "NO-BREAK SPACE",
    "‍": "ZERO WIDTH JOINER", "​": "ZERO WIDTH SPACE", "\u061C": "ARABIC LETTER MARK",
}
# Words that start like «می» + verb stem but are nouns; never flag them as a joined «می».
_MI_NOUNS = tuple("میدان میان میز میوه میراث میل میهن میخ مینو میش میکروب میلیون میلی میزان میگو میهمان مینا میرا میراب".split())
# Letters of other Arabic-script languages (Urdu, Kurdish, Sindhi, Pashto ...) that do not belong in Persian.
# A target is given only where the letter is a common look-alike of a Persian letter.
_FOREIGN_LETTERS = {
    "\u06BE": "ه", "\u06C1": "ه", "\u06D5": "ه", "\u06D2": "ی", "\u06CD": "ی", "\u06D0": "ی", "\u06AA": "ک",
    "\u06A4": None, "\u0679": None, "\u0688": None, "\u0691": None, "\u06BA": None, "\u06C6": None,
    "\u06CE": None, "\u06B5": None, "\u0695": None, "\u0692": None, "\u067B": None, "\u0680": None,
    "\u067A": None, "\u067F": None, "\u06A6": None, "\u0684": None, "\u0683": None, "\u0687": None,
}
_UNITS = ("کیلوگرم کیلومتر کیلووات کیلو میلی\u200cمتر میلی\u200cگرم میلی\u200cلیتر سانتی\u200cمتر سانت متر گرم لیتر "
          "تن ساعت دقیقه ثانیه روز هفته ماه سال درصد تومان ریال دلار یورو نفر برابر مورد عدد").split()
_UNIT_RE = re.compile(rf"([{PERSIAN_DIGITS}])(?=(?:{'|'.join(_UNITS)})(?![{L}{ZWNJ}]))")
_ASCII_DIGITS = "0123456789"
_DECIMAL_DIGITS = PERSIAN_DIGITS + ARABIC_DIGITS + _ASCII_DIGITS
_NUMBER_DIRECTION = "\u061c\u200e\u200f"
_NUMBER_TOKEN = re.compile(
    rf"[{_DECIMAL_DIGITS}]+(?:[{_NUMBER_DIRECTION}]*[,.،٫٬][{_NUMBER_DIRECTION}]*[{_DECIMAL_DIGITS}]+)*"
)
_DROP_NUMBER_DIRECTION = str.maketrans("", "", _NUMBER_DIRECTION)
_ARABIC_TO_PERSIAN = str.maketrans(ARABIC_DIGITS, PERSIAN_DIGITS)
_LATIN_PERCENT = re.compile(r"[ \u00a0\u202f]*%")
_SPACED_PERSIAN_PERCENT = re.compile(r"[ \t]+٪")
_RIGHT_OPERAND = re.compile(
    rf"[ \t\u00a0\u202f]*(?:\([ \t]*)*(?:[+−-][ \t]*)?"
    rf"(?:(?P<number>[{_DECIMAL_DIGITS}])"
    rf"|(?P<variable>[A-Za-zΑ-Ωα-ω_][A-Za-zΑ-Ωα-ω_0-9]*)(?!\w)"
    rf"|[{L}][{L}{DIACRITICS}{ZWNJ}{_DECIMAL_DIGITS}_]*(?!\w))"
)
_EQUATION_PREFIX = re.compile(r"(?:[=<>≤≥≠]|(?<!\w)(?:باقی[‌ \t]*مانده|پیمانه)[ٔ‌ی]*)[ \t]*$")
_EQUATION_SUFFIX = re.compile(r"[ \t]*(?:(?P<operator>[=<>≤≥≠+*/^×÷−]|-(?=[ \t]*[\w(]))|[()])")
_LEFT_OPERAND = re.compile(rf"[{_DECIMAL_DIGITS}](?:[ \t]+|[ \t]*[%×÷*/=^][ \t]*)$")
_SPACED_DOTS = re.compile(r"[ \t]*\.")
_NUMERIC_LABEL = re.compile(
    r"(?<!\w)(?:تاریخ|نسخ[هۀ]|ویرایش|فصل|بخش|جدول|شکل|بند|ماد[هۀ]|"
    r"build|version|ver\.|release|serial(?:[ \t]+number)?|"
    r"(?:شمار[هۀ]|شناس[هۀ]|[کك]د)(?:[ٔ‌یي]*[ \t]+"
    r"(?:سند|پروند[هۀ]|قرارداد|مرجع|مدرک|سفارش|رهگیری|پیگیری|آزمون|محصول|دستگاه|نمون[هۀ]|ملی|پستی"
    r"|درخواست|مجوز|ثبت|سری[ \t]+ساخت|پروانه|بارنامه|بلیت))?)"
    r"[ٔ‌یي]*[ \t]*:?[ \t]*(?:[+−-][ \t]*)?$", re.IGNORECASE,
)
_BIDI_EMBED = "\u202A\u202B\u202D\u202E"
_BIDI_ISOLATE = "\u2066\u2067\u2068"
_AR_ONLY = re.compile("[ةىأإ\u064B-\u0652]|(?<![\u0622-\u06CC])ال(?=[\u0622-\u06CC])")
_AR_PERSIAN_ONLY = re.compile("[پچژگ]")
_PAIRS = {"(": ")", "«": "»", "[": "]", "{": "}"}
_QUOTE_MARKS = re.compile(r'["«»“”‘’]')
_STYLE_QUOTE_MARKS = re.compile(r'["“”‘’]')


def _literal_spans(
    text: str, pos: int = 0, *, footnotes: dict[int, FootnoteRegion] | None = None,
    code_fences: dict[int, CodeFence],
) -> list[tuple[int, int, str]]:
    spans = []
    while match := _PROTECT_RE.search(text, pos):
        pos = match.end()
        if match["footnote"] is not None:
            if footnotes is not None:
                body, local, original, pos = footnote_body(text, pos)
                footnotes[match.start("label") - 1] = footnote_region(text, match.end(), pos)
                nested_fences: dict[int, CodeFence] = {}
                for start, end, kind in _literal_spans(body, code_fences=nested_fences):
                    if end == len(body) and pos < len(text) and body[end - 1] == "\n":
                        end -= 1  # the line break still separates the trailing prose
                    first = bisect_right(local, start) - 1
                    last = bisect_right(local, end - 1) - 1
                    spans.append((original[first] + start - local[first],
                                  original[last] + end - local[last], kind))
                for opener, fence in nested_fences.items():
                    first = bisect_right(local, opener) - 1
                    last = bisect_right(local, fence.end - 1) - 1
                    code_fences[original[first] + opener - local[first]] = CodeFence(
                        original[last] + fence.end - local[last], fence.indent,
                    )
            continue
        if match["list_prefix"] is not None:
            marker = match["list_ticks"] or match["list_tildes"]
            indent = len(match["list_prefix"].expandtabs(4))
            pos, closing = list_fence_end(text, pos, indent, marker)
            if closing is not None:
                opener = match.start("list_ticks" if match["list_ticks"] else "list_tildes")
                code_fences[opener] = CodeFence(closing, indent)
        if match["bt_close"] is not None or match["tilde_close"] is not None:
            opener_group = "bt" if match["bt_close"] is not None else "tilde"
            opener = match.start(opener_group)
            code_fences[opener] = CodeFence(match.end(opener_group + "_close"), opener - match.start())
        kind = "html_markup" if match["html_markup"] else "markdown_citation" if match["citation"] else "auto"
        spans.append((match.start(), pos, kind))
    return spans


def detect_protected(text: str) -> list[dict[str, Any]]:
    return detect_protected_with_structure(text)[0]


def detect_protected_with_structure(text: str) -> tuple[list[dict[str, Any]], MarkdownStructure]:
    metadata_end = front_matter_end(text)
    has_bom = text.startswith("\ufeff")
    # Treat the BOM as preceding the first Markdown line while keeping every
    # index in the original text. Check the original for opening front matter.
    markup = "\n" + text[1:] if has_bom else text
    footnotes: dict[int, FootnoteRegion] = {}
    code_fences: dict[int, CodeFence] = {}
    spans = _literal_spans(markup, metadata_end, footnotes=footnotes, code_fences=code_fences)
    if metadata_end:
        spans.insert(0, (0, metadata_end, "markdown_metadata"))
    elif has_bom:
        spans.insert(0, (0, 1, "utf8_bom"))
    literals = [(a, b) for a, b, _ in spans]
    link_regions, fragments, footnote_counts = protected_links(
        markup, literals, [a for a, _, kind in spans if kind == "markdown_citation"],
    )
    links = [(link.start, link.end) for link in link_regions]
    headings, heading_targets = linked_headings(markup, literals, links, fragments)
    table_spans, table_rows = markdown_tables(markup, literals)
    hard_breaks = markdown_hard_breaks(markup, literals, table_rows)
    merged: list[tuple[int, int, str]] = []
    spans.extend((a, b, "markdown_link") for a, b in links)
    spans.extend((a, b, "markdown_heading") for a, b in headings)
    spans.extend((a, b, "markdown_table") for a, b in table_spans)
    spans.extend((a, b, "markdown_hard_break") for a, b in hard_breaks)
    spans.extend((m.start(), m.end(), "tab_separator") for m in re.finditer(r"\t+", text))
    for start, end, kind in sorted(spans):
        if merged and start < merged[-1][1]:
            left, right, previous_kind = merged[-1]
            if previous_kind != "markdown_heading" and kind in {"markdown_heading", "markdown_link"}:
                previous_kind = kind
            merged[-1] = left, max(end, right), previous_kind
        else:
            merged.append((start, end, kind))
    return ([{"start": start, "end": end, "kind": kind} for start, end, kind in merged],
            MarkdownStructure(link_regions, heading_targets, footnote_counts, footnotes, code_fences, table_rows, hard_breaks))


def _escaped_double_quote(text: str, pos: int) -> bool:
    start = pos
    while start > 0 and text[start - 1] == "\\":
        start -= 1
    return (pos - start) % 2 == 1


def _is_measurement_mark(text: str, pos: int) -> bool:
    return pos > 0 and text[pos] == '"' and text[pos - 1].isdecimal()


def _scan_quotes(
    text: str, detected: list[dict[str, Any]],
    protected: list[dict[str, Any]] | None = None,
    *, ignored_openers: set[int] | None = None,
) -> tuple[list[tuple[int, int]], dict[int, tuple[int, int | None]]]:
    """Return outer ranges and a map from each paired mark to its partner and parent opener."""
    closers = {"«": "»", "“": "”", "‘": "’", '"': '"'}
    stack: list[tuple[str, int]] = []
    pairs: dict[int, tuple[int, int | None]] = {}
    ranges: list[tuple[int, int]] = []
    spans = []
    for sp in detected:
        left, right = sp["start"], sp["end"]
        if text.startswith(("http://", "https://", "www."), left):
            # A closing prose quotation mark can sit immediately after the URL.
            while right > left and text[right - 1] in {'"', "”", "’"}:
                right -= 1
        spans.append((left, right))
    span_index = 0
    for mark in _QUOTE_MARKS.finditer(text):
        i, ch = mark.start(), mark[0]
        while span_index < len(spans) and spans[span_index][1] <= i:
            span_index += 1
        if span_index < len(spans) and spans[span_index][0] <= i:
            continue
        if ignored_openers and i in ignored_openers:
            continue
        if ch == '"' and _escaped_double_quote(text, i):
            continue
        if ch == "’" and i and i + 1 < len(text) and text[i - 1].isalpha() and text[i + 1].isalpha():
            continue
        if stack and ch == stack[-1][0]:
            _, start = stack.pop()
            parent = stack[-1][1] if stack else None
            pairs[start] = i, parent
            pairs[i] = start, parent
            if parent is None:
                ranges.append((start, i + 1))
        elif ch in closers and not _is_measurement_mark(text, i):
            stack.append((closers[ch], i))
    if stack:
        if protected:
            boundaries = ProtectedRanges(protected)
            unmatched = {start for _, start in stack if boundaries.touched(text, start, start + 1)}
            if unmatched:
                # Keep paired quotes even when one delimiter is protected.
                # An unmatched mark inside a protected identifier is literal.
                return _scan_quotes(text, detected, ignored_openers=unmatched)
        ranges.append((stack[0][1], len(text)))
    return ranges, pairs


def _quote_ranges(
    text: str, detected: list[dict[str, Any]], protected: list[dict[str, Any]] | None = None,
) -> list[tuple[int, int]]:
    return _scan_quotes(text, detected, protected)[0]


def _prose_only(text: str, protected: list[dict[str, Any]]) -> str:
    """Keep offsets and line breaks while excluding literals from surrounding prose checks."""
    if not protected:
        return text
    parts: list[str] = []
    pos = 0
    for span in sorted(protected, key=lambda sp: sp["start"]):
        start, end = max(span["start"], pos), span["end"]
        if start < end:
            parts.extend((text[pos:start], re.sub(r"[^\r\n]", "\x00", text[start:end])))
            pos = end
    return "".join([*parts, text[pos:]])


class _Collector:
    def __init__(self, text: str, protected: list[dict[str, Any]], patch_checks: set[str], off: set[str],
                 quotes: list[tuple[int, int]]):
        self.text = text
        self.protected = ProtectedRanges(protected)
        self.patch_checks = patch_checks
        self.off = off
        self.prose = _prose_only(text, protected)
        self.near_letters: tuple[list[str], list[str]] | None = None
        self.quotes = quotes
        self.quote_ends = [end for _, end in self.quotes]
        self.items: list[dict[str, Any]] = []

    def letter_near(self, i: int, step: int) -> str:
        if not 0 <= i < len(self.text):
            return ""
        if self.near_letters is None:
            self.near_letters = _near_tables(self.prose)
        before, after = self.near_letters
        return before[i] if step < 0 else after[i]

    def _is_protected(self, start: int, end: int, after: str | None = None) -> bool:
        return self.protected.touched(self.text, start, end, after) is not None

    def add(self, check: str, start: int, end: int, message: str, *, after: str | None = None,
            severity: str = "convention", action_class: str = "mechanical", force_flag: bool = False,
            rule_ids: list[str] | None = None) -> None:
        if check in self.off or self._is_protected(start, end):
            return
        if after is not None and self._is_protected(start, end, after):
            force_flag = True  # the fix would join text onto a URL or code: offer it, never apply it
        quote = bisect_right(self.quote_ends, start)
        if quote < len(self.quotes) and self.quotes[quote][0] < end:
            force_flag = True
        before = self.text[start:end]
        patch = None
        if end - start > 200:
            after, force_flag = None, True
            before = before[:100] + "…" + before[-50:]
        if after is not None and after != before:
            patch = {"start": start, "end": end, "before": before, "after": after}
        action = "patch" if patch and check in self.patch_checks and not force_flag else "flag"
        self.items.append({
            "check": check, "start": start, "end": end, "text": before, "severity": severity,
            "action": action, "action_class": action_class, "message": message, "candidate_patch": patch,
        })
        if rule_ids:
            self.items[-1]["rule_ids_override"] = rule_ids


def _letter_segments(text: str) -> Iterator[tuple[re.Match[str], int, int, bool]]:
    """Yield Arabic-form letters with their original sentence or guillemet bounds."""
    letters = re.finditer("[يكى]", text)
    if (letter := next(letters, None)) is None:
        return
    sentence_starts, sentence_ends, quote_marks, closers = [-1], [], [], []
    for mark in re.finditer(r"[«».!؟\n:]", text):
        if mark[0] in "«»":
            quote_marks.append(mark.start())
            if mark[0] == "»":
                closers.append(mark.start())
        else:
            sentence_starts.append(mark.start())
            if mark[0] != ":":
                sentence_ends.append(mark.start())
    sentence_ends.append(len(text))
    closers.append(len(text))
    while letter is not None:
        at = letter.start()
        quote = bisect_left(quote_marks, at)
        if quote and text[quote_marks[quote - 1]] == "«":
            yield letter, quote_marks[quote - 1], closers[bisect_left(closers, at)], True
        else:
            start = sentence_starts[bisect_left(sentence_starts, at) - 1] + 1
            yield letter, start, sentence_ends[bisect_left(sentence_ends, at)], False
        letter = next(letters, None)


def _near_tables(text: str) -> tuple[list[str], list[str]]:
    """For each position, the nearest letter at or before it and at or after it (one linear pass each way)."""
    n = len(text)
    before, after = [""] * n, [""] * n
    last = ""
    for j, ch in enumerate(text):
        if ch.isalpha():
            last = ch
        before[j] = last
    last = ""
    for j in range(n - 1, -1, -1):
        if text[j].isalpha():
            last = text[j]
        after[j] = last
    return before, after


def _is_latin(ch: str) -> bool:
    return bool(ch) and ch.isascii() and ch.isalpha()


def _looks_arabic(segment: str) -> bool:
    return bool(_AR_ONLY.search(segment)) and not _AR_PERSIAN_ONLY.search(segment)


def _check_letters(c: _Collector) -> None:
    text = c.text
    arabic_seen: dict[tuple[int, int], bool] = {}
    composed_bases = set()
    for m in re.finditer("[\u0621-\u06FF][\u064B-\u065F\u0670]+", text):
        run = m[0]
        nfc = unicodedata.normalize("NFC", run)
        if run[0].isalpha() and nfc != run:
            if nfc[0] != run[0]:
                composed_bases.add(m.start())
            c.add("M02", m.start(), m.end(),
                  f"صورت یکسان‌شدهٔ حرف و نشانه‌های آن «{nfc}» است (NFC)", after=nfc)
    for m, s, e, quoted in _letter_segments(c.prose):
        if m.start() in composed_bases:
            continue  # these letters participate in a different NFC letter
        ch = m.group()
        target = {"ي": "ی", "ك": "ک", "ى": "ی"}[ch]
        if (s, e) not in arabic_seen:
            arabic_seen[(s, e)] = _looks_arabic(c.prose[s:e])
        cited = (quoted and e - s <= 40) or "عربی" in c.prose[max(0, m.start() - 40): m.end() + 40]
        if arabic_seen[(s, e)] or cited:
            c.add("M01", m.start(), m.end(),
                  f"حرف عربی «{ch}» در عبارتی که عربی به نظر می‌رسد یا نقل شده است؛ اگر نقل عربی است تغییر ندهید",
                  after=target, severity="advisory", force_flag=True)
        else:
            c.add("M01", m.start(), m.end(), f"حرف عربی «{ch}» در متن فارسی", after=target, force_flag=(ch == "ى"))
    for m in re.finditer("[" + "".join(_FOREIGN_LETTERS) + "]", text):
        ch = m.group()
        target = _FOREIGN_LETTERS[ch]
        msg = f"حرف «{ch}» (U+{ord(ch):04X}) از الفبای زبان دیگری است (اردو، کردی، ...) و در فارسی به کار نمی‌رود"
        c.add("M01", m.start(), m.end(), msg + (f"؛ صورت فارسی: «{target}»" if target else ""),
              after=target, force_flag=True)
    for m in re.finditer("[\uFB50-\uFDFF\uFE70-\uFEFC]+", text):
        run = m.group()
        normalized = unicodedata.normalize("NFKC", run)
        if normalized == run:
            continue
        forms = [unicodedata.normalize("NFKC", ch) for ch in run]
        plain_letters = all(
            (ch != form and len(form) == 1 and form.isalpha()) or "\uFEF5" <= ch <= "\uFEFC"
            for ch, form in zip(run, forms)
        )
        if plain_letters:
            c.add("M02", m.start(), m.end(), "نویسهٔ شکل نمایشی (Presentation Form) به‌جای حرف اصلی",
                  after=normalized)
        else:
            c.add("M02", m.start(), m.end(),
                  "نویسهٔ ترکیبی یا نمادین (مانند ﷺ، ﷼ یا حرکت جدا)؛ اگر عمدی است تغییر ندهید",
                  after=normalized, severity="advisory", force_flag=True)


def _numeric_separators(run: str) -> str | None:
    """Return a value-preserving spelling for a documented number pattern."""
    first = re.split(r"[,.،٫٬]", run, maxsplit=1)[0]
    if len(first) > 1 and first.startswith("۰"):
        return None  # may be an identifier
    decimal = "٫" if "٫" in run else "." if run.count(".") == 1 else None
    if decimal:
        if run.count(decimal) != 1:
            return None
        integer, fraction = run.split(decimal)
        if not fraction.isdecimal():
            return None
        if decimal == "." and integer.isdecimal() and integer != "۰" and len(integer) <= 3 and len(fraction) == 3:
            return None  # ۱.۲۳۴ may have either a decimal or a group separator
    else:
        integer, fraction = run, ""
    parts = re.split(r"[,.،٬]", integer)
    if "." in integer and decimal != "٫":
        return None  # multiple dots may be an edition, date, or component number
    if len(parts) > 1:
        if first == "۰" or len(first) > 3 or any(len(part) != 3 for part in parts[1:]):
            return None
        if len(set(re.findall(r"[,.،٬]", integer))) > 1:
            return None  # distinguish grouping from punctuation between values
        if len(parts) == 2 and not decimal and "٬" not in integer:
            return None  # a lone comma can be a decimal marker or list separator
    return "٬".join(parts) + ("٫" + fraction if fraction else "")


def _number_runs(text: str) -> Iterator[tuple[re.Match[str], int]]:
    for m in _NUMBER_TOKEN.finditer(text):
        run = m[0]
        before = text[max(0, m.start() - 48):m.start()].translate(_DROP_NUMBER_DIRECTION)
        after = text[m.end():m.end() + 2]
        if (re.search(r"[A-Za-z_][−-]?$", before) or re.match(r"[-+]?[A-Za-z_]", after) or _NUMERIC_LABEL.search(before)
                or re.search(rf"[{_DECIMAL_DIGITS}][/:–-]$", before)
                or re.match(rf"[/:–-][{_DECIMAL_DIGITS}]", after)
                or run != run.translate(_DROP_NUMBER_DIRECTION)):
            continue  # a technical label, date component or machine-formatted value
        scripts = sum(any(ch in digits for ch in run) for digits in (_ASCII_DIGITS, PERSIAN_DIGITS, ARABIC_DIGITS))
        yield m, scripts


def _check_digit_consistency(c: _Collector, prose: str) -> None:
    if "M03" in c.off:
        return
    latin = None
    has_fa = False
    previous = ""
    scanned = 0
    for m, scripts in _number_runs(prose):
        if scripts != 1:
            continue
        if m[0][0] in PERSIAN_DIGITS:
            has_fa = True
        elif latin is None and m[0][0] in _ASCII_DIGITS:
            previous = next((ch for ch in reversed(prose[scanned:m.start()]) if ch.isalpha()), previous)
            scanned = m.end()
            if not _is_latin(previous):
                latin = m
        if has_fa and latin is not None:
            c.add("M03", latin.start(), latin.end(), "رقم فارسی و لاتین در متن؛ شیوهٔ رقم‌نویسی را یک‌دست کنید",
                  severity="advisory", rule_ids=["PUN-010"])
            return


def _percent_is_operator(text: str, number_start: int, percent_end: int) -> bool:
    operand = _RIGHT_OPERAND.match(text, percent_end)
    if operand is None:
        return False
    variable = operand["variable"]
    suffix = _EQUATION_SUFFIX.match(text, operand.end())
    return (operand["number"] is not None
            or (variable is not None and (len(variable) == 1 or "_" in variable))
            or bool(_EQUATION_PREFIX.search(text, max(0, number_start - 48), number_start))
            or bool(suffix and (variable is not None or suffix["operator"])))


def _check_digits(c: _Collector) -> None:
    if {"M03", "M04"} <= c.off:
        return
    text = c.prose
    for m, scripts in _number_runs(text):
        run = m[0]
        if scripts == 1 and run[0] in PERSIAN_DIGITS:
            spaced = _SPACED_PERSIAN_PERCENT.match(text, m.end())
            if spaced and not _percent_is_operator(text, m.start(), spaced.end()):
                c.add("M04", spaced.start(), spaced.end() - 1, "فاصله پیش از «٪»؛ نشانهٔ درصد بی‌فاصله پس از رقم می‌آید",
                      after="", rule_ids=["PUN-003"])
        if "M03" in c.off:
            continue
        if scripts > 1:
            c.add("M03", m.start(), m.end(), "رقم‌های این عدد از چند شیوه‌اند؛ صورت اصلی را بررسی و رقم‌ها را یک‌دست کنید",
                  severity="advisory", rule_ids=["PUN-010"])
            continue
        if run[0] in ARABIC_DIGITS:
            c.add("M03", m.start(), m.end(), "رقم عربی (U+0660–U+0669) به‌جای رقم فارسی",
                  after=run.translate(_ARABIC_TO_PERSIAN), force_flag=True, rule_ids=["PUN-010"])
            continue
        if run[0] in _ASCII_DIGITS:
            continue
        percent = _LATIN_PERCENT.match(text, m.end())
        if percent and not _percent_is_operator(text, m.start(), percent.end()):
            c.add("M03", percent.start(), percent.end(), "نشانهٔ درصد لاتین «%» با رقم فارسی؛ «٪» بی‌فاصله پس از رقم",
                  after="٪", force_flag=not percent[0].isascii(), rule_ids=["PUN-003"])
        if run.isdecimal():
            continue
        if run.count(".") > 1 and not any(ch in ",،٬٫" for ch in run):
            continue  # dotted dates, versions and section numbers
        fixed = _numeric_separators(run)
        if fixed == run:
            continue
        if fixed is None:
            c.add("M03", m.start(), m.end(),
                  "جداکننده‌های این عدد مبهم‌اند؛ مقدار اصلی را پیش از تغییر بررسی کنید",
                  severity="advisory", rule_ids=["PUN-003"])
        else:
            c.add("M03", m.start(), m.end(), f"نشانه‌گذاری عدد فارسی را یک‌دست کنید: {fixed}",
                  after=fixed, force_flag=True, rule_ids=["PUN-003"])
    if "M03" in c.off:
        return
    for m in re.finditer(rf"(?<![{PERSIAN_DIGITS}0-9\w\u200E])[-\u2212](?=[{PERSIAN_DIGITS}])", text):
        context_start = max(0, m.start() - 48)
        if (_LEFT_OPERAND.search(text, context_start, m.start())
                or _NUMERIC_LABEL.search(text[context_start:m.start()].translate(_DROP_NUMBER_DIRECTION))):
            continue
        c.add("M03", m.start(), m.end(),
              "نشانهٔ منفی پیش از رقم فارسی در متن راست‌به‌چپ سمت راستِ عدد نمایش داده می‌شود؛ "
              "«منفی ۵» بنویسید، یا صورت CLDR: LRM و «−» (U+200E U+2212)",
              after="\u200E\u2212", severity="advisory", force_flag=True, rule_ids=["PUN-003"])


def _check_punct(c: _Collector) -> None:
    text = c.text
    for m in re.finditer(r"(?<=\S)([ \t]*)([،؛:.؟!])", text):
        space, mark = m.groups()
        start, end = m.span()
        prev, nxt = text[start - 1], text[end:end + 1]
        if mark == "!" and nxt == "[":
            continue  # preserve the spacing before an image opener
        if prev in ".…،؛:؟!«(" or (mark == "." and _SPACED_DOTS.match(text, end)):
            continue  # cited punctuation or spaced ellipses
        if mark == ":" and not is_persian_letter(prev):
            continue  # clock times and verse references have their own rules
        if prev.isdecimal() and nxt.isdecimal():
            continue  # may be a decimal, grouping separator or date
        if mark == ".":
            # Leave initials and compact abbreviations alone. To infer a
            # sentence break without spacing, require Persian words on both sides.
            left = text[max(0, start - 2):start]
            right = text[end:end + 2]
            missing_after = len(left) == len(right) == 2 and all(is_persian_letter(ch) for ch in left + right)
        else:
            missing_after = is_persian_letter(nxt) or (mark == ":" and nxt == "«")
        if missing_after:
            c.add("M04", start, end, f"«{mark}» به واژهٔ پیشین می‌چسبد و پس از آن فاصله می‌آید",
                  after=mark + " ", force_flag=mark == ".", rule_ids=["PUN-001"])
        elif space and not (nxt.isalnum() or (nxt and nxt in "()")):
            c.add("M04", start, m.end(1), f"فاصله پیش از «{mark}»", after="", rule_ids=["PUN-001"])
    for m in re.finditer(rf"(?<=[{L}{ZWNJ}{DIACRITICS}])([ \t]*)([,;?])", text):
        ch = m.group(2)
        nxt = text[m.end(): m.end() + 1]
        if ch == "," and nxt.isdigit():
            continue
        mark = {",": "،", ";": "؛", "?": "؟"}[ch]
        after = mark + (" " if nxt and is_persian_letter(nxt) else "")
        c.add("M05", m.start(), m.end(), f"نشانهٔ لاتین «{ch}» در متن فارسی", after=after)


def _check_spaces(c: _Collector) -> None:
    text = c.text
    punctuation_edits = {f["start"] for f in c.items if f["check"] in {"M04", "M05"} and f["action"] == "patch"}
    line_start = line_end = 0
    for m in re.finditer(r"(?<=[^\s|]) {2,}(?=[^\s|])", text):
        if m.start() in punctuation_edits:
            continue  # the punctuation patch already fixes these spaces
        if text[m.start() - 1].isdecimal() and text[m.end()] in "%٪":
            continue  # the whole-expression check decides whether this is a percentage
        if m.start() >= line_end:
            line_start = text.rfind("\n", line_end, m.start()) + 1
            line_end = text.find("\n", m.end())
            if line_end == -1:
                line_end = len(text)
        verse_like = False
        if line_end - line_start <= 90:
            line = text[line_start:line_end]
            verse_like = line.count("  ") == 1 and not re.search(r"[.!؟،؛:]", line)
        if m.end() - m.start() == 2 and not verse_like:
            c.add("M06", m.start(), m.end(), "چند فاصلهٔ پیاپی", after=" ", rule_ids=["PUN-012"])
        else:
            c.add("M06", m.start(), m.end(), "چند فاصلهٔ پیاپی (شاید فاصلهٔ دو مصراع یا ستون‌بندی باشد)",
                  after=" ", severity="advisory", force_flag=True, rule_ids=["PUN-012"])
    for m in _UNIT_RE.finditer(text):
        c.add("M06", m.end(1), m.end(1), "میان عدد و واحد فاصله بگذارید (۵ کیلو)", after=" ",
              force_flag=True, severity="advisory", rule_ids=["TRM-001"])
    for m in re.finditer(r"(?<=\S)[ \t]+(?=\r?\n|$)", text):
        if m[0].endswith("  ") and text.startswith(("\n", "\r\n"), m.end()):
            continue  # Markdown can use two or more spaces for a hard line break.
        c.add("M06", m.start(), m.end(), "فاصلهٔ اضافی در پایان سطر", after="", rule_ids=["PUN-012"])


def _other_script_neighbor(ch: str, adjacent: str) -> bool:
    if not ch or "ARABIC" in unicodedata.name(ch, ""):
        return False
    if ch.isascii() and is_persian_letter(adjacent):
        return False
    return ch.isalpha() or unicodedata.category(ch)[0] in {"M", "S"}


def _check_zwnj(c: _Collector) -> None:
    text = c.text
    for m in re.finditer(f"{ZWNJ}+", text):
        start, end = m.span()
        prev, nxt = text[start - 1:start], text[end:end + 1]
        # Other scripts also use joiners. A Latin base followed by a Persian
        # suffix (PDF‌ها) is the common mixed-script Persian exception.
        if any(_other_script_neighbor(ch, adjacent) for ch, adjacent in ((prev, nxt), (nxt, prev))):
            continue
        gap = _ZWNJ_SPACE_SUFFIX_RE.match(text, end) if prev and is_persian_letter(prev) else None
        if gap:
            c.add("M07", start, gap.end(1),
                  f"نیم‌فاصله و فاصله پیش از «{gap.group(2)}»؛ پسوند با نیم‌فاصله یا بی‌فاصله به واژه می‌پیوندد",
                  after="" if prev in NON_JOINING else ZWNJ, action_class="contextual", force_flag=True)
            continue
        if not prev or not nxt or prev.isspace() or nxt.isspace() or not (
            is_persian_letter(nxt) or nxt.isalnum()
        ) or not (is_persian_letter(prev) or prev.isalnum() or re.match(f"[{DIACRITICS}]", prev)):
            c.add("M07", start, end, "نیم‌فاصله در جایی که اثری ندارد (کنار فاصله، نشانه یا لبهٔ واژه)", after="")
        elif prev in NON_JOINING:
            c.add("M07", start, end,
                  f"نیم‌فاصله پس از حرف منفصل «{prev}» لازم نیست (بی‌فاصله)", after="",
                  severity="advisory", force_flag=True)
        elif end - start > 1:
            c.add("M07", start, end, "نیم‌فاصلهٔ تکراری", after=ZWNJ)


def _check_affixes(c: _Collector) -> None:
    text = c.text
    for m in _MI_SPACE_RE.finditer(text):
        s = m.end(1)
        c.add("M08", s, s + 1, f"«{m.group(1)}» با نیم‌فاصله به فعل می‌پیوندد", after=ZWNJ,
              action_class="contextual", rule_ids=["ORT-002"])
    for m in _MI_JOINED_RE.finditer(text):
        s = m.end(1)
        word = re.match(rf"[{L}]*", text[m.start():]).group()
        if word.startswith(_MI_NOUNS):
            continue
        c.add("M08", s, s, f"میان «{m.group(1)}» و فعل نیم‌فاصله لازم است", after=ZWNJ,
              action_class="contextual", force_flag=True, rule_ids=["ORT-002"])
    for m in _HA_RE.finditer(text):
        s = m.end(1)
        after = "" if m.group(1) in NON_JOINING else ZWNJ
        c.add("M08", s, s + 1, "نشانهٔ جمع «ها» با فاصلهٔ کامل از واژه جدا نمی‌شود", after=after,
              action_class="contextual", rule_ids=["ORT-003"])
    for m in re.finditer(rf"([A-Za-z]) (ها(?:ی(?:ی|م|ت|ش|مان|تان|شان)?)?)(?![{L}{ZWNJ}])", text):
        s = m.end(1)
        c.add("M08", s, s + 1, "نشانهٔ جمع «ها» پس از واژهٔ لاتین با نیم‌فاصله می‌آید (PDF‌ها)", after=ZWNJ,
              action_class="contextual", rule_ids=["ORT-003"])
    for m in _TARIN_RE.finditer(text):
        s = m.end(1)
        after = "" if m.group(1) in NON_JOINING else ZWNJ
        flag = m.group(2) == "تر"
        c.add("M08", s, s + 1, f"پسوند «{m.group(2)}» با نیم‌فاصله/بی‌فاصله نوشته می‌شود"
              + ("؛ اگر «تر» واژهٔ مستقل است تغییر ندهید" if flag else ""), after=after,
              action_class="contextual", force_flag=flag, severity="advisory" if flag else "convention", rule_ids=["ORT-004"])


def _check_quotation_marks(c: _Collector, pairs: dict[int, tuple[int, int | None]]) -> None:
    text = c.prose
    marks = list(_STYLE_QUOTE_MARKS.finditer(text))
    if not marks:
        return
    persian = [m.start() for m in re.finditer(f"[{L}]", text)]
    if not persian:
        return
    has_inner_guillemets = {parent for pos, (partner, parent) in pairs.items()
                            if parent is not None and pos < partner and text[pos] == "«"}
    for m in marks:
        pos, mark = m.start(), m[0]
        if mark == '"' and _escaped_double_quote(text, pos):
            continue
        if mark == "’" and pos > 0 and text[pos - 1:pos].isalpha() and text[pos + 1:pos + 2].isalpha():
            continue
        match = pairs.get(pos)
        if match is None:
            if _is_measurement_mark(text, pos):
                continue
            if not (_is_latin(c.letter_near(pos - 1, -1)) or _is_latin(c.letter_near(pos + 1, 1))):
                c.add("M09", pos, pos + 1, "نشانهٔ نقل‌قول جفت ندارد؛ آغاز و پایان نقل را بررسی کنید",
                      severity="advisory")
            continue
        partner, parent = match
        start, end = sorted((pos, partner))
        if bisect_left(persian, start) == bisect_left(persian, end):
            continue  # preserve quotations in Latin script
        outer = text[parent] if parent is not None else ""
        if mark in "‘’" and (outer == "«" or start in has_inner_guillemets):
            continue  # PUN-007 permits either orientation of this nesting
        target = None
        if mark in "“”":
            if outer == "«":
                target = "‘" if pos == start else "’"
            elif outer not in {'“', '"'}:
                target = "«" if pos == start else "»"
        c.add("M09", pos, pos + 1, "شیوهٔ گیومه‌گذاری را برای هر دو سوی نقل‌قول بررسی کنید (PUN-007)",
              after=target, severity="advisory", force_flag=True)


def _check_kashida(c: _Collector) -> None:
    text = c.prose
    for m in re.finditer(rf"(?<=[{L}])ـ+(?=[{L}])", text):
        c.add("M10", m.start(), m.end(),
              "کشیده (ـ) میان حروف؛ اگر به‌جای خط تیره میان دو واژه آمده است، آن را با فاصله یا «–» بنویسید",
              severity="advisory", force_flag=True)


def _beside_mixed(text: str, i: int) -> bool:
    """True if the character at i touches Latin text, a digit or a sign: where a direction mark does its job."""
    for j in (i - 1, i + 1):
        ch = text[j: j + 1] if 0 <= j < len(text) else ""
        if ch and (_is_latin(ch) or ch.isdigit() or ch in "+-\u2212%٪()[]/:.,٫٬"):
            return True
    return False


def _shaping_joiner(text: str, i: int) -> bool:
    prev, nxt = text[i - 1:i], text[i + 1:i + 2]
    if not prev or not nxt:
        return False
    if all(not ch.isascii() and _other_script_neighbor(ch, "") and
           (ch.isalpha() or unicodedata.category(ch).startswith("M")) for ch in (prev, nxt)):
        return True
    # The left symbol can end with a presentation selector or skin-tone modifier.
    left = i - 1
    while left >= 0 and ("\uFE0E" <= text[left] <= "\uFE0F" or "🏻" <= text[left] <= "🏿"):
        left -= 1
    return left >= 0 and unicodedata.category(text[left]) == unicodedata.category(nxt) == "So"


def _check_controls(c: _Collector) -> None:
    """M11, in tiers: overrides and unbalanced controls matter; marks and isolates in mixed text are normal."""
    if "M11" in c.off:
        return
    text = c.prose
    rtl_anchors = set()
    for para_m in re.finditer(r"[^\n]+", text):
        para, base = para_m.group(), para_m.start()
        stack: list[int] = []
        for m in re.finditer("[" + _BIDI_ISOLATE + "\u2069]", para):
            if m.group() == "\u2069":
                if stack:
                    stack.pop()
                else:
                    c.add("M11", base + m.start(), base + m.end(), "PDI (U+2069) بدون آغازگر جداساز", after="",
                          severity="convention", force_flag=True)
            else:
                stack.append(m.start())
        for i in stack:
            c.add("M11", base + i, base + i + 1,
                  f"جداساز جهت {_CONTROL_NAMES[para[i]]} (U+{ord(para[i]):04X}) بسته نشده است (PDI U+2069 لازم است)",
                  severity="convention", force_flag=True)
        letters = [ch for ch in para if ch.isalpha()]
        first = letters[0] if letters else ""
        if _is_latin(first) and sum(is_persian_letter(ch) for ch in letters) > len(letters) / 2:
            prefix = len(para) - len(para.lstrip(" \t\uFEFF"))
            anchor = para[prefix:prefix + 1]
            if anchor and anchor in "\u200F\u061C":
                rtl_anchors.add(base + prefix)
                continue
            if anchor and anchor in _BIDI_ISOLATE:
                continue
            c.add("M11", base, base, "بند فارسی با حرف لاتین آغاز می‌شود؛ در HTML یا Markdown ممکن است چپ‌به‌راست "
                  "نمایش داده شود؛ RLM (U+200F) در آغاز بند یا dir=rtl بگذارید", after="\u200F",
                  severity="advisory", force_flag=True)
    for m in re.finditer("[" + "".join(_CONTROL_NAMES) + "]", text):
        ch, i = m.group(), m.start()
        name = f"{_CONTROL_NAMES[ch]} (U+{ord(ch):04X})"
        if ch in _BIDI_ISOLATE or ch == "\u2069":
            continue  # balance is checked above; balanced isolates are normal in mixed text
        if ch in _BIDI_EMBED or ch == "\u202C":
            c.add("M11", i, i + 1, f"نویسهٔ جهت {name}: جاسازی یا وارونه‌سازی جهت است؛ به‌جای آن جداساز "
                  "(LRI/RLI … PDI) یا LRM/RLM به کار ببرید", severity="convention", force_flag=True)
        elif ch in "\u200E\u200F\u061C":
            if i not in rtl_anchors and not _beside_mixed(text, i):
                c.add("M11", i, i + 1, f"نشانهٔ جهت {name} میان حروف فارسی کاری نمی‌کند؛ شاید از رونویسی آمده است",
                      after="", severity="advisory", force_flag=True)
        elif ch == "\u200D":
            prev, nxt = text[i - 1: i], text[i + 1: i + 2]
            if prev and is_persian_letter(prev) and not (nxt and is_persian_letter(nxt)):
                continue  # forces the joining form, as in the abbreviation «ه‍.ق»
            if not _shaping_joiner(text, i):
                c.add("M11", i, i + 1, f"نویسهٔ نادیدنی {name}", severity="advisory")
        elif ch == "\uFEFF":
            if i == 0:
                continue  # preserve an initial UTF-8 byte order mark
            c.add("M11", i, i + 1, f"نویسهٔ نادیدنی {name} در میان متن؛ اگر برای جلوگیری از شکستن سطر است، "
                  "WORD JOINER (U+2060) به کار ببرید", after="", severity="advisory", force_flag=True)
        else:
            c.add("M11", i, i + 1, f"نویسهٔ نادیدنی {name}", severity="advisory")


def _check_hamza_he(c: _Collector) -> None:
    text = c.prose
    for m in re.finditer("ۀ", text):
        c.add("M12", m.start(), m.end(), "«ۀ» (U+06C0) را با «ه» و همزهٔ بالا (U+0647 U+0654) بنویسید: «هٔ»؛ "
              "«ۀ» در یکسان‌سازی یونی‌کد به «ە» (حرف کردی) و همزه شکسته می‌شود و جست‌وجو را خراب می‌کند",
              after="هٔ", severity="advisory")


def _check_ezafe_consistency(c: _Collector, prose: str) -> None:
    if "M12" in c.off:
        return
    styles = {
        "هٔ": [m.span() for m in re.finditer("ۀ|هٔ", prose)],
        "ه‌ی": [m.span() for m in re.finditer(rf"ه{ZWNJ}ی(?![{L}{ZWNJ}])", prose)],
    }
    used = {k: v for k, v in styles.items() if v}
    if len(used) < 2:
        return
    major = max(used, key=lambda k: len(used[k]))
    for style, spans in used.items():
        if style == major:
            continue
        for start, end in spans:
            c.add("M12", start, end, f"ناهمسانی در نشانهٔ اضافه پس از های غیرملفوظ: «{style}» در کنار «{major}»",
                  severity="advisory")


def _check_bracket_balance(c: _Collector) -> None:
    if "M13" in c.off:
        return
    text = c.prose
    stack: list[tuple[str, int]] = []
    closers = {v: k for k, v in _PAIRS.items()}
    for i, ch in enumerate(text):
        if ch in _PAIRS:
            stack.append((ch, i))
        elif ch in closers:
            if stack and stack[-1][0] == closers[ch]:
                stack.pop()
            elif ch == ")" and re.search(r"(?:^|\n)[ \t]*[0-9۰-۹A-Za-z\u0622-\u06CC]{1,3}$", text[max(0, i - 8): i]):
                continue  # list item such as «۱)» or «الف)»
            else:
                c.add("M13", i, i + 1, f"«{ch}» بدون نشانهٔ آغاز", severity="advisory")
    for ch, i in stack:
        c.add("M13", i, i + 1, f"«{ch}» بسته نشده است", severity="advisory")


def _check_bracket_spacing(c: _Collector) -> None:
    for m in re.finditer(r"([(«\[]) +|(?<! ) +([)»\]])", c.prose):
        c.add("M13", m.start(), m.end(), "فاصله در درون پرانتز یا گیومه", after=(m.group(1) or m.group(2)),
              severity="advisory", force_flag=True)


def _check_variants(c: _Collector, corpus: Corpus) -> None:
    if "M14" in c.off:
        return
    academy: dict[str, list[str]] = corpus.lexicon.get("variant_spellings", {})
    samiee: dict[str, list[str]] = corpus.lexicon.get("variant_spellings_samiee", {})
    notes: dict[str, str] = corpus.lexicon.get("variant_notes", {})
    exclusions = corpus.lexicon.get("variant_review_exclusions", {})
    if not academy and not samiee:
        return
    strip = re.compile(f"[{DIACRITICS}]")
    for m in re.finditer(rf"[{L}{ZWNJ}{DIACRITICS}]+", c.text):
        key = strip.sub("", m.group())
        # The Academy accepts this spelling in at least one reading of the token.
        if key in exclusions:
            continue
        if key in academy:
            preferred, who = academy[key], "فرهنگستان"
        elif key in samiee:
            preferred, who = samiee[key], "سمیعی (نگارش و ویرایش)"
        else:
            continue
        msg = f"واژهٔ چنداملایی؛ املای مرجّح {who}: " + "/ ".join(preferred)
        if notes.get(key):
            # Different source preferences are information for the editor.
            c.add("M14", m.start(), m.end(), msg + " — " + notes[key], severity="advisory")
            continue
        c.add("M14", m.start(), m.end(), msg,
              after=preferred[0] if len(preferred) == 1 else None,
              severity="convention" if who == "فرهنگستان" else "advisory", force_flag=True)


_FOLD = str.maketrans({"ۀ": "ه", "ي": "ی", "ك": "ک", "ى": "ی"})
_LETTER_ALTS = {"ه": "[هۀ]", "ی": "[یيى]", "ک": "[کك]"}


def _phrase_key(s: str) -> str:
    return re.sub(f"[ {ZWNJ}]+", " ", re.sub(f"[{DIACRITICS}]", "", s.translate(_FOLD))).strip()


_PHRASE_CACHE: dict[str, tuple[re.Pattern[str] | None, dict[str, dict[str, Any]]]] = {}


def _phrase_index(corpus: Corpus) -> tuple[re.Pattern[str] | None, dict[str, dict[str, Any]]]:
    cached = _PHRASE_CACHE.get(corpus.version)
    if cached:
        return cached
    entries = corpus.lexicon.get("usage_replacements", {}).get("entries", [])
    strip = re.compile(f"[{DIACRITICS}]")
    by_key: dict[str, dict[str, Any]] = {}
    parts = []
    for e in entries:
        key = _phrase_key(e["avoid"])
        if key.startswith("غیر "):
            key = "غیر" + key[4:]
        if len(key) < 2 or key in by_key:
            continue
        by_key[key] = e
        letters = []
        if key.startswith("غیر") and not key.startswith("غیر "):
            key_body, letters = key[3:], [f"غیر[ {ZWNJ}]?"]
        else:
            key_body = key
        for ch in key_body:
            if ch == " ":
                letters.append(f"[ {ZWNJ}]+")
            else:
                letters.append(_LETTER_ALTS.get(ch, re.escape(ch)) + f"[{DIACRITICS}]*")
        parts.append((len(key), "".join(letters)))
    if not parts:
        result = (None, by_key)
    else:
        alt = "|".join(p for _, p in sorted(parts, key=lambda x: -x[0]))
        result = (re.compile(rf"(?<![{L}{ZWNJ}])(?:{alt})(?![{L}{ZWNJ}])"), by_key)
    _PHRASE_CACHE[corpus.version] = result
    return result


def _check_phrases(c: _Collector, corpus: Corpus, prose: str) -> None:
    pattern, by_key = _phrase_index(corpus)
    if pattern is None:
        return
    for m in pattern.finditer(prose):
        found = _phrase_key(m.group())
        e = by_key.get("غیر" + found[4:] if found.startswith("غیر ") else found)
        if not e:
            continue
        msg = "تعبیری که بهتر است جایگزین شود؛ پیشنهاد: " + "/ ".join(e.get("prefer", []))
        if e.get("note"):
            msg += f" ({e['note']})"
        before = len(c.items)
        c.add("M15", m.start(), m.end(), msg, severity=e.get("level", "advisory"),
              action_class="style", force_flag=True)
        if len(c.items) > before and e.get("rule"):
            c.items[-1]["rule_ids_override"] = [e["rule"]]


_STRUCT_CACHE: dict[str, list[tuple[dict[str, Any], re.Pattern[str]]]] = {}


def _struct_patterns(corpus: Corpus) -> list[tuple[dict[str, Any], re.Pattern[str]]]:
    cached = _STRUCT_CACHE.get(corpus.version)
    if cached is not None:
        return cached
    out = []
    for e in corpus.lexicon.get("structure_patterns", {}).get("entries", []):
        rx = e["pattern"].replace("_", f"[ {ZWNJ}]+")
        out.append((e, re.compile(rf"(?<![{L}{ZWNJ}])(?:{rx})(?![{L}{ZWNJ}])")))
    _STRUCT_CACHE[corpus.version] = out
    return out


def _check_structures(c: _Collector, corpus: Corpus, prose: str) -> None:
    """M16: sentence-shape patterns typical of translated or machine Persian. Flags only.

    In a pattern, "_" stands for one or more spaces or half-spaces. An entry with
    "per_paragraph": n fires only from the n-th match inside one paragraph on.
    """
    if "M16" in c.off:
        return
    paras = [m.start() for m in re.finditer(r"\n\s*\n", c.text)]
    listed_phrases = ProtectedRanges([f for f in c.items if f["check"] == "M15"])
    for e, rx in _struct_patterns(corpus):
        need = e.get("per_paragraph", 1)
        seen: dict[int, int] = {}
        for m in rx.finditer(prose):
            if "\x00" in m[0]:
                continue  # a wildcard must not bridge a masked literal or quotation
            para = bisect_right(paras, m.start())
            seen[para] = seen.get(para, 0) + 1
            if seen[para] < need:
                continue
            if listed_phrases.touched(c.text, m.start(), m.end()) is not None:
                continue  # already flagged as a listed expression
            before = len(c.items)
            c.add("M16", m.start(), m.end(), e["message"], severity=e.get("level", "advisory"),
                  action_class="style", force_flag=True)
            if len(c.items) > before and e.get("rule"):
                c.items[-1]["rule_ids_override"] = [e["rule"]]


def _check_advisories(c: _Collector, corpus: Corpus) -> None:
    quotations = [{"start": start, "end": end} for start, end in c.quotes]
    prose = _prose_only(c.prose, quotations)
    _check_digits(c)
    _check_digit_consistency(c, prose)
    _check_ezafe_consistency(c, prose)
    _check_controls(c)
    _check_bracket_balance(c)
    _check_variants(c, corpus)
    _check_phrases(c, corpus, prose)
    _check_structures(c, corpus, prose)


def document_findings(
    text: str, profile_id: str | None, protected_spans: list[dict[str, Any]],
    *, corpus: Corpus | None = None, detected_spans: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Scan original text once, without applying response or patch limits."""
    corpus = corpus or load()
    profile = corpus.profiles.get(profile_id or "", {})
    mech = profile.get("mechanics", {})
    detected = detect_protected(text) if detected_spans is None else detected_spans
    quotes, quote_pairs = _scan_quotes(text, detected, protected_spans)
    c = _Collector(text, [*protected_spans, *detected], set(mech.get("patch", DEFAULT_PATCH_CHECKS)),
                   set(mech.get("off", [])), quotes)
    _check_quotation_marks(c, quote_pairs)
    for fn in (_check_letters, _check_punct, _check_spaces, _check_zwnj, _check_affixes,
               _check_kashida, _check_hamza_he, _check_bracket_spacing):
        fn(c)
    _check_advisories(c, corpus)
    rules = _rules_by_check(corpus)
    for finding in c.items:
        finding["rule_ids"] = finding.pop("rule_ids_override", None) or rules.get(finding["check"], [])
        if finding["candidate_patch"] is not None:
            finding["candidate_patch"]["rule_ids"] = finding["rule_ids"]
    return sorted(c.items, key=lambda f: (f["start"], f["end"], f["check"]))


def _rules_by_check(corpus: Corpus) -> dict[str, list[str]]:
    rules: dict[str, list[str]] = {}
    for rid, rule in sorted(corpus.rules.items()):
        for check in rule.get("checks", []):
            rules.setdefault(check, []).append(rid)
    return rules


def screen_automatic_patches(
    text: str, checks: list[tuple[int, dict[str, Any]]], protected: list[dict[str, Any]],
    structure: MarkdownStructure, rule_ids: set[str],
) -> None:
    """Keep automatic batches that pass the same validator used when saving."""
    proposals = [
        {**patch, "patch_id": f"{offset}:{patch['patch_id']}",
         "start": patch["start"] + offset, "end": patch["end"] + offset}
        for offset, result in checks for patch in result["auto_patch_set"]
    ]
    approved = validated_automatic_ids(text, proposals, protected, structure, rule_ids)
    if len(approved) == len(proposals):
        return
    for offset, result in checks:
        kept = []
        withheld = set()
        for patch in result["auto_patch_set"]:
            if f"{offset}:{patch['patch_id']}" in approved:
                kept.append(patch)
            else:
                withheld.add((patch["start"], patch["end"]))
        for finding in result["findings"]:
            if finding["action"] == "patch" and (finding["start"], finding["end"]) in withheld:
                finding["action"] = "flag"
                finding["message"] += " (این تغییر در بستهٔ خودکار جای نمی‌گیرد؛ ساختار سند را بررسی کنید)"
        result["auto_patch_set"] = kept


def check(
    text: str,
    *,
    profile_id: str | None = None,
    protected_spans: list[dict[str, Any]] | None = None,
    corpus: Corpus | None = None,
    precomputed_findings: list[dict[str, Any]] | None = None,
    detected_spans: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    corpus = corpus or load()
    structure = None
    if detected_spans is None:
        detected, structure = detect_protected_with_structure(text)
    else:
        detected = detected_spans
    protected = [*(protected_spans or []), *detected]
    profile = corpus.profiles.get(profile_id or "", {})
    off = set(profile.get("mechanics", {}).get("off", []))
    if precomputed_findings is None:
        items = document_findings(text, profile_id, protected_spans or [], corpus=corpus, detected_spans=detected)
    else:
        items = precomputed_findings
        boundaries = ProtectedRanges(protected)
        for finding in items:
            patch = finding["candidate_patch"]
            if finding["action"] == "patch" and boundaries.touched(text, patch["start"], patch["end"], patch["after"]):
                finding["action"] = "flag"
    accepted: list[tuple[int, int]] = []
    auto_set: list[dict[str, Any]] = []
    for f in items:
        cp = f["candidate_patch"]
        if f["action"] != "patch":
            continue
        a, b = cp["start"], cp["end"]
        # Items are sorted by start and accepted patches do not overlap, so only the last one can clash.
        clash = any((a < e and s0 < b) or (a == b == s0) or (a == s0 and b == e) or (a == b == e) or (s0 == e == a)
                    for s0, e in accepted[-1:])
        if clash:
            f["action"] = "flag"
            f["message"] += " (هم‌پوشان با اصلاح دیگری؛ پس از اعمال آن دوباره بررسی کنید)"
            continue
        accepted.append((a, b))
        auto_set.append({"patch_id": f"m{len(auto_set) + 1}", **cp, "action_class": f["action_class"]})
    auto_omitted = max(0, len(auto_set) - MAX_AUTO_PATCHES)
    auto_set = auto_set[:MAX_AUTO_PATCHES]
    omitted = max(0, len(items) - MAX_FINDINGS)
    revision = checked_revision(text, protected_spans or [])
    result = {
        "text_revision": revision,
        "validation_context": {"text_revision": revision, "protected_spans": protected_spans or []},
        "offset_unit": "unicode_code_points",
        "mechanics_version": MECHANICS_VERSION,
        "complete_scan": omitted == 0,
        "findings": items[:MAX_FINDINGS],
        "findings_omitted": omitted,
        "checked_categories": [f"M{n:02d}" for n in range(1, 17) if f"M{n:02d}" not in off],
        "resolved_protected_spans": protected_spans or [],
        "detected_protected_spans": detected[:256],
        "detected_protected_spans_omitted": max(0, len(detected) - 256),
        "auto_patch_set": auto_set,
        "auto_patch_set_omitted": auto_omitted,
        "note": "یافته‌نشدن خطا به معنای درستی کامل متن نیست؛ فقط بررسی‌های مکانیکی فهرست‌شده انجام شده است.",
    }
    if structure is not None and auto_set:
        screen_automatic_patches(text, [(0, result)], protected, structure, set(corpus.rules))
    return result
