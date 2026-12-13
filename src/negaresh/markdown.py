"""Locate Markdown syntax and literals that must survive prose edits."""

from __future__ import annotations

import re
import unicodedata
from bisect import bisect_left, bisect_right
from html import unescape
from typing import NamedTuple
from urllib.parse import unquote

from .textutil import fold

_FRONT_OPEN = re.compile(r"\A\ufeff?---[ \t]*\r?\n")
_FRONT_CLOSE = re.compile(r"^(?:---|\.\.\.)[ \t]*(?=\r?$)", re.M)
_FIRST_MAPPING_KEY = re.compile(
    r"""(?:[ \t]*(?:\#[^\r\n]*)?\r?\n)*(?:[^\W\d][\w.-]*|"[^"\r\n]+"|'[^'\r\n]+'):[ \t\r\n]"""
)

_BRACKETS = re.compile(r"\\[^\r\n]|!\[|[\[\]]")
_BLANK = re.compile(r"\n[ \t\r]*\n")
_REF_LABEL = r"(?:\\.|[^\[\]\\\r\n])*"
_LABEL_SPACE = re.compile(r"[ \t\r\n]+")
_FOLLOWING_REF = re.compile(rf"\[({_REF_LABEL})\]")
_ANGLE_TARGET = re.compile(r"<(?:\\.|[^<>\\\r\n])*>")
# CommonMark excludes ASCII spaces and controls from bare destinations.
_ASCII_SPACE_OR_CONTROL = r"\x00-\x20\x7f"
_DESTINATION_BREAK = re.compile(rf"[{_ASCII_SPACE_OR_CONTROL}]")
_TITLE = r"""(?:"(?:\\.|[^"\\\r\n])*"|'(?:\\.|[^'\\\r\n])*'|\((?:\\.|[^)\\\r\n])*\))"""

_GAP = r"[ \t]*(?:\r?\n[ \t]*)?"
_SEPARATOR = r"(?:[ \t]*\r?\n[ \t]*|[ \t]+)"
_SPACE = re.compile(_GAP)
_TITLE_END = re.compile(rf"{_SEPARATOR}{_TITLE}{_GAP}\)")
_REFERENCE = re.compile(
    rf"^ {{0,3}}\[(?!\^)(?P<label>{_REF_LABEL})\]:{_GAP}"
    rf"(?P<target>{_ANGLE_TARGET.pattern}|[^{_ASCII_SPACE_OR_CONTROL}<>]+)"
    rf"(?:{_SEPARATOR}(?P<title>{_TITLE}))?[ \t]*(?=\r?$)", re.M,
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
_FRAGMENT = re.compile(rf"(?:<#([^<>\r\n]+)>|#([^{_ASCII_SPACE_OR_CONTROL}()<>]+))")
_HEADINGS = re.compile(
    r"^ {0,3}#{1,6}[ \t]+(?P<atx>[^\r\n]+)"
    r"|^ {0,3}(?!(?:[-+*>#]|\d+[.)])[ \t])(?P<setext>[^\s#>][^\r\n]*)"
    r"\r?\n {0,3}(?:=+|-+)[ \t]*(?=\r?$)", re.M,
)
_CLOSING_HASHES = re.compile(r"[ \t]+#+[ \t]*$")
_HEADING_ATTRIBUTES = re.compile(PANDOC_ATTRIBUTES + r"[ \t]*$")
_UNDERSCORE_EMPHASIS = re.compile(r"(?<!\w)(_{1,3})(?!_)(?=\S)([^_\r\n]+?)(?<=\S)\1(?!\w)")
_TABLE_LINE = re.compile(r"^[^\r\n]*", re.M)
_TABLE_PIPE = re.compile(r"\\[\\|]|\|")
_TABLE_ALIGNMENT = re.compile(r"[ \t]*:?-+:?[ \t]*(?:\|[ \t]*:?-+:?[ \t]*)*")
_BLOCK_START = re.compile(
    r"^ {0,3}(?:>|#{1,6}(?:[ \t]|$)|[-+*][ \t]|\d{1,9}[.)][ \t]"
    r"|(?P<break>[-*_])(?:[ \t]*(?P=break)){2,}[ \t]*$)"
)
_TABLE_BLOCK = re.compile(r"^(?: {4}|\t)|" + _BLOCK_START.pattern)
_ATX_START = re.compile(r" {0,3}#{1,6}(?:[ \t]|$)")
_SETEXT_LINE = re.compile(r" {0,3}(?:=+|-+)[ \t]*(?=\r?$)", re.M)
_FENCE_START = re.compile(r" {0,3}(?:`{3,}|~{3,})")
_HARD_BREAK = re.compile(r"(?:(?<![ \t]) {2,}|(?<!\\)(?P<slashes>\\+))(?P<newline>\r?\n)(?=[ \t]*[^ \t\r\n])")

# A fence can be the first block in a list item, on the marker's own line.
LIST_FENCE_OPENER = (
    r"^(?P<list_prefix> {0,3}(?:[-+*]|[0-9]{1,9}[.)])(?: {1,4}|\t))"
    r"(?:(?P<list_ticks>`{3,})(?!`)[^`\n]*|(?P<list_tildes>~{3,})[^\n]*)(?=\n|\Z)"
)


def list_fence_end(text: str, opening_end: int, indent: int, marker: str) -> tuple[int, int | None]:
    """Return the block end and the end of the closing marker, if present."""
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
                return pos - 1, None  # keep the newline outside the protected range
            if margin <= indent + 3 and len(body) >= len(marker) and not body.strip(marker[0]):
                return end, pos + len(line.rstrip(" \t\r"))
        pos = end + 1
    return len(text), None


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
    return _LABEL_SPACE.sub(" ", label.casefold()).strip(" ")


def _fragment_at(text: str, pos: int, fragments: set[str]) -> None:
    match = _FRAGMENT.match(text, pos)
    if match:
        fragments.add(unquote(match[1] or match[2]))


def _heading_slug(title: str) -> str:
    return "".join(ch for ch in title.lower() if ch in " -_" or unicodedata.category(ch)[0] in "LNM").replace(" ", "-")


def linked_headings(
    text: str, literals: list[tuple[int, int]], links: list[tuple[int, int]], fragments: set[str],
) -> tuple[list[tuple[int, int]], dict[str, int]]:
    """Return protected headings and the positions of linked heading titles."""
    if not fragments:
        return [], {}
    ends = [end for _, end in literals]
    targets = sorted((start, end) for start, end in links if text[start - 1:start] == "]" and text[start] in "([")
    target_starts = [start for start, _ in targets]
    taken: set[str] = set()
    suffixes: dict[str, int] = {}
    headings = []
    linked_keys = set()
    heading_targets = {}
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
            heading_targets[slug] = start
        headings.append((match.start(), match.end(), key))
    return [(start, end) for start, end, key in headings if key in linked_keys], heading_targets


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
            if _DESTINATION_BREAK.match(text, pos) or (char == ")" and depth == 0):
                break
            if char == "\\" and pos + 1 < len(text) and not _DESTINATION_BREAK.match(text, pos + 1):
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


class LinkRegion(NamedTuple):
    opener: int
    start: int
    end: int
    reference_target: tuple[str, str | None] | None = None
    is_image: bool = False


class FootnoteRegion(NamedTuple):
    end: int
    has_blank_after: bool
    followed_by_prose: bool


class CodeFence(NamedTuple):
    end: int
    indent: int


class TableRow(NamedTuple):
    pipes: tuple[int, ...]
    leading_pipe: bool
    trailing_pipe: bool
    last_in_table: bool = False

    @property
    def width(self) -> int:
        return len(self.pipes) + 1 - int(self.leading_pipe) - int(self.trailing_pipe)


def footnote_region(text: str, marker_end: int, following: int) -> FootnoteRegion:
    end = marker_end + len(text[marker_end:following].rstrip(" \t\r\n"))
    line_end = text.find("\n", following)
    line = text[following:line_end if line_end != -1 else len(text)].rstrip("\r")
    followed_by_prose = bool(line and not (
        _BLOCK_START.match(line) or _FENCE_START.match(line) or _FOOTNOTE.match(line) or _REFERENCE.match(line)
    ))
    return FootnoteRegion(end, text.count("\n", end, following) > 1, followed_by_prose)


class MarkdownStructure(NamedTuple):
    links: list[LinkRegion]
    heading_targets: dict[str, int]
    footnote_counts: dict[str, int]
    footnotes: dict[int, FootnoteRegion]
    code_fences: dict[int, CodeFence]
    table_rows: dict[tuple[int, int], TableRow]
    hard_breaks: list[tuple[int, int]]


def markdown_tables(
    text: str, literals: list[tuple[int, int]],
) -> tuple[list[tuple[int, int]], dict[tuple[int, int], TableRow]]:
    """Locate delimiter rows and column boundaries in ordinary pipe tables."""
    spans: list[tuple[int, int]] = []
    rows: dict[tuple[int, int], TableRow] = {}
    if "|" not in text:
        return spans, rows

    literal_ends = [end for _, end in literals]
    header = None
    in_table = False
    for match in _TABLE_LINE.finditer(text):
        start, end = match.span()
        row = match[0]
        literal = bisect_right(literal_ends, start)
        covered = literal < len(literals) and literals[literal][0] <= start and literals[literal][1] >= end
        if covered or not row.strip(" \t") or _TABLE_BLOCK.match(row):
            if in_table:
                # GFM can absorb plain prose as a row even without a single pipe.
                last = next(reversed(rows))
                rows[last] = rows[last]._replace(last_in_table=True)
            header = None
            in_table = False
            continue

        pipes = tuple(pipe.start() for pipe in _TABLE_PIPE.finditer(row) if pipe[0] == "|")
        if not pipes and not in_table:
            header = None
            continue
        layout = TableRow(
            tuple(start + at for at in pipes),
            bool(pipes) and pipes[0] == len(row) - len(row.lstrip(" \t")),
            bool(pipes) and pipes[-1] == len(row.rstrip(" \t")) - 1,
        )
        if in_table:
            rows[start, end] = layout
            spans.extend((at, at + 1) for at in layout.pipes)
            continue
        if header and pipes and _TABLE_ALIGNMENT.fullmatch(row.strip(" \t").removeprefix("|").removesuffix("|")):
            h_start, h_end, h_layout = header
            if h_layout.width == layout.width:
                spans.extend((at, at + 1) for at in h_layout.pipes)
                spans.append((start, end))
                rows[h_start, h_end] = h_layout
                rows[start, end] = layout
                in_table = True
        header = (start, end, layout) if pipes else None
    if in_table:
        last = next(reversed(rows))
        rows[last] = rows[last]._replace(last_in_table=True)
    return spans, rows


def markdown_hard_breaks(
    text: str, literals: list[tuple[int, int]], table_rows: dict[tuple[int, int], TableRow],
) -> list[tuple[int, int]]:
    """Find explicit breaks inside ordinary Markdown prose lines."""
    literal_ends = [end for _, end in literals]
    table_ends = {end for _, end in table_rows}
    breaks = []
    for match in _HARD_BREAK.finditer(text):
        start, end = match.span()
        slashes = match["slashes"]
        if (slashes and len(slashes) % 2 == 0) or match.start("newline") in table_ends:
            continue
        literal = bisect_right(literal_ends, start)
        if literal < len(literals) and literals[literal][0] < end:
            continue
        line = text.rfind("\n", 0, start) + 1
        next_end = text.find("\n", end)
        next_line = text[end:next_end if next_end != -1 else len(text)].rstrip("\r")
        if ((slashes is None and not text[line:start].strip(" \t")) or _ATX_START.match(text, line)
                or _BLOCK_START.match(next_line) or _SETEXT_LINE.match(text, end)):
            continue
        breaks.append((start, end))
    return breaks


def protected_links(
    text: str, literals: list[tuple[int, int]], citations: list[int],
) -> tuple[list[LinkRegion], set[str], dict[str, int]]:
    """Return link regions, local fragments, and counts of footnote definitions by label."""
    if "[" not in text:
        return [], set(), {}
    ends = [end for _, end in literals]

    def in_literal(at: int) -> bool:
        index = bisect_right(ends, at)
        return index < len(literals) and literals[index][0] <= at

    fragments: set[str] = set()
    definitions = []
    targets: dict[str, tuple[str, str | None]] = {}
    for match in _REFERENCE.finditer(text):
        label = _label_key(match["label"])
        if not label or in_literal(match.start()):
            continue
        definitions.append((match.start(), match.end(), label))
        if label not in targets:
            # CommonMark resolves duplicate labels to the first definition.
            target, title = match["target"], match["title"]
            targets[label] = (target[1:-1] if target.startswith("<") else target,
                              title[1:-1] if title is not None else None)
            _fragment_at(text, match.start("target"), fragments)
    footnote_counts: dict[str, int] = {}
    for match in _FOOTNOTE.finditer(text):
        if in_literal(match.start()):
            continue
        label = _label_key(match["label"])
        definitions.append((match.start(), match.end(), label))
        footnote_counts[label] = footnote_counts.get(label, 0) + 1
    definitions.sort()
    references = {label for _, _, label in definitions}
    spans = [LinkRegion(text.index("[", start, end), start, end) for start, end, _ in definitions]
    definition_ends = [end for _, end, _ in definitions]
    opening: list[tuple[int, bool]] = []
    skip_until = previous = 0
    for token in _BRACKETS.finditer(text):
        image_opener = token[0] == "!["
        at = token.start() + int(image_opener)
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
        if token[0] == "[" or image_opener:
            opening.append((at, image_opener and not in_literal(at - 1)))
        elif token[0] == "]" and opening:
            left, is_image = opening.pop()
            right = token.end()
            if text[right:right + 1] == "(":
                end = _inline_end(text, right)
                if end is not None:
                    spans.append(LinkRegion(left, right, end, is_image=is_image))
                    _fragment_at(text, _SPACE.match(text, right + 1).end(), fragments)
                    skip_until = end
                    continue
            if references:
                following = _FOLLOWING_REF.match(text, right)
                label = _label_key(text[left + 1:at])
                if following:
                    reference = _label_key(following[1]) if following[1] else label
                    if reference in references:
                        target = targets.get(reference)
                        spans.append(LinkRegion(left, right if following[1] else left,
                                                following.end(), target, is_image and target is not None))
                        skip_until = following.end()
                        continue
                if label in references:
                    target = targets.get(label)
                    spans.append(LinkRegion(left, left, right, target, is_image and target is not None))
                    continue
            citation = bisect_right(citations, left)
            if citation < len(citations) and citations[citation] < at:
                spans.append(LinkRegion(left, left, right))
    return spans, fragments, footnote_counts
