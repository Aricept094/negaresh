"""Locate Markdown metadata and link destinations that must survive prose edits."""

from __future__ import annotations

import re
from bisect import bisect_right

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
    rf"(?:{_ANGLE_TARGET.pattern}|[^\s<>]+)(?:{_SEPARATOR}{_TITLE})?[ \t]*(?=\r?$)", re.M,
)
_FOOTNOTE = re.compile(r"^ {0,3}\[(?P<label>\^[^\s\[\]\\]+)\]:", re.M)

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


def protected_links(text: str, literals: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Return destination and reference spans. Ignore brackets inside existing literals."""
    if "[" not in text:
        return []
    ends = [end for _, end in literals]

    def in_literal(at: int) -> bool:
        index = bisect_right(ends, at)
        return index < len(literals) and literals[index][0] <= at

    definitions = sorted(
        (m.start(), m.end(), _label_key(m["label"]))
        for pattern in (_REFERENCE, _FOOTNOTE)
        for m in pattern.finditer(text)
        if m["label"].strip() and not in_literal(m.start())
    )
    references = {label for _, _, label in definitions}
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
    return spans
