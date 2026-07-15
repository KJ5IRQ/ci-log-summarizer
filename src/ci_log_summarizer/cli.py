"""CLI for deterministic CI log summaries."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from . import __version__
from .model import Event
from .parser import LogReadError, summarize_file, summarize_lines
from .profile import ProfileError, load_profile
from .sanitize import normalize_text, safe_error_detail, safe_label


def _nonnegative(value: str) -> int:
    try:
        parsed = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("must be an integer") from error
    if parsed < 0:
        raise argparse.ArgumentTypeError("must be non-negative")
    return parsed


def _label(value: str) -> str:
    if value == "-":
        return "<stdin>"
    return safe_label(Path(value).name or value, "<unnamed log>")


def _event_json(event: Event) -> dict[str, Any]:
    return {"context": list(event.context), "kind": event.kind, "location": event.location, "message": event.message, "source_line": event.source_line}


class _SafeArgumentParser(argparse.ArgumentParser):
    """Keep invalid invocation diagnostics safe for terminal rendering."""

    def error(self, message: str) -> None:
        super().error(normalize_text(message).replace("\t", " "))


def build_parser() -> argparse.ArgumentParser:
    parser = _SafeArgumentParser(prog="ci-log-summarizer", description="Extract common failures from plain-text CI logs without executing them.")
    parser.add_argument("logs", nargs="+", metavar="LOG")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    parser.add_argument("--context", type=_nonnegative, default=3, help="preceding lines retained per event (default: 3)")
    parser.add_argument("--max-events", type=_nonnegative, default=100, help="maximum unique events per log (default: 100)")
    parser.add_argument("--profile", metavar="FILE", help="strict JSON custom-diagnostic profile")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.logs.count("-") > 1:
        parser.error("at most one '-' log operand is allowed")
    try:
        profile = load_profile(args.profile) if args.profile else None
    except ProfileError as error:
        print(f"ci-log-summarizer: {error}", file=sys.stderr)
        return 2
    reports: list[dict[str, Any]] = []
    found = False
    failed_read = False
    for value in args.logs:
        try:
            if value == "-":
                summary = summarize_lines(sys.stdin, context_lines=args.context, max_events=args.max_events, profile=profile)
            else:
                summary = summarize_file(value, context_lines=args.context, max_events=args.max_events, profile=profile)
        except (OSError, UnicodeDecodeError) as error:
            error = LogReadError(f"cannot read <stdin>: {safe_error_detail(error)}")
            reports.append({"log": _label(value), "error": {"code": "read-error", "message": str(error)}})
            failed_read = True
            continue
        except LogReadError as error:
            reports.append({"log": _label(value), "error": {"code": "read-error", "message": str(error)}})
            failed_read = True
            continue
        events = list(summary.events)
        found = found or bool(events)
        reports.append({"log": _label(value), "events": [_event_json(event) for event in events]})
    reports.sort(key=lambda item: (item["log"], json.dumps(item, sort_keys=True, separators=(",", ":"))))
    if args.format == "json":
        print(json.dumps({"logs": reports, "schema_version": 1}, sort_keys=True, separators=(",", ":")))
    else:
        for report in reports:
            if "error" in report:
                print(f"ci-log-summarizer: {report['log']}: {report['error']['message']}", file=sys.stderr)
                continue
            for event in report["events"]:
                location = f" [{event['location']}]" if event["location"] else ""
                print(f"{report['log']}:{event['source_line']}: {event['kind']}{location}: {event['message']}")
                for line in event["context"]:
                    print(f"  | {line}")
    if failed_read:
        return 2
    return 1 if found else 0
