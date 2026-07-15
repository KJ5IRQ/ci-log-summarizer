# Night Build Plan — harden and stream `ci-log-summarizer`

The parser, safety boundaries, CLI, and documented streaming API are complete. The remaining release-quality gap is basic version discoverability: the package metadata has a version, but users and CI cannot ask the CLI or Python package which build they are running.

## 1–12. Terminal safety, streaming, profiles, diagnostics, CLI safety, file validation, and package API consistency — complete

Implemented in commits through `95e1bb7`.

## 13. Expose a single package version through CLI and Python API — complete

**Priority:** medium — reproducible CI troubleshooting requires identifying the installed summarizer version without inspecting environment metadata manually.

**Files:** `src/ci_log_summarizer/__init__.py`, `src/ci_log_summarizer/cli.py`, `tests/test_parser.py`, `README.md`.

- Define the package version once in the Python package, matching project metadata, and export it as `__version__`.
- Add standard argparse `--version` behavior using the fixed safe program label; it must return exit status 0 and avoid requiring log operands.
- Add package and subprocess regressions proving the CLI version text matches the exported API value.
- Document both version-discovery paths.

**Expected outcome:** users can reliably record the exact CLI/package version in CI reports and support requests.

**Verification:** run `PYTHONPATH=src python -m unittest discover -s tests -v`, `python -m compileall -q src tests`, `.venv/bin/ci-log-summarizer --version`, and `PYTHONPATH=src python -c 'import ci_log_summarizer; print(ci_log_summarizer.__version__)'`.
