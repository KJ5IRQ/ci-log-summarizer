"""Deterministic, text-only extraction of common CI diagnostics."""

from __future__ import annotations

import re
from collections import deque
from collections.abc import Iterable
from pathlib import Path
from urllib.parse import unquote

from .model import Event, Summary
from .profile import Profile
from .sanitize import normalize_text, safe_error_detail, safe_label

GITHUB_ERROR = re.compile(r"^::error(?:\s+(?P<attributes>[^:]*))?::(?P<message>.*)$")
AZURE_ERROR = re.compile(r"^##\[error\](?P<message>.*)$", re.IGNORECASE)
AZURE_LOG_ISSUE = re.compile(r"^##vso\[task\.logissue\s+(?P<attributes>[^\]]*)\](?P<message>.*)$", re.IGNORECASE)
TEAMCITY_BUILD_PROBLEM = re.compile(r"^##teamcity\[buildProblem(?:\s+(?P<attributes>.*))?\]$")
COMPILER_ERROR = re.compile(r"^(?P<file>[^:\n]+):(?P<line>\d+)(?::(?P<column>\d+))?:\s*(?:fatal\s+)?error:\s*(?P<message>.+)$", re.IGNORECASE)
MSVC_ERROR = re.compile(r"^(?P<file>.+?)\((?P<line>\d+)(?:,(?P<column>\d+))?\):\s*(?:fatal\s+)?error(?:\s+[A-Z]+\d+)?:\s*(?P<message>.+)$", re.IGNORECASE)
GO_COMPILER_ERROR = re.compile(r"^(?P<file>.+\.go):(?P<line>\d+):(?P<column>\d+):\s*(?P<message>.+)$", re.IGNORECASE)
RUST_ERROR_HEADER = re.compile(r"^error(?:\[(?P<code>[A-Z]\d+)\])?:\s*(?P<message>.+)$", re.IGNORECASE)
RUST_LOCATION = re.compile(r"^\s*-->\s+(?P<file>.+):(?P<line>\d+):(?P<column>\d+)\s*$")
PYTEST_FAILURE = re.compile(r"^FAILED\s+(?P<node>\S+)\s+-\s+(?P<message>.+)$")
PYTEST_ERROR = re.compile(r"^ERROR\s+(?P<node>\S+\.py(?:::\S+)?)(?:\s+-\s+(?P<message>.+))?$")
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
            # Split before decoding so a percent-escaped comma cannot create a
            # fake attribute. Decoded values pass through the shared terminal
            # normalizer because they may encode control bytes.
            values[key.strip()] = normalize_text(unquote(value.strip()))
    if "file" not in values:
        return None
    location = values["file"]
    if values.get("line"):
        location += f":{values['line']}"
    if values.get("col"):
        location += f":{values['col']}"
    return location


def _teamcity_attributes(attributes: str) -> dict[str, str] | None:
    """Decode strictly delimited TeamCity service-message attributes."""

    values: dict[str, str] = {}
    index = 0
    escapes = {"|": "|", "'": "'", "n": "\n", "r": "\r", "[": "[", "]": "]"}
    while index < len(attributes):
        while index < len(attributes) and attributes[index].isspace():
            index += 1
        if index >= len(attributes):
            break
        key_start = index
        while index < len(attributes) and (attributes[index].isalnum() or attributes[index] in "_-"):
            index += 1
        if key_start == index or index >= len(attributes) or attributes[index] != "=":
            return None
        key = attributes[key_start:index]
        index += 1
        if index >= len(attributes) or attributes[index] != "'":
            return None
        index += 1
        value: list[str] = []
        while index < len(attributes):
            character = attributes[index]
            if character == "'":
                index += 1
                break
            if character == "|":
                index += 1
                if index >= len(attributes) or attributes[index] not in escapes:
                    return None
                value.append(escapes[attributes[index]])
                index += 1
                continue
            value.append(character)
            index += 1
        else:
            return None
        if index < len(attributes) and not attributes[index].isspace():
            return None
        values[key] = normalize_text("".join(value))
    return values


def _azure_log_issue_attributes(attributes: str) -> dict[str, str] | None:
    values: dict[str, str] = {}
    for part in attributes.split(";"):
        if not part.strip():
            continue
        key, separator, value = part.partition("=")
        if not separator or not key.strip():
            return None
        values[key.strip().lower()] = value.strip()
    return values


def _azure_location(attributes: dict[str, str]) -> str | None:
    source = attributes.get("sourcepath")
    if not source:
        return None
    location = source
    if attributes.get("linenumber"):
        location += f":{attributes['linenumber']}"
        if attributes.get("columnnumber"):
            location += f":{attributes['columnnumber']}"
    return location


def _compiler_event(match: re.Match[str], source_line: int, context: tuple[str, ...]) -> Event:
    location = f"{match.group('file')}:{match.group('line')}"
    if match.group("column"):
        location += f":{match.group('column')}"
    return Event("compiler-error", match.group("message").strip(), source_line, location, context)


def _event_for_line(line: str, source_line: int, context: tuple[str, ...], profile: Profile | None = None) -> Event | None:
    if match := GITHUB_ERROR.match(line):
        message = normalize_text(unquote(match.group("message"))).strip() or "GitHub Actions error"
        return Event("github-error", message, source_line, _github_location(match.group("attributes")), context)
    if match := AZURE_ERROR.match(line):
        return Event("azure-error", match.group("message").strip() or "Azure Pipelines error", source_line, None, context)
    if match := AZURE_LOG_ISSUE.match(line):
        attributes = _azure_log_issue_attributes(match.group("attributes"))
        if attributes and attributes.get("type", "").lower() == "error":
            message = match.group("message").strip() or "Azure DevOps error"
            return Event("azure-error", message, source_line, _azure_location(attributes), context)
    if match := TEAMCITY_BUILD_PROBLEM.match(line):
        attributes = _teamcity_attributes(match.group("attributes") or "")
        if attributes and attributes.get("description"):
            return Event("teamcity-build-problem", attributes["description"].strip(), source_line, None, context)
    if match := COMPILER_ERROR.match(line):
        return _compiler_event(match, source_line, context)
    if match := MSVC_ERROR.match(line):
        return _compiler_event(match, source_line, context)
    if match := GO_COMPILER_ERROR.match(line):
        return _compiler_event(match, source_line, context)
    if match := PYTEST_FAILURE.match(line):
        return Event("pytest-failure", match.group("message").strip(), source_line, match.group("node"), context)
    if match := PYTEST_ERROR.match(line):
        message = match.group("message")
        return Event("pytest-error", message.strip() if message else "pytest collection error", source_line, match.group("node"), context)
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
    pending_rust: tuple[str, int, tuple[str, ...]] | None = None
    for source_line, raw_line in enumerate(lines, start=1):
        # Splitting only at LF keeps source lines tied to physical CI-log lines;
        # remaining line-ending/control characters are handled by normalization.
        if raw_line.endswith("\n"):
            raw_line = raw_line[:-1]
        if raw_line.endswith("\r"):
            raw_line = raw_line[:-1]
        line = normalize_text(raw_line)
        event: Event | None = None
        if pending_rust:
            if match := RUST_LOCATION.match(line):
                message, header_line, header_context = pending_rust
                location = f"{match.group('file')}:{match.group('line')}:{match.group('column')}"
                event = Event("compiler-error", message, header_line, location, header_context)
            pending_rust = None
        if event is None:
            event = _event_for_line(line, source_line, tuple(context), profile)
        if match := RUST_ERROR_HEADER.match(line):
            code = match.group("code")
            message = match.group("message").strip()
            pending_rust = (f"{code}: {message}" if code else message, source_line, tuple(context))
        if event is not None:
            key = (event.kind, event.location, event.message)
            if key not in seen:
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
    if context_lines < 0 or max_events < 0:
        raise ValueError("context_lines and max_events must be non-negative")
    try:
        with source.open(encoding="utf-8") as log:
            if max_events == 0:
                # The report limit must not turn malformed files into clean
                # logs. Iteration validates UTF-8 and deferred read errors
                # without retaining any input data.
                for _ in log:
                    pass
                return Summary(())
            return summarize_lines(log, context_lines=context_lines, max_events=max_events, profile=profile)
    except (OSError, UnicodeDecodeError) as error:
        name = safe_label(source.name, "<unnamed log>")
        raise LogReadError(f"cannot read {name}: {safe_error_detail(error)}") from error
