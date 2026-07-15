"""Deterministic text-only CI log failure extraction."""

__version__ = "0.1.0"

from .model import Event, Summary
from .parser import LogReadError, summarize_file, summarize_lines, summarize_text
from .profile import Profile, ProfileError, load_profile

__all__ = ["Event", "LogReadError", "Profile", "ProfileError", "Summary", "__version__", "load_profile", "summarize_file", "summarize_lines", "summarize_text"]
