# Night Build Plan — harden and stream `ci-log-summarizer`

The public version API and CLI are complete, but review found the version still duplicated: `pyproject.toml` and `__version__` both contain `0.1.0`. That can drift at the next release, violating the single-version promise.

## 1–13. Terminal safety, streaming, profiles, diagnostics, CLI safety, API exports, and version discovery — complete

Implemented in commits through `1c74bb0`.

## 14. Make package `__version__` the build metadata source of truth — complete

**Priority:** medium — release metadata and runtime version reporting must be mechanically coupled so a future version bump cannot silently split them.

**Files:** `pyproject.toml`, `tests/test_parser.py`, `README.md`.

- Configure setuptools dynamic project version metadata from `ci_log_summarizer.__version__`; remove the duplicated literal project version.
- Keep the existing runtime `__version__` and CLI behavior unchanged.
- Add a regression checking installed distribution metadata equals the package version.
- Document that build metadata derives from the package version.

**Expected outcome:** package import, CLI `--version`, and installed distribution metadata always identify the same build from one source.

**Verification:** run `PYTHONPATH=src python -m unittest discover -s tests -v`, `python -m compileall -q src tests`, `.venv/bin/pip install -e .`, and compare `importlib.metadata.version('ci-log-summarizer')` with `ci_log_summarizer.__version__`.
