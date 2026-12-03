"""In-memory rule search. No index file, no stemmer: authored aliases plus
closed-class affix variants."""

from __future__ import annotations

import re
from collections import Counter
from functools import lru_cache
from math import log1p
from typing import Any

from .corpus import Corpus, load
from .textutil import canonical_rule_id, fold, search_tokens, stem_variants

_FIELD_WEIGHTS = (("aliases", 5.0), ("title_fa", 4.0), ("title_en", 3.0), ("guidance", 1.5), ("examples_text", 1.0))
_STOP = {"و", "در", "به", "از", "که", "را", "با", "این", "ان", "است", "برای", "یا", "تا", "the", "a", "of", "in", "to", "and", "or", "is"}

# A number changes freely in expressions such as «دو تا کتاب». Keep ranges
# like «دو تا پنج» separate so they do not earn a counter-expression match.
_CARDINAL = r"(?:[0-9]+|یک|دو|سه|چهار|پنج|شش|هفت|هشت|نه|ده|یازده|دوازده|سیزده|چهارده|پانزده|شانزده|هفده|هجده|نوزده|بیست|سی|چهل|پنجاه|شصت|هفتاد|هشتاد|نود|صد|هزار)"
_COUNT_EXPRESSION = re.compile(rf"(?<!\w){_CARDINAL}[ \u200c]*تا(?!\w)(?![ \u200c]+{_CARDINAL}(?!\w))")

# These terms describe registers in the authored exception text. They affect
# discovery only. The rule's explicit profiles still decide applicability.
_EXCEPTION_TERMS = {
    "literary": ("شعر", "داستان", "ادبی"),
    "conversational": ("گفتار", "گفتاری", "محاوره", "گفت‌وگو"),
    "technical_instructional": ("دستورالعمل", "راهنمای فنی"),
    "persuasive_marketing_social": ("تبلیغی", "تبلیغاتی"),
    "journalistic": ("خبر", "روزنامه", "مطبوعاتی"),
    "academic": ("نوشتهٔ علمی", "متن علمی", "مقالهٔ پژوهشی"),
    "professional": ("متن اداری", "نامهٔ اداری", "قرارداد"),
}


def _examples_text(rule: dict[str, Any]) -> str:
    parts: list[str] = []
    for ex in rule.get("examples", []):
        parts.extend(str(v) for k, v in ex.items() if k in ("right", "wrong", "ok", "note"))
    parts.extend(rule.get("exceptions", []))
    return " ".join(parts)


@lru_cache(maxsize=1)
def _index() -> dict[str, dict[str, Any]]:
    return _build_index(load())


def _build_index(corpus: Corpus) -> dict[str, dict[str, Any]]:
    frequencies: Counter[str] = Counter()
    index: dict[str, dict[str, Any]] = {}
    for rid, rule in corpus.rules.items():
        fields: dict[str, set[str]] = {}
        for name, _ in _FIELD_WEIGHTS:
            if name == "examples_text":
                raw = _examples_text(rule)
            elif name == "aliases":
                raw = " ".join(rule.get("aliases", []))
            else:
                raw = str(rule.get(name, ""))
            toks: set[str] = set()
            for tok in search_tokens(raw):
                toks |= stem_variants(tok)
            fields[name] = toks
        frequencies.update(set().union(*fields.values()))
        exceptions = " ".join(rule.get("exceptions", []))
        aliases = [fold(alias) for alias in rule.get("aliases", [])]
        ordinary_aliases = [alias for alias in aliases if not _COUNT_EXPRESSION.fullmatch(alias)]
        index[rid] = {
            "exception_registers": {profile for profile, terms in _EXCEPTION_TERMS.items()
                                    if any(term in exceptions for term in terms)},
            "fields": fields,
            "term_scores": {},
            "literal_aliases": {a.casefold() for a in rule.get("aliases", [])},
            "has_counter_alias": len(ordinary_aliases) < len(aliases),
            "ordinary_aliases": ordinary_aliases,
            "examples": {ex[key]: ex for ex in rule.get("examples", [])
                         for key in ("wrong", "right", "ok") if key in ex},
            "literal_titles": {rule["title_fa"].casefold(), rule["title_en"].casefold()},
            "alias_phrases": aliases,
            "title": fold(rule.get("title_fa", "")),
        }
    weights = {t: log1p((len(index) - n + 0.5) / (n + 0.5)) for t, n in frequencies.items()}
    # Long spelling lists and example collections have more opportunities
    # to match an incidental word in a question. Normalize within each field.
    for name, field_weight in _FIELD_WEIGHTS:
        average = sum(len(entry["fields"][name]) for entry in index.values()) / max(1, len(index))
        for entry in index.values():
            terms = entry["fields"][name]
            excess = max(0.0, len(terms) - average) / max(1.0, average)
            scale = field_weight / (1.0 + 0.75 * excess)
            scores = entry["term_scores"]
            for term in terms:
                scores[term] = max(scores.get(term, 0.0), weights[term] * scale)
    for entry in index.values():
        del entry["fields"]
    return index


def _applies(rule: dict[str, Any], profile_id: str | None) -> bool:
    profiles = rule.get("profiles", ["all"])
    return profile_id is None or "all" in profiles or profile_id in profiles


def _alias_in_query(alias: str, q_fold: str) -> bool:
    """A long alias may sit anywhere in the query; a short one must be a whole word or phrase."""
    if len(alias) >= 5:
        return alias in q_fold
    return f" {alias} " in f" {q_fold} "


def search(
    query: str,
    *,
    category: str | None = None,
    profile_id: str | None = None,
    limit: int = 5,
    corpus: Corpus | None = None,
) -> list[dict[str, Any]]:
    corpus = corpus or load()
    rule_id = canonical_rule_id(query)
    if rule_id is not None:
        rule = corpus.rule(rule_id)
        if rule is None or (category and rule["category"] != category):
            return []
        return [{"rule": rule, "match_rationale": "rule_id", "applies_to_profile": _applies(rule, profile_id)}]
    index = _index() if corpus is load() else _build_index(corpus)
    written = query.strip()
    literal = written.casefold()
    q_fold = fold(query).strip()
    has_counter = bool(_COUNT_EXPRESSION.search(q_fold))
    q_tokens = [stem_variants(t) for t in dict.fromkeys(search_tokens(query)) if t not in _STOP]
    if not literal:
        return []
    scored: list[tuple[int, float, str, str]] = []
    for rid, entry in index.items():
        rule = corpus.rules[rid]
        if category and rule["category"] != category:
            continue
        score = 0.0
        rationale = "lexical"
        exact = 0
        if literal in entry["literal_titles"]:
            exact, score, rationale = 4, 20.0, "title"
        elif literal in entry["literal_aliases"]:
            exact, score, rationale = 3, 20.0, "alias"
        elif written in entry["examples"]:
            exact, score, rationale = 2, 20.0, "example"
        elif q_fold and q_fold in entry["alias_phrases"]:
            exact = 1
            score += 20.0
            rationale = "alias"
        elif q_fold and len(q_fold) >= 3 and (
            any(q_fold in a or _alias_in_query(a, q_fold) for a in entry["ordinary_aliases"] if len(a) >= 3)
            or q_fold in entry["title"]
        ):
            score += 8.0
            rationale = "normalized"
        if has_counter and entry["has_counter_alias"] and not exact:
            score += 12.0
            rationale = "normalized"
        for variants in q_tokens:
            score += max(entry["term_scores"].get(term, 0.0) for term in variants)
        if score <= 0:
            continue
        if not _applies(rule, profile_id):
            score *= 0.85 if profile_id in entry["exception_registers"] else 0.5
        scored.append((exact, score, rid, rationale))
    scored.sort(key=lambda s: (-s[0], -s[1], s[2]))
    floor = max(2.0, scored[0][1] * 0.25) if scored else 0
    return [
        {"rule": corpus.rules[rid], "match_rationale": rationale, "applies_to_profile": _applies(corpus.rules[rid], profile_id),
         "matched_example": index[rid]["examples"].get(written)}
        for exact, score, rid, rationale in scored[:limit]
        if exact or score >= floor
    ]
