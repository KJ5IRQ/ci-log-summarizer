# Night Build Plan — harden and stream `ci-log-summarizer`

The initial log, stream, and filename hardening work is complete. A review of the GitHub Actions command grammar found a correctness and safety boundary still worth fixing: command properties and messages may percent-encode commas, percent signs, and line breaks. Parsing raw properties loses escaped delimiters; decoding after the existing normalizer could reintroduce control characters into events.

## 1. Sanitize untrusted log text and recognize colorized diagnostics — complete

Implemented in commits `c6a9e11` and `4485bd3`: event content, context, and serialized text are normalized before matching and output; ANSI-colored diagnostics and profile matches work; parsing is incremental and stdin is supported.

## 2. Stream large logs and support standard input — complete

Implemented in commit `4485bd3`: `summarize_lines()` streams with bounded look-behind, regular files iterate UTF-8 text, stdin uses `-`, and colliding basename reports have a serialized tiebreaker.

## 3. Sanitize externally supplied filenames in every user-visible diagnostic — complete

Implemented in commit `1dffae1`: all user-visible log/profile labels and OS error details use the shared terminal-control normalizer and safe fallbacks.

## 4. Decode GitHub Actions annotation escaping without weakening terminal safety — complete

**Priority:** highest — valid workflow-command annotations with escaped filenames are currently parsed incorrectly, and decoding their fields must not bypass normalization.

**Files:** `src/ci_log_summarizer/parser.py`, `tests/test_parser.py`, `README.md`.

- Decode percent escapes in GitHub `::error` attribute values and message after splitting raw comma-separated attributes, so escaped commas in filenames remain part of one value.
- Run decoded values through the existing shared normalizer before building `Event` fields. Use one non-recursive decoding pass so escaped percent literals stay literal.
- Preserve existing schema and attribute behavior for ordinary annotations.
- Add parser and CLI JSON regressions for escaped commas/percent signs and encoded control characters; assert extracted locations/messages are useful and every emitted value remains terminal-safe.
- Document supported GitHub Actions annotation escaping and its safety treatment.

**Expected outcome:** common escaped GitHub annotations report correct locations while encoded terminal controls cannot reach text or JSON output.

**Verification:** run `PYTHONPATH=src python -m unittest discover -s tests -v` and `python -m compileall -q src tests`; run an escaped `::error` annotation through the installed CLI in JSON mode and check its decoded filename while confirming no control bytes appear.
