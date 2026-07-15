# Night Build Plan — harden and stream `ci-log-summarizer`

Terminal safety, streaming, GitHub Actions escaping, and MSVC support are complete. A practical remaining format gap is Go: `go build`/`go test` compiler failures normally use `file.go:line:column: message` without the word `error`, so the existing conventional matcher omits them.

## 1. Sanitize untrusted log text and recognize colorized diagnostics — complete

Implemented in commits `c6a9e11` and `4485bd3`.

## 2. Stream large logs and support standard input — complete

Implemented in commit `4485bd3`.

## 3. Sanitize externally supplied filenames in every user-visible diagnostic — complete

Implemented in commit `1dffae1`.

## 4. Decode GitHub Actions annotation escaping without weakening terminal safety — complete

Implemented in commit `4ed1b5c`.

## 5. Recognize Microsoft Visual C++ diagnostics — complete

Implemented in commit `3c1825d`: parenthesized MSVC locations, error codes, fatal errors, colors, and JSON coverage are supported.

## 6. Recognize Go compiler diagnostics — complete

**Priority:** high — Go CI reports compiler failures without an `error:` token, making a common failure class invisible to the current tool.

**Files:** `src/ci_log_summarizer/parser.py`, `tests/test_parser.py`, `README.md`.

- Add a narrowly scoped matcher for Go source diagnostics in the form `path.go:line:column: message`, including paths containing Windows drive prefixes.
- Emit the existing `compiler-error` event kind with `file:line:column` location and the original useful message; retain existing GCC/Clang precedence for diagnostics that already contain `error:`.
- Apply the matcher only after shared normalization, so ANSI-colored Go output remains recognized and terminal-safe.
- Add parser and subprocess JSON tests for ordinary and colored Go diagnostics, preserving contexts, line numbers, schema, and output-safety guarantees.
- Document Go syntax in the recognized compiler formats.

**Expected outcome:** Go compiler errors are summarized consistently with C/C++ errors without broad, noisy matching of arbitrary colon-delimited log lines.

**Verification:** run `PYTHONPATH=src python -m unittest discover -s tests -v`, `python -m compileall -q src tests`, and pipe a colored Go diagnostic through the installed CLI in JSON mode.
