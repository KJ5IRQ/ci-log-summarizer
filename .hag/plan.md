# Night Build Plan — harden and stream `ci-log-summarizer`

The parser, safety boundaries, streaming API, and release metadata are complete. A common CI-provider format remains unsupported: Azure Pipelines emits failure annotations as `##[error]message`, which are currently omitted despite serving the same role as GitHub Actions `::error` commands.

## 1–14. Terminal safety, streaming, profiles, diagnostics, CLI safety, package API, and release metadata — complete

Implemented in commits through `65b2a76`.

## 15. Recognize Azure Pipelines error annotations — complete

**Priority:** high — Azure Pipelines users receive explicit `##[error]` failure markers, and excluding them makes the tool needlessly GitHub-specific.

**Files:** `src/ci_log_summarizer/parser.py`, `tests/test_parser.py`, `README.md`.

- Add a deterministic full-line matcher for Azure Pipelines `##[error]message` annotations.
- Emit an `azure-error` event with the existing source-line/context/deduplication semantics and a nonempty fallback message for an empty annotation.
- Run it after shared normalization so ANSI-colored lines and embedded terminal controls remain safe.
- Add parser and subprocess JSON regressions for ordinary and colored Azure errors, context, empty messages, deduplication, and terminal-safe serialized output.
- Document Azure Pipelines annotation support alongside GitHub Actions.

**Expected outcome:** explicit failure markers from both major hosted CI providers are summarized consistently without additional dependencies or network access.

**Verification:** run `PYTHONPATH=src python -m unittest discover -s tests -v`, `python -m compileall -q src tests`, and pipe a colored `##[error]` line through the installed CLI in JSON mode.
