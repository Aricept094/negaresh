"""Command line: serve (MCP over stdio), doctor, corpus-info, and helpers that do
the server's work without a running server (check, validate, search, rule, profile).
Each helper runs once and exits, so a skill can call it only when it needs it."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import stat
import tempfile
import sys
from importlib import metadata
from pathlib import Path

from . import SCHEMA_VERSION, __version__


def _out(obj: object) -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    json.dump(obj, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")


def _doctor() -> dict[str, object]:
    from .corpus import load
    info: dict[str, object] = {"package": __version__, "schema": SCHEMA_VERSION, "python": sys.version.split()[0]}
    try:
        info["mcp_sdk"] = metadata.version("mcp")
    except metadata.PackageNotFoundError:
        info["mcp_sdk"] = None
    try:
        from .mechanics import MECHANICS_VERSION

        corpus = load()
        info.update(corpus_version=corpus.version, mechanics_version=MECHANICS_VERSION,
                    rules=len(corpus.rules), profiles=len(corpus.profiles),
                    variant_spellings=len(corpus.lexicon.get("variant_spellings", {})), search_backend="in_memory_scan",
                    healthy=True)
        info.update(corpus.rule_counts())
    except Exception as exc:
        info.update(healthy=False, problem=type(exc).__name__)
    return info


def _read_text(path: str | Path) -> str | None:
    try:
        with open(path, encoding="utf-8", newline="") as fh:
            return fh.read()
    except UnicodeDecodeError:
        print(f"negaresh: {path} is not UTF-8 text", file=sys.stderr)
    except OSError as exc:
        print(f"negaresh: cannot read {path}: {exc.strerror}", file=sys.stderr)
    return None


def _unique_json_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    fields: dict[str, object] = {}
    for key, value in pairs:
        if key in fields:
            raise ValueError(f"duplicate field {ascii(key)}")
        fields[key] = value
    return fields


def _output_state(destination: Path) -> tuple[int, ...] | None:
    try:
        entry = destination.lstat()
    except FileNotFoundError:
        return None
    return (entry.st_dev, entry.st_ino, entry.st_mode, entry.st_size, entry.st_mtime_ns, entry.st_ctime_ns)


def _write_revised(destination: Path, text: str, expected_state: tuple[int, ...] | None,
                   *, original: str | None = None) -> bool:
    """Replace the output file only after the complete UTF-8 result has been written."""
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="", dir=destination.parent,
                                         prefix=".negaresh-", delete=False) as out:
            temporary = Path(out.name)
            out.write(text)
        if destination.is_file():
            temporary.chmod(stat.S_IMODE(destination.stat().st_mode))
        if original is not None:
            expected = original.encode("utf-8")
            with destination.open("rb") as current:
                if current.read(len(expected) + 1) != expected:
                    print(f"negaresh: cannot write {destination}: the original changed during validation",
                          file=sys.stderr)
                    return False
        if _output_state(destination) != expected_state:
            print(f"negaresh: cannot write {destination}: the output changed during validation", file=sys.stderr)
            return False
        os.replace(temporary, destination)
        temporary = None
        return True
    except OSError as exc:
        print(f"negaresh: cannot write {destination}: {exc.strerror}", file=sys.stderr)
        return False
    finally:
        if temporary is not None:
            temporary.chmod(stat.S_IWRITE | stat.S_IREAD)
            temporary.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="negaresh")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_serve = sub.add_parser("serve", help="run the MCP server (stdio by default; --http for Streamable HTTP)")
    p_serve.add_argument("--http", action="store_true", help="serve Streamable HTTP at /mcp instead of stdio")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8000)
    p_serve.add_argument("--allowed-host", action="append", default=[],
                         help="extra Host header to accept, such as a tunnel's domain (repeatable)")
    p_serve.add_argument("--allow-any-host", action="store_true",
                         help="turn off Host header checks (only behind a proxy you control)")
    sub.add_parser("doctor", help="print health and version metadata as JSON")
    sub.add_parser("corpus-info", help="print corpus metadata as JSON")
    p_check = sub.add_parser("check", help="run mechanical checks on a UTF-8 text file")
    p_check.add_argument("file")
    p_check.add_argument("--profile")
    p_check.add_argument("--protect", metavar="SPANS.json", help="JSON list of protected offsets or locators in the source file")
    p_check.add_argument("--chunked", action="store_true", help="check a whole document with quotation and code context")
    p_check.add_argument("--chunk-size", type=int, help="check the whole document with this maximum chunk length")
    p_valid = sub.add_parser("validate", help="validate edits to a UTF-8 text file (the same check as validate_patches)")
    p_valid.add_argument("file", help="the original text, exactly as it was checked")
    p_valid.add_argument("patches", help="JSON file: a list of patches, or an object with 'patches' and "
                                         "optional 'text_revision' and 'protected_spans', or a chunked document edit plan")
    p_valid.add_argument("--out", help="write the revised text to this file when validation passes")
    p_search = sub.add_parser("search", help="search the rules")
    p_search.add_argument("query")
    p_search.add_argument("--profile")
    p_search.add_argument("--context", dest="context_text", help="sentence that helps rank matches for the query")
    p_search.add_argument("--category", help="restrict results to a rule category")
    p_search.add_argument("--limit", type=int, help="maximum number of results (1–8)")
    p_rule = sub.add_parser("rule", help="print one rule in full")
    p_rule.add_argument("rule_id")
    p_profile = sub.add_parser("profile", help="print a profile's conventions, or the list of profiles")
    p_profile.add_argument("profile_id", nargs="?")
    args = parser.parse_args(argv)

    if args.cmd == "serve":
        if args.http:
            from .server import serve_http
            asyncio.run(serve_http(args.host, args.port, args.allowed_host, args.allow_any_host))
        else:
            from .server import serve
            asyncio.run(serve())
        return 0
    if args.cmd == "doctor":
        info = _doctor()
        _out(info)
        return 0 if info.get("healthy") else 1
    from . import api
    if args.cmd == "corpus-info":
        _out(api.call("get_profile", {})[0]["data"])
    elif args.cmd == "check":
        if args.chunk_size is not None and not 1 <= args.chunk_size <= api.MAX_TEXT:
            p_check.error(f"--chunk-size must be between 1 and {api.MAX_TEXT} code points")
        text = _read_text(args.file)
        if text is None:
            return 2
        ctx = {"context": {"profile_id": args.profile}} if args.profile else {}
        spans = []
        if args.protect:
            raw = _read_text(args.protect)
            if raw is None:
                return 2
            try:
                spans = json.loads(raw, object_pairs_hook=_unique_json_fields)
            except ValueError as exc:
                print(f"negaresh: invalid protected spans JSON: {exc}", file=sys.stderr)
                return 2
        if (args.chunked or args.chunk_size is not None) and text:
            from .document import document_chunks, project_detected_spans
            from pydantic import ValidationError
            from . import mechanics, patches
            from .corpus import load

            try:
                scope = api.ProtectedSpansInput(protected_spans=spans)
                context = api.Context(profile_id=args.profile)
            except ValidationError as exc:
                print(f"negaresh: invalid check arguments: {exc.errors()[0]['msg']}", file=sys.stderr)
                return 2
            manual, issues = patches.resolve_spans(text, [sp.model_dump() for sp in scope.protected_spans])
            if issues:
                _out(api.envelope("invalid_input", {"span_issues": issues}, error={
                    "code": "protected_span_unresolved", "message": "A document span could not be resolved.",
                    "retryable": True, "suggested_action": "Supply unique locators or exact document offsets."}))
                return 1
            chunks = []
            outcomes = {"findings_omitted": 0, "auto_patch_set_omitted": 0}
            detected, structure = mechanics.detect_protected_with_structure(text)
            pieces = document_chunks(text, args.chunk_size or api.MAX_TEXT, manual, detected_spans=detected)
            findings = iter(mechanics.document_findings(
                text, context.profile_id, manual, detected_spans=detected,
            ))
            finding = next(findings, None)
            spanning = []
            for start, chunk, protected in pieces:
                end = start + len(chunk)
                local = []
                edges = patches.ProtectedRanges([span for span in protected if span["kind"] == "chunk_edge"])
                while finding is not None and (finding["start"] < end or end == len(text)):
                    candidate = finding["candidate_patch"]
                    inside = finding["end"] <= end
                    touches_edge = inside and candidate is not None and edges.touched(
                        chunk, candidate["start"] - start, candidate["end"] - start, candidate["after"],
                    )
                    if inside and not touches_edge:
                        if candidate is not None:
                            candidate = {**candidate, "start": candidate["start"] - start, "end": candidate["end"] - start}
                        local.append({**finding, "start": finding["start"] - start,
                                      "end": finding["end"] - start, "candidate_patch": candidate})
                    else:
                        spanning.append({**finding, "action": "flag"})
                    finding = next(findings, None)
                args_for_chunk = api.CheckMechanicsInput(text=chunk, protected_spans=protected, context=context)
                env = api.check_mechanics(args_for_chunk, precomputed_findings=local,
                                          detected_spans=project_detected_spans(detected, start, end))
                if env["error"]:
                    _out(env)
                    return 1
                data = env["data"]
                chunks.append({"start": start, "end": end, "original_text": chunk, "check": data})
                for field in outcomes:
                    outcomes[field] += data[field]
            mechanics.screen_automatic_patches(
                text, [(chunk["start"], chunk["check"]) for chunk in chunks],
                [*manual, *detected], structure, set(load().rules),
            )
            outcomes["findings_omitted"] += max(0, len(spanning) - mechanics.MAX_FINDINGS)
            _out({"document_revision": patches.checked_revision(text, manual), "protected_spans": manual,
                  "truncated": any(outcomes.values()), **outcomes, "chunks": chunks,
                  "spanning_findings": spanning[:mechanics.MAX_FINDINGS]})
            return 0
        env, is_error = api.call("check_mechanics", {"text": text, "protected_spans": spans, **ctx})
        _out(env)
        return 1 if is_error else 0
    elif args.cmd == "validate":
        from .textutil import revision_of
        source = Path(args.file)
        destination = None
        output_state = None
        if args.out:
            try:
                source = source.resolve()
                destination = Path(args.out).resolve()
                output_state = _output_state(destination)
            except (OSError, RuntimeError) as exc:
                print(f"negaresh: cannot resolve validation paths: {exc}", file=sys.stderr)
                return 2
        text = _read_text(source)
        raw = _read_text(args.patches)
        if text is None or raw is None:
            return 2
        try:
            spec = json.loads(raw, object_pairs_hook=_unique_json_fields)
        except ValueError as exc:
            print(f"negaresh: invalid edit plan JSON in {args.patches}: {exc}", file=sys.stderr)
            return 2
        if isinstance(spec, list):
            spec = {"patches": spec}
        if not isinstance(spec, dict):
            print(f"negaresh: {args.patches} must hold a list of patches or an object with 'patches'", file=sys.stderr)
            return 2
        hide_text = spec.get("include_revised_text") is False
        if args.out and hide_text:
            spec = {**spec, "include_revised_text": True}
        if "document_revision" in spec:
            from .document import validate_document
            env = validate_document(text, spec)
            is_error = env["status"] != "ok"
        else:
            payload = {"text_revision": revision_of(text), **spec, "original_text": text}
            env, is_error = api.call("validate_patches", payload)
        data = env.get("data") or {}
        valid = not is_error and env.get("status") == "ok" and data.get("valid") is True
        if destination is not None and valid and isinstance(data.get("revised_text"), str):
            if not _write_revised(destination, data["revised_text"], output_state,
                                  original=text if destination == source else None):
                return 2
            if hide_text:
                data["revised_text"] = None
        _out(env)
        return 0 if valid else 1
    elif args.cmd == "search":
        ctx = {"context": {"profile_id": args.profile}} if args.profile else {}
        options = {"limit": args.limit} if args.limit is not None else {}
        env, is_error = api.call("search_rules", {
            "query": args.query, "context_text": args.context_text, "category": args.category, **options, **ctx,
        })
        _out(env)
        return 1 if is_error else 0
    elif args.cmd == "rule":
        env, is_error = api.call("get_rule", {"rule_id": args.rule_id})
        _out(env)
        return 1 if is_error or env.get("status") != "ok" else 0
    elif args.cmd == "profile":
        env, is_error = api.call("get_profile", {"profile_id": args.profile_id} if args.profile_id else {})
        _out(env)
        return 1 if is_error else 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
