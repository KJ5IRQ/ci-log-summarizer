# Night Build Plan — harden and stream `ci-log-summarizer`

The current parser covers GitHub Actions and Azure Pipelines annotations, but another established CI format remains absent: TeamCity emits explicit build failures as service messages such as `##teamcity[buildProblem description='...']`. Those messages use their own pipe escaping, so decoding them must occur before event construction and be normalized afterward.

## 1–15. Terminal safety, streaming, profiles, diagnostics, CLI safety, package API, release metadata, and Azure annotations — complete

Implemented in commits through `c3575ad`.

## 16. Recognize TeamCity build-problem service messages safely — complete

**Priority:** high — TeamCity emits explicit build failures that otherwise disappear from summaries, and its pipe escape syntax can encode line/control characters.

**Files:** `src/ci_log_summarizer/parser.py`, `tests/test_parser.py`, `README.md`.

- Add a strict whole-line matcher for `##teamcity[buildProblem ...]` service messages and extract the required `description` attribute.
- Parse single-quoted TeamCity attributes with documented pipe escapes (`||`, `|'`, `|n`, `|r`, `|[`, `|]`) without treating escaped quotes/brackets as delimiters.
- Normalize decoded descriptions before event construction; malformed/no-description messages must not create events.
- Emit `teamcity-build-problem` events with existing source-line/context/deduplication behavior.
- Add parser and subprocess JSON regressions for ordinary, colored, escaped, malformed, duplicate, and encoded-control messages, asserting terminal-safe output.
- Document TeamCity support and the normalization treatment.

**Expected outcome:** explicit build failures from TeamCity join other hosted-CI annotations without weakening terminal-safety guarantees.

**Verification:** run `PYTHONPATH=src python -m unittest discover -s tests -v`, `python -m compileall -q src tests`, and pipe a colored TeamCity build-problem message through the installed CLI in JSON mode.
