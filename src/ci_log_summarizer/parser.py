"""Deterministic, text-only extraction of common CI diagnostics."""

from __future__ import annotations

import re
from pathlib import Path

from .model import Event, Summary
from .profile import Profile

GITHUB_ERROR = re.compile(r"^::error(?:\s+(?P<attributes>[^:]*))?::(?P<message>.*)$")
COMPILER_ERROR = re.compile(r"^(?P<file>[^:\n]+):(?P<line>\d+)(?::(?P<column>\d+))?:\s*(?:fatal\s+)?error:\s*(?P<message>.+)$", re.IGNORECASE)
PYTEST_FAILURE = re.compile(r"^FAILED\s+(?P<node>\S+)\s+-\s+(?P<message>.+)$")
UNITTEST_FAILURE = re.compile(r"^(?P<kind>FAIL|ERROR):\s+(?P<test>.+)$")


class LogReadError(Exception):
    """Raised when a log cannot be read as UTF-8 text."""


def _github_location(attributes: str | None) -> str | None:
    if not attributes:
        return None
    values: dict[str, str] = {}
    for part in attributes.split(","):
        key, separator, value = part.partition("=")
        if separator:
            values[key.strip()] = value.strip()
    if "file" not in values:
        return None
    location = values["file"]
    if values.get("line"):
        location += f":{values['line']}"
    if values.get("col"):
        location += f":{values['col']}"
    return location


def _event_for_line(line: str, source_line: int, context: tuple[str, ...], profile: Profile | None = None) -> Event | None:
    if match := GITHUB_ERROR.match(line):
        return Event("github-error", match.group("message").strip() or "GitHub Actions error", source_line, _github_location(match.group("attributes")), context)
    if match := COMPILER_ERROR.match(line):
        location = f"{match.group('file')}:{match.group('line')}"
        if match.group("column"):
            location += f":{match.group('column')}"
        return Event("compiler-error", match.group("message").strip(), source_line, location, context)
    if match := PYTEST_FAILURE.match(line):
        return Event("pytest-failure", match.group("message").strip(), source_line, match.group("node"), context)
    if match := UNITTEST_FAILURE.match(line):
        return Event(f"unittest-{match.group('kind').lower()}", match.group("test").strip(), source_line, None, context)
    if profile:
        for diagnostic in profile.diagnostics:
            if match := diagnostic.pattern.match(line):
                return Event(diagnostic.kind, match.group("message").strip(), source_line, match.groupdict().get("location"), context)
    return None


def summarize_text(text: str, *, context_lines: int = 3, max_events: int = 100, profile: Profile | None = None) -> Summary:
    """Extract unique failures without running any commands embedded in a log."""

    if context_lines < 0 or max_events < 0:
        raise ValueError("context_lines and max_events must be non-negative")
    lines = text.splitlines()
    if max_events == 0:
        return Summary(())
    events: list[Event] = []
    seen: set[tuple[str, str | None, str]] = set()
    for index, line in enumerate(lines):
        context = tuple(lines[max(0, index - context_lines):index])
        event = _event_for_line(line, index + 1, context, profile)
        if event is None:
            continue
        key = (event.kind, event.location, event.message)
        if key in seen:
            continue
        seen.add(key)
        events.append(event)
        if len(events) >= max_events:
            break
    return Summary(tuple(events))


def summarize_file(path: str | Path, *, context_lines: int = 3, max_events: int = 100, profile: Profile | None = None) -> Summary:
    source = Path(path)
    try:
        return summarize_text(source.read_text(encoding="utf-8"), context_lines=context_lines, max_events=max_events, profile=profile)
    except (OSError, UnicodeDecodeError) as error:
        raise LogReadError(f"cannot read {source.name}: {error}") from error
