"""Strict checked-in profile loading for project-specific CI diagnostics."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .sanitize import safe_error_detail, safe_label

_KIND = re.compile(r"^[a-z][a-z0-9-]{0,63}$")


class ProfileError(Exception):
    """A profile validation error suitable for a concise CLI diagnostic."""


@dataclass(frozen=True, slots=True)
class Diagnostic:
    kind: str
    pattern: re.Pattern[str]


@dataclass(frozen=True, slots=True)
class Profile:
    diagnostics: tuple[Diagnostic, ...]


def load_profile(path: str | Path) -> Profile:
    source = Path(path)
    try:
        document: Any = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        name = safe_label(source.name, "<unnamed profile>")
        raise ProfileError(f"cannot read profile {name}: {safe_error_detail(error)}") from error
    if not isinstance(document, dict) or set(document) != {"diagnostics"}:
        raise ProfileError("profile must contain only a diagnostics list")
    raw_diagnostics = document["diagnostics"]
    if not isinstance(raw_diagnostics, list) or not raw_diagnostics:
        raise ProfileError("profile diagnostics must be a non-empty list")
    diagnostics: list[Diagnostic] = []
    kinds: set[str] = set()
    for index, entry in enumerate(raw_diagnostics, start=1):
        if not isinstance(entry, dict) or set(entry) != {"kind", "pattern"}:
            raise ProfileError(f"diagnostic {index} must contain only kind and pattern")
        kind, pattern = entry["kind"], entry["pattern"]
        if not isinstance(kind, str) or not _KIND.fullmatch(kind):
            raise ProfileError(f"diagnostic {index} has an invalid kind")
        if kind in kinds:
            raise ProfileError(f"diagnostic kind is duplicated: {kind}")
        if not isinstance(pattern, str) or not pattern.startswith("^"):
            raise ProfileError(f"diagnostic {index} pattern must be an anchored string")
        try:
            compiled = re.compile(pattern)
        except re.error as error:
            raise ProfileError(f"diagnostic {index} has an invalid pattern: {error}") from error
        if "message" not in compiled.groupindex:
            raise ProfileError(f"diagnostic {index} pattern requires a named message group")
        if set(compiled.groupindex) - {"message", "location"}:
            raise ProfileError(f"diagnostic {index} pattern has unsupported named groups")
        kinds.add(kind)
        diagnostics.append(Diagnostic(kind, compiled))
    return Profile(tuple(diagnostics))
