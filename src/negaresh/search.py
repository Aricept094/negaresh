"""In-memory rule search. No index file, no stemmer: authored aliases plus
closed-class affix variants."""

from __future__ import annotations

import re
from collections import Counter
from functools import lru_cache
from math import log1p
from typing import Any

from .corpus import Corpus, load
from .textutil import canonical_rule_id, cited_rule_ids, fold, search_tokens, stem_variants

_FIELD_WEIGHTS = (("aliases", 5.0), ("title_fa", 4.0), ("title_en", 3.0), ("guidance", 1.5), ("examples_text", 1.0))
_STOP = {"و", "در", "به", "از", "که", "را", "با", "این", "ان", "است", "برای", "یا", "تا", "the", "a", "of", "in", "to", "and", "or", "is"}
_SYMBOL_QUOTES = {"«": "»", "“": "”", '"': '"', "`": "`"}

# A number changes freely in expressions such as «دو تا کتاب». Keep ranges
# like «دو تا پنج» separate so they do not earn a counter-expression match.
_CARDINAL = r"(?:[0-9]+|یک|دو|سه|چهار|پنج|شش|هفت|هشت|نه|ده|یازده|دوازده|سیزده|چهارده|پانزده|شانزده|هفده|هجده|نوزده|بیست|سی|چهل|پنجاه|شصت|هفتاد|هشتاد|نود|صد|هزار)"
_COUNT_EXPRESSION = re.compile(rf"(?<!\w){_CARDINAL}[ \u200c]*تا(?!\w)(?![ \u200c]+{_CARDINAL}(?!\w))")

# Some questions illustrate a relation without naming it. Require both the
# construction and a question about the inference before boosting its rule.
_PREREQUISITE_QUESTION = re.compile(
    r"""(?x)
    (?<!\w)بدون[ \u200c]+(?P<requirement>[^\W\d_]+)
    [^.!?؟؛;\r\n]{0,80}(?<!\w)(?:نمی[ \u200c]*\w+|ممنوع[ ]است)(?!\w)
    [^.!?؟؛;\r\n]{0,25}[.؛،]\s*
    [^.!?؟؛;\r\n]{0,45}(?<!\w)(?P=requirement)(?!\w)
    [^.!?؟؛;\r\n]{0,65}(?<!\w)(?:حتما|قطعا)(?!\w)(?!\s+باید)
    [^.!?؟؛;\r\n]{0,55}[؟?]
    """
)
_ANALOGY_QUESTION = re.compile(
    r"""(?x)
    (?<!\w)(?:مثل|مانند|شبیه)[ \u200c]+[^.!?؟؛;،\r\n]{1,55}
    (?:،\s*|\s+)(?:پس|بنابراین)\s+[^.!?؟؛;\r\n]{1,80}[.؛]\s*
    [^.!?؟؛;\r\n]{0,45}(?<!\w)(?:ایراد|اعتبار|درستی)
    [^.!?؟؛;\r\n]{0,22}(?<!\w)(?:دلیل|استدلال|نتیجه)(?!\w)
    [^.!?؟؛;\r\n]{0,45}[؟?]
    """
)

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
            "alias_phrases_with_boundaries": [
                key for a in ordinary_aliases if len(a) >= 3 and (key := _phrase_key(a)).strip()
            ],
            "examples": {ex[key]: ex for ex in rule.get("examples", [])
                         for key in ("wrong", "right", "ok") if key in ex},
            "literal_titles": {rule["title_fa"].casefold(), rule["title_en"].casefold()},
            "alias_phrases": aliases,
            "title_phrase": _phrase_key(fold(rule.get("title_fa", ""))),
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


def _phrase_key(folded: str) -> str:
    """Pad word boundaries for phrase matching and keep sentence breaks distinct."""
    separated = re.sub(r"[.!?؟؛;]+", " | ", folded)
    words = re.sub(r"[^\w|]+", " ", separated).split()
    return " " + " ".join(words).strip(" |") + " "


def search(
    query: str,
    *,
    category: str | None = None,
    profile_id: str | None = None,
    limit: int = 5,
    corpus: Corpus | None = None,
    context_text: str | None = None,
) -> list[dict[str, Any]]:
    corpus = corpus or load()
    exact_id = canonical_rule_id(query)
    citations = cited_rule_ids(query) if exact_id is None else [exact_id]
    if citations and exact_id is None:
        prefixes = {rid[:3] for rid in corpus.rules.keys() | corpus.tombstones.keys()}
        citations = [rid for rid in citations if rid[:3] in prefixes]
    if citations:
        return [
            {"rule": rule, "match_rationale": "rule_id", "applies_to_profile": _applies(rule, profile_id)}
            for rid in citations
            if (rule := corpus.rule(rid)) is not None and (not category or rule["category"] == category)
        ][:limit]

    options = {"category": category, "profile_id": profile_id, "corpus": corpus}
    if not context_text or query.strip() == context_text.strip():
        return _rank_rules(query, limit=limit, **options)
    depth = max(8, limit * 2)
    query_hits = _rank_rules(query, limit=depth, **options)
    context_hits = _rank_rules(context_text, limit=depth, **options)
    if not query_hits or not context_hits:
        return (query_hits or context_hits)[:limit]

    by_query = {hit["rule"]["id"]: (i, hit) for i, hit in enumerate(query_hits, 1)}
    by_context = {hit["rule"]["id"]: (i, hit) for i, hit in enumerate(context_hits, 1)}
    combined = []
    for rid in sorted(by_query.keys() | by_context.keys()):
        query_rank, direct = by_query.get(rid, (0, None))
        context_rank, supporting = by_context.get(rid, (0, None))
        # Keep explicit lookups ahead of contextual discovery. A verbatim
        # corpus example can otherwise supply more precise evidence than a topic.
        direct_exact = direct and direct["match_rationale"] in {"title", "alias", "example"}
        context_example = bool(supporting and supporting.get("matched_example"))
        band = 2 if direct_exact else int(context_example)
        score = (1 / (4 + query_rank) if query_rank else 0) + (0.8 / (4 + context_rank) if context_rank else 0)
        if direct_exact:
            score = -query_rank
        hit = dict(direct or supporting)
        if not direct_exact and (context_example or not direct):
            hit["match_rationale"] = "context_example" if context_example else "context"
        if context_example and not hit.get("matched_example"):
            hit["matched_example"] = supporting["matched_example"]
        combined.append((band, score, rid, hit))
    combined.sort(key=lambda result: (-result[0], -result[1], result[2]))
    return [hit for _, _, _, hit in combined[:limit]]


def _rank_rules(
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
    written = query.strip() or query.strip(" \t\r\n")
    literal = written.casefold()
    quoted_symbol = written[1:-1] if len(written) > 2 and _SYMBOL_QUOTES.get(written[0]) == written[-1] else ""
    if any(ch.isalnum() for ch in quoted_symbol):
        quoted_symbol = ""
    q_fold = fold(query).strip()
    query_phrase = _phrase_key(q_fold)
    has_counter = bool(_COUNT_EXPRESSION.search(q_fold))
    reasoning_matches = {
        rid for rid, pattern in (("GRM-051", _PREREQUISITE_QUESTION), ("DSC-009", _ANALOGY_QUESTION))
        if pattern.search(q_fold)
    }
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
        elif literal in entry["literal_aliases"] or quoted_symbol in entry["literal_aliases"]:
            exact, score, rationale = 3, 20.0, "alias"
        elif written in entry["examples"]:
            exact, score, rationale = 2, 20.0, "example"
        elif q_fold and q_fold in entry["alias_phrases"]:
            exact = 1
            score += 20.0
            rationale = "alias"
        elif q_fold and len(q_fold) >= 3 and (
            query_phrase.strip() and (
                any(query_phrase in a or (" " in a.strip() and a in query_phrase)
                    for a in entry["alias_phrases_with_boundaries"])
                or query_phrase in entry["title_phrase"]
            )
        ):
            score += 8.0
            rationale = "normalized"
        if has_counter and entry["has_counter_alias"] and not exact:
            score += 12.0
            rationale = "normalized"
        if rid in reasoning_matches and not exact:
            score += 14.0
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
