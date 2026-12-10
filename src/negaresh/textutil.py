"""Shared character classes and search normalization.

Search keys are for retrieval only. They are never used to build a patch and
never replace the user's text.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata

ZWNJ = "‌"
PERSIAN_LETTERS = "آابپتثجچحخدذرزژسشصضطظعغفقکگلمنوهیئأؤإءۀة"
# Letters that never join to the following letter.
NON_JOINING = "اآأإؤدذرزژوۀةء"
LETTER_CLASS = "ء-غف-يٮ-ۓە"
DIACRITICS = "ً-ٰٟ"
PERSIAN_DIGITS = "۰۱۲۳۴۵۶۷۸۹"
ARABIC_DIGITS = "٠١٢٣٤٥٦٧٨٩"

_DIACRITIC_RE = re.compile(f"[{DIACRITICS}ـ]")
_TOKEN_RE = re.compile(r"[0-9A-Za-zء-ۿ]+")

_FOLD = str.maketrans(
    {
        "ي": "ی", "ى": "ی", "ئ": "ی", "ك": "ک", "ة": "ه", "ۀ": "ه",
        "أ": "ا", "إ": "ا", "آ": "ا", "ؤ": "و",
        **{a: str(i) for i, a in enumerate(ARABIC_DIGITS)},
        **{p: str(i) for i, p in enumerate(PERSIAN_DIGITS)},
    }
)

_SUFFIXES = ("هایی", "های", "ها", "ترین", "تر", "ان", "ی")
_PREFIXES = ("نمی", "می", "بی")
_RULE_ID = r"[a-z]{3}-[0-9]{3}"
_ID_HYPHENS = str.maketrans("‐‑–", "---")
_BIDI_CONTROLS = "\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069"
_ID_BIDI_RE = re.compile(f"[{_BIDI_CONTROLS}]")
RULE_ID_INPUT_PATTERN = rf"^[A-Za-z0-9۰-۹٠-٩._‐‑–{_BIDI_CONTROLS}-]+$"
_RULE_CITATION = re.compile(rf"(?<![\w-]){_RULE_ID}(?![\w-])")


def revision_of(text: str) -> str:
    """SHA-256 of the exact UTF-8 text, with no normalization."""
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def fold(text: str) -> str:
    """Lossy search form of a string."""
    text = unicodedata.normalize("NFC", text)
    text = _DIACRITIC_RE.sub("", text)
    return text.translate(_FOLD).lower()


def _fold_id_text(text: str) -> str:
    # Direction controls can be copied with an ID or occur between its characters.
    # Strip them before checking boundaries so they cannot split a compound code.
    return _ID_BIDI_RE.sub("", fold(text)).translate(_ID_HYPHENS)


def canonical_rule_id(text: str) -> str | None:
    candidate = _fold_id_text(text).strip()
    return candidate.upper() if re.fullmatch(_RULE_ID, candidate) else None


def cited_rule_ids(text: str) -> list[str]:
    """Find standalone identifiers in mention order, skipping repeated citations."""
    matches = _RULE_CITATION.findall(_fold_id_text(text))
    return list(dict.fromkeys(match.upper() for match in matches))


def search_tokens(text: str) -> list[str]:
    """Tokens for matching. A half-space splits a word into its parts and the
    joined form is kept too, so «می‌رود», «می رود» and «میرود» can meet."""
    out: list[str] = []
    for chunk in re.split(r"\s+", fold(text)):
        if not chunk:
            continue
        parts = [p for p in re.split(ZWNJ, chunk) if p]
        joined = "".join(parts)
        for piece in [joined, *parts] if len(parts) > 1 else [joined]:
            out.extend(_TOKEN_RE.findall(piece))
    return out


def stem_variants(token: str) -> set[str]:
    """A token plus forms with common closed-class affixes removed."""
    forms = {token}
    for suf in _SUFFIXES:
        if token.endswith(suf) and len(token) - len(suf) >= 2:
            forms.add(token[: -len(suf)])
    for pre in _PREFIXES:
        if token.startswith(pre) and len(token) - len(pre) >= 2:
            forms.add(token[len(pre):])
    return forms


def is_persian_letter(ch: str) -> bool:
    return bool(ch) and (
        "ء" <= ch <= "غ" or "ف" <= ch <= "ي" or "ٮ" <= ch <= "ۓ" or ch == "ە"
    )
