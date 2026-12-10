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
    except Exception as exc:
        info.update(healthy=False, problem=type(exc).__name__)
    return info


def _read_text(path: str) -> str | None:
    try:
        with open(path, encoding="utf-8", newline="") as fh:
            return fh.read()
    except UnicodeDecodeError:
        print(f"negaresh: {path} is not UTF-8 text", file=sys.stderr)
    except OSError as exc:
        print(f"negaresh: cannot read {path}: {exc.strerror}", file=sys.stderr)
    return None


def _write_revised(path: str, text: str) -> bool:
    """Replace the output file only after the complete UTF-8 result has been written."""
    temporary: Path | None = None
    try:
        destination = Path(path).resolve()
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="", dir=destination.parent,
                                         prefix=".negaresh-", delete=False) as out:
            temporary = Path(out.name)
            out.write(text)
        if destination.is_file():
            temporary.chmod(stat.S_IMODE(destination.stat().st_mode))
        os.replace(temporary, destination)
        temporary = None
        return True
    except OSError as exc:
        print(f"negaresh: cannot write {path}: {exc.strerror}", file=sys.stderr)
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
                spans = json.loads(raw)
            except json.JSONDecodeError as exc:
                print(f"negaresh: invalid protected spans JSON: {exc.msg}", file=sys.stderr)
                return 2
        if (args.chunked or args.chunk_size is not None) and text:
            from .document import document_chunks, project_detected_spans
            from pydantic import ValidationError
            from . import mechanics, patches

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
            detected = mechanics.detect_protected(text)
            pieces = list(document_chunks(text, args.chunk_size or api.MAX_TEXT, manual, detected_spans=detected))
            protected_document = [*manual, *(
                {**span, "start": span["start"] + start, "end": span["end"] + start}
                for start, _, protected in pieces for span in protected if span["kind"] == "document"
            )]
            advisories = iter(mechanics.document_advisory_findings(
                text, context.profile_id, protected_document, detected_spans=detected,
            ))
            finding = next(advisories, None)
            spanning = []
            for start, chunk, protected in pieces:
                end = start + len(chunk)
                local = []
                while finding is not None and finding["start"] < end:
                    candidate = finding["candidate_patch"]
                    if finding["end"] <= end:
                        if candidate is not None:
                            candidate = {**candidate, "start": candidate["start"] - start, "end": candidate["end"] - start}
                        local.append({**finding, "start": finding["start"] - start,
                                      "end": finding["end"] - start, "candidate_patch": candidate})
                    else:
                        ids = finding.pop("rule_ids_override")
                        if candidate is not None:
                            candidate = {**candidate, "rule_ids": ids}
                        spanning.append({**finding, "rule_ids": ids, "candidate_patch": candidate})
                    finding = next(advisories, None)
                args_for_chunk = api.CheckMechanicsInput(text=chunk, protected_spans=protected, context=context)
                env = api.check_mechanics(args_for_chunk, advisory_findings=local,
                                          detected_spans=project_detected_spans(detected, start, end))
                if env["error"]:
                    _out(env)
                    return 1
                data = env["data"]
                chunks.append({"start": start, "end": end, "original_text": chunk, "check": data})
                for field in outcomes:
                    outcomes[field] += data[field]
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
        text = _read_text(args.file)
        raw = _read_text(args.patches)
        if text is None or raw is None:
            return 2
        try:
            spec = json.loads(raw)
        except json.JSONDecodeError as exc:
            print(f"negaresh: {args.patches} is not valid JSON: {exc.msg}", file=sys.stderr)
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
        if args.out and valid and isinstance(data.get("revised_text"), str):
            if not _write_revised(args.out, data["revised_text"]):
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
