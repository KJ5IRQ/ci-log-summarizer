"""Deterministic, text-only extraction of common CI diagnostics."""

from __future__ import annotations

import re
from collections import deque
from collections.abc import Iterable
from pathlib import Path

from .model import Event, Summary
from .profile import Profile

GITHUB_ERROR = re.compile(r"^::error(?:\s+(?P<attributes>[^:]*))?::(?P<message>.*)$")
COMPILER_ERROR = re.compile(r"^(?P<file>[^:\n]+):(?P<line>\d+)(?::(?P<column>\d+))?:\s*(?:fatal\s+)?error:\s*(?P<message>.+)$", re.IGNORECASE)
PYTEST_FAILURE = re.compile(r"^FAILED\s+(?P<node>\S+)\s+-\s+(?P<message>.+)$")
UNITTEST_FAILURE = re.compile(r"^(?P<kind>FAIL|ERROR):\s+(?P<test>.+)$")


class LogReadError(Exception):
    """Raised when a log cannot be read as UTF-8 text."""


def _normalize_line(line: str) -> str:
    """Remove terminal controls from one physical log line.

    Logs are untrusted. Complete CSI and string-control sequences are removed
    as units; an incomplete CSI or string control consumes the remainder of
    its line. Other C0/C1 controls, including stray ESC bytes, are discarded.
    Tabs are retained because they are useful in diagnostics and harmless in
    the plain-text output format.
    """

    normalized: list[str] = []
    index = 0
    length = len(line)
    while index < length:
        character = line[index]
        codepoint = ord(character)

        # ESC [ and C1 CSI: remove through the final byte, or fail closed at
        # the end of an incomplete sequence.
        if character == "\x1b" and index + 1 < length and line[index + 1] == "[":
            index += 2
            while index < length and not ("@" <= line[index] <= "~"):
                index += 1
            if index >= length:
                break
            index += 1
            continue
        if character == "\x9b":
            index += 1
            while index < length and not ("@" <= line[index] <= "~"):
                index += 1
            if index >= length:
                break
            index += 1
            continue

        # ESC ] and C1 OSC, plus the other ECMA-48 string controls. Their
        # payload ends at BEL or ST (ESC \\ / C1 ST); an unterminated payload
        # is not allowed to leak into an Event.
        string_control = (
            (character == "\x1b" and index + 1 < length and line[index + 1] in "]P^_")
            or character in "\x90\x9d\x9e\x9f"
        )
        if string_control:
            index += 2 if character == "\x1b" else 1
            while index < length:
                if line[index] in "\x07\x9c":
                    index += 1
                    break
                if line[index] == "\x1b" and index + 1 < length and line[index + 1] == "\\":
                    index += 2
                    break
                index += 1
            else:
                break
            continue

        # Consume a conventional two-byte escape sequence. For malformed
        # escapes, dropping ESC alone still guarantees no control survives.
        if character == "\x1b":
            if index + 1 < length and "0" <= line[index + 1] <= "~":
                index += 2
            else:
                index += 1
            continue
        if codepoint < 0x20 and character != "\t" or 0x7F <= codepoint <= 0x9F:
            index += 1
            continue
        normalized.append(character)
        index += 1
    return "".join(normalized)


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


def summarize_lines(lines: Iterable[str], *, context_lines: int = 3, max_events: int = 100, profile: Profile | None = None) -> Summary:
    """Extract unique failures from an incrementally supplied sequence of lines.

    Each item is one physical line and may retain its LF or CRLF terminator.
    Only ``context_lines`` normalized predecessors and ``max_events`` events
    are retained. Iteration stops as soon as the event limit is reached.
    """

    if context_lines < 0 or max_events < 0:
        raise ValueError("context_lines and max_events must be non-negative")
    if max_events == 0:
        return Summary(())
    events: list[Event] = []
    seen: set[tuple[str, str | None, str]] = set()
    context: deque[str] = deque(maxlen=context_lines)
    for source_line, raw_line in enumerate(lines, start=1):
        # Splitting only at LF keeps source lines tied to physical CI-log lines;
        # remaining line-ending/control characters are handled by normalization.
        if raw_line.endswith("\n"):
            raw_line = raw_line[:-1]
        if raw_line.endswith("\r"):
            raw_line = raw_line[:-1]
        line = _normalize_line(raw_line)
        event = _event_for_line(line, source_line, tuple(context), profile)
        if event is None:
            context.append(line)
            continue
        key = (event.kind, event.location, event.message)
        if key in seen:
            context.append(line)
            continue
        seen.add(key)
        events.append(event)
        if len(events) >= max_events:
            break
        context.append(line)
    return Summary(tuple(events))


def summarize_text(text: str, *, context_lines: int = 3, max_events: int = 100, profile: Profile | None = None) -> Summary:
    """Compatibility wrapper around :func:`summarize_lines` for a text value."""

    return summarize_lines(text.split("\n"), context_lines=context_lines, max_events=max_events, profile=profile)


def summarize_file(path: str | Path, *, context_lines: int = 3, max_events: int = 100, profile: Profile | None = None) -> Summary:
    source = Path(path)
    try:
        with source.open(encoding="utf-8") as log:
            return summarize_lines(log, context_lines=context_lines, max_events=max_events, profile=profile)
    except (OSError, UnicodeDecodeError) as error:
        raise LogReadError(f"cannot read {source.name}: {error}") from error
