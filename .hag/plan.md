# Night Build Plan — harden and stream `ci-log-summarizer`

Prior hardening and one-line compiler formats are complete. The next high-value format gap is Rust: rustc emits an error header followed by a separate `--> file:line:column` location line. A line-only matcher cannot join them, so ordinary Rust compiler failures remain invisible.

## 1–7. Terminal safety, streaming, GitHub annotations, MSVC, Go, and stdin error safety — complete

Implemented in commits `c6a9e11`, `4485bd3`, `1dffae1`, `4ed1b5c`, `3c1825d`, `e8cbe16`, and `3d70e1f`.

## 8. Recognize two-line Rust compiler diagnostics — complete

**Priority:** high — Rust CI commonly reports `error[E####]: message` followed by `--> path.rs:line:column`; without small bounded parser state these actionable errors are omitted.

**Files:** `src/ci_log_summarizer/parser.py`, `tests/test_parser.py`, `README.md`.

- Add a bounded pending-header state to `summarize_lines()` for a Rust error header immediately followed by its location line. Do not buffer the log or change source-line semantics.
- Emit the existing `compiler-error` kind using the header's physical line number and preceding context, with the Rust code retained in the message and the following `file:line:column` as location.
- Clear a pending header if the next physical line is not a Rust location, avoiding broad matches and stale state.
- Keep both header and location on the existing normalization path so ANSI-colored Rust diagnostics remain safe.
- Add parser and subprocess JSON regressions for coded/uncoded errors, colors, source lines, context, unmatched headers, deduplication, and terminal safety.
- Document Rust's two-line diagnostic form.

**Expected outcome:** rustc errors are summarized consistently with other compiler failures while parsing remains incremental and bounded.

**Verification:** run `PYTHONPATH=src python -m unittest discover -s tests -v`, `python -m compileall -q src tests`, and pipe a colored Rust error plus location through the installed CLI in JSON mode.
