"""Locate Markdown syntax and literals that must survive prose edits."""

from __future__ import annotations

import re
import unicodedata
from bisect import bisect_left, bisect_right
from html import unescape
from urllib.parse import unquote

from .textutil import fold

_FRONT_OPEN = re.compile(r"\A\ufeff?---[ \t]*\r?\n")
_FRONT_CLOSE = re.compile(r"^(?:---|\.\.\.)[ \t]*(?=\r?$)", re.M)
_FIRST_MAPPING_KEY = re.compile(
    r"""(?:[ \t]*(?:\#[^\r\n]*)?\r?\n)*(?:[^\W\d][\w.-]*|"[^"\r\n]+"|'[^'\r\n]+'):[ \t\r\n]"""
)

_BRACKETS = re.compile(r"\\[^\r\n]|[\[\]]")
_BLANK = re.compile(r"\n[ \t\r]*\n")
_REF_LABEL = r"(?:\\.|[^\[\]\\\r\n])*"
_FOLLOWING_REF = re.compile(rf"\[({_REF_LABEL})\]")
_ANGLE_TARGET = re.compile(r"<(?:\\.|[^<>\\\r\n])*>")
_TITLE = r"""(?:"(?:\\.|[^"\\\r\n])*"|'(?:\\.|[^'\\\r\n])*'|\((?:\\.|[^)\\\r\n])*\))"""

_GAP = r"[ \t]*(?:\r?\n[ \t]*)?"
_SEPARATOR = r"(?:[ \t]*\r?\n[ \t]*|[ \t]+)"
_SPACE = re.compile(_GAP)
_TITLE_END = re.compile(rf"{_SEPARATOR}{_TITLE}{_GAP}\)")
_REFERENCE = re.compile(
    rf"^ {{0,3}}\[(?!\^)(?P<label>{_REF_LABEL})\]:{_GAP}"
    rf"(?P<target>{_ANGLE_TARGET.pattern}|[^\s<>]+)(?:{_SEPARATOR}{_TITLE})?[ \t]*(?=\r?$)", re.M,
)
FOOTNOTE_MARKER = r"^ {0,3}\[(?P<label>\^[^\s\[\]\\]+)\]:"
_FOOTNOTE = re.compile(FOOTNOTE_MARKER, re.M)
_FOOTNOTE_INDENT = re.compile(r"(?: {4}| {0,3}\t)")

# Markdown's dollar delimiters. Keep the inline spacing and digit guards so
# two currency amounts do not hide the prose between them.
MATH_DELIMITERS = (
    r"(?<![\\$])\$\$(?!\$)(?:\\[^\r\n]|[^\\$\r\n]|\r?\n(?![ \t]*\r?\n)|\$(?!\$))*\$\$(?!\$)"
    r"|(?<![\\$])\$(?![\s$])(?:\\[^\r\n]|[^\\$\r\n])+?(?<!\s)\$(?![$\d])"
)

# Pandoc identifiers keep their original spelling even when the visible text
# around them is edited. Unbraced citation keys exclude trailing punctuation.
CITATION_KEY = r"(?<![\w@\\\u200c])-?@(?:\{[^{}\r\n]+\}|\w+(?:[:.#$%&+?<>~/\-]\w+)*)"
_ATTRIBUTE_VALUE = r"""(?:"(?:\\[^\r\n]|[^"\\\r\n])*"|'(?:\\[^\r\n]|[^'\\\r\n])*'|[^\s{}"'=]+)"""
_ATTRIBUTE = rf"""(?:\.[^\s{{}}"'.#=]+|[\w:.-]+={_ATTRIBUTE_VALUE})"""
PANDOC_ATTRIBUTES = rf"""(?<!\\)\{{[ \t]*(?:{_ATTRIBUTE}[ \t]+)*\#[^\s{{}}"'=]+(?:[ \t]+{_ATTRIBUTE})*[ \t]*\}}"""
_FRAGMENT = re.compile(r"(?:<#([^<>\r\n]+)>|#([^\s()<>]+))")
_HEADINGS = re.compile(
    r"^ {0,3}#{1,6}[ \t]+(?P<atx>[^\r\n]+)"
    r"|^ {0,3}(?!(?:[-+*>#]|\d+[.)])[ \t])(?P<setext>[^\s#>][^\r\n]*)"
    r"\r?\n {0,3}(?:=+|-+)[ \t]*(?=\r?$)", re.M,
)
_CLOSING_HASHES = re.compile(r"[ \t]+#+[ \t]*$")
_HEADING_ATTRIBUTES = re.compile(PANDOC_ATTRIBUTES + r"[ \t]*$")
_UNDERSCORE_EMPHASIS = re.compile(r"(?<!\w)(_{1,3})(?!_)(?=\S)([^_\r\n]+?)(?<=\S)\1(?!\w)")

# A fence can be the first block in a list item, on the marker's own line.
LIST_FENCE_OPENER = (
    r"^(?P<list_prefix> {0,3}(?:[-+*]|[0-9]{1,9}[.)])(?: {1,4}|\t))"
    r"(?:(?P<list_ticks>`{3,})(?!`)[^`\n]*|(?P<list_tildes>~{3,})[^\n]*)(?=\n|\Z)"
)


def list_fence_end(text: str, opening_end: int, indent: int, marker: str) -> int:
    """Find the closing fence or the point where the list item's content ends."""
    pos = opening_end + 1
    while pos < len(text):
        newline = text.find("\n", pos)
        end = len(text) if newline == -1 else newline
        line = text[pos:end]
        body = line.lstrip(" \t")
        margin = len(line[:len(line) - len(body)].expandtabs(4))
        body = body.rstrip(" \t\r")
        if body:
            if margin < indent:
                return pos - 1  # keep the newline outside the protected range
            if margin <= indent + 3 and len(body) >= len(marker) and not body.strip(marker[0]):
                return end
        pos = end + 1
    return len(text)


def footnote_body(text: str, start: int) -> tuple[str, list[int], list[int], int]:
    """Return a dedented view, line offsets in both texts, and the original end."""
    parts = []
    local_starts = []
    original_starts = []
    pos = start
    size = 0
    while pos < len(text):
        newline = text.find("\n", pos)
        end = len(text) if newline == -1 else newline + 1
        prefix = _FOOTNOTE_INDENT.match(text, pos, end) if pos != start else None
        if pos != start and prefix is None and text[pos:end].strip(" \t\r\n"):
            break
        left = prefix.end() if prefix else pos
        local_starts.append(size)
        original_starts.append(left)
        parts.append(text[left:end])
        size += end - left
        pos = end
    return "".join(parts), local_starts, original_starts, pos


def front_matter_end(text: str) -> int:
    """Return the end of a complete opening metadata block, or zero."""
    opener = _FRONT_OPEN.match(text)
    if opener is None:
        return 0
    key = _FIRST_MAPPING_KEY.match(text, opener.end())
    if key is None:
        return 0
    closer = _FRONT_CLOSE.search(text, key.end())
    return closer.end() if closer else 0


def _label_key(label: str) -> str:
    return " ".join(label.casefold().split())


def _fragment_at(text: str, pos: int, fragments: set[str]) -> None:
    match = _FRAGMENT.match(text, pos)
    if match:
        fragments.add(unquote(match[1] or match[2]))


def _heading_slug(title: str) -> str:
    return "".join(ch for ch in title.lower() if ch in " -_" or unicodedata.category(ch)[0] in "LNM").replace(" ", "-")


def linked_headings(
    text: str, literals: list[tuple[int, int]], links: list[tuple[int, int]], fragments: set[str],
) -> list[tuple[int, int]]:
    """Protect headings whose generated anchors are used by same-file links."""
    if not fragments:
        return []
    ends = [end for _, end in literals]
    targets = sorted((start, end) for start, end in links if text[start - 1:start] == "]" and text[start] in "([")
    target_starts = [start for start, _ in targets]
    taken: set[str] = set()
    suffixes: dict[str, int] = {}
    headings = []
    linked_keys = set()
    for match in _HEADINGS.finditer(text):
        body = "atx" if match["atx"] is not None else "setext"
        i = bisect_right(ends, match.start())
        if i < len(literals) and literals[i][0] <= match.start():
            continue
        start, end = match.span(body)
        first = bisect_left(target_starts, start)
        last = bisect_left(target_starts, end)
        parts = []
        cursor = start
        for left, right in targets[first:last]:
            if right <= end:
                parts.append(text[cursor:left])
                cursor = right
        title = "".join([*parts, text[cursor:end]])
        title = (_CLOSING_HASHES.sub("", title) if body == "atx" else title).strip()
        if not title or _HEADING_ATTRIBUTES.search(title):
            continue
        # Inline markers such as asterisks and backticks disappear from the slug.
        # Strip paired underscores as well while retaining intraword underscores.
        title = unescape(_UNDERSCORE_EMPHASIS.sub(r"\2", title))
        base = _heading_slug(title)
        if not base:
            continue
        slug = base
        while slug in taken:
            suffixes[base] = suffixes.get(base, 0) + 1
            slug = f"{base}-{suffixes[base]}"
        taken.add(slug)
        # Guard headings that could collide after common spelling corrections.
        key = "".join(ch for ch in fold(unicodedata.normalize("NFKC", title)) if ch.isalnum())
        if slug in fragments:
            linked_keys.add(key)
        headings.append((match.start(), match.end(), key))
    return [(start, end) for start, end, key in headings if key in linked_keys]


def _inline_end(text: str, opening: int) -> int | None:
    pos = _SPACE.match(text, opening + 1).end()
    if text[pos:pos + 1] == "<":
        target = _ANGLE_TARGET.match(text, pos)
        if not target:
            return None
        pos = target.end()
    else:
        depth = 0
        while pos < len(text):
            char = text[pos]
            if char.isspace() or (char == ")" and depth == 0):
                break
            if char == "\\" and pos + 1 < len(text) and not text[pos + 1].isspace():
                pos += 2
                continue
            if char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
            pos += 1
        if depth:
            return None
    title = _TITLE_END.match(text, pos)
    if title:
        return title.end()
    pos = _SPACE.match(text, pos).end()
    return pos + 1 if text[pos:pos + 1] == ")" else None


def protected_links(
    text: str, literals: list[tuple[int, int]], citations: list[int],
) -> tuple[list[tuple[int, int]], set[str]]:
    """Return destination and reference spans. Ignore brackets inside existing literals."""
    if "[" not in text:
        return [], set()
    ends = [end for _, end in literals]

    def in_literal(at: int) -> bool:
        index = bisect_right(ends, at)
        return index < len(literals) and literals[index][0] <= at

    fragments: set[str] = set()
    definitions = sorted(
        (m.start(), m.end(), _label_key(m["label"]))
        for pattern in (_REFERENCE, _FOOTNOTE)
        for m in pattern.finditer(text)
        if m["label"].strip() and not in_literal(m.start())
    )
    references = {label for _, _, label in definitions}
    for match in _REFERENCE.finditer(text):
        if not in_literal(match.start()):
            _fragment_at(text, match.start("target"), fragments)
    spans = [(start, end) for start, end, _ in definitions]
    definition_ends = [end for _, end, _ in definitions]
    opening: list[int] = []
    skip_until = previous = 0
    for token in _BRACKETS.finditer(text):
        at = token.start()
        if opening and _BLANK.search(text, previous, at):
            opening.clear()
        previous = at
        if at < skip_until or in_literal(at):
            continue
        definition = bisect_right(definition_ends, at)
        if definition < len(definitions) and definitions[definition][0] <= at:
            opening.clear()
            skip_until = definitions[definition][1]
            continue
        if token[0] == "[":
            opening.append(at)
        elif token[0] == "]" and opening:
            left = opening.pop()
            right = token.end()
            if text[right:right + 1] == "(":
                end = _inline_end(text, right)
                if end is not None:
                    spans.append((right, end))
                    _fragment_at(text, _SPACE.match(text, right + 1).end(), fragments)
                    skip_until = end
                    continue
            if references:
                following = _FOLLOWING_REF.match(text, right)
                if following and _label_key(following[1] or text[left + 1:at]) in references:
                    spans.append((right if following[1] else left, following.end()))
                    skip_until = following.end()
                    continue
                if _label_key(text[left + 1:at]) in references:
                    spans.append((left, right))
                    continue
            citation = bisect_right(citations, left)
            if citation < len(citations) and citations[citation] < at:
                spans.append((left, right))
    return spans, fragments
