# Night Build Plan — harden and stream `ci-log-summarizer`

GitHub, Azure display markers, and TeamCity build problems are supported. Azure DevOps also provides a structured logging command, `##vso[task.logissue type=error;sourcepath=...;linenumber=...;columnnumber=...]message`, which carries precise locations that the display-marker matcher cannot recover.

## 1–16. Terminal safety, streaming, profiles, diagnostics, CLI safety, package API, release metadata, Azure display markers, and TeamCity service messages — complete

Implemented in commits through `82229c0`.

## 17. Recognize structured Azure DevOps log-issue errors — complete

**Priority:** high — structured Azure errors carry source paths and positions; omitting them loses the most actionable data from an explicit CI failure signal.

**Files:** `src/ci_log_summarizer/parser.py`, `tests/test_parser.py`, `README.md`.

- Match whole-line `##vso[task.logissue ...]message` commands and parse their semicolon-delimited attributes deterministically.
- Emit only `type=error` issues as `azure-error`; ignore other issue types without broad matching.
- Build a stable `sourcepath:linenumber:columnnumber` location when provided, retaining useful message/fallback, context, deduplication, and physical source lines.
- Keep matching after shared normalization so color/control-bearing commands remain terminal-safe.
- Add parser and subprocess JSON coverage for structured locations, source-only/empty-message cases, non-error issues, colors, deduplication, and output safety.
- Document structured Azure DevOps command support.

**Expected outcome:** both Azure display and structured failure commands are summarized, with precise locations retained where the CI platform supplies them.

**Verification:** run `PYTHONPATH=src python -m unittest discover -s tests -v`, `python -m compileall -q src tests`, and pipe a colored structured Azure error through the installed CLI in JSON mode.
