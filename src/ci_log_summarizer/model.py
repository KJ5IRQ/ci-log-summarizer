"""Immutable records for extracted CI diagnostics."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Event:
    kind: str
    message: str
    source_line: int
    location: str | None = None
    context: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Summary:
    events: tuple[Event, ...]
