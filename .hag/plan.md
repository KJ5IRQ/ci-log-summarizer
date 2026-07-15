# Night Build Plan — harden and stream `ci-log-summarizer`

Log/terminal hardening and GitHub Actions escaping are complete. The remaining useful parser gap is a major CI platform format: MSVC diagnostics use `file(line,column): error C####: message`, which the current GCC/Clang-style matcher misses entirely.

## 1. Sanitize untrusted log text and recognize colorized diagnostics — complete

Implemented in commits `c6a9e11` and `4485bd3`: event content, context, and serialized text are normalized before matching and output; ANSI-colored diagnostics and profile matches work; parsing is incremental and stdin is supported.

## 2. Stream large logs and support standard input — complete

Implemented in commit `4485bd3`: `summarize_lines()` streams with bounded look-behind, regular files iterate UTF-8 text, stdin uses `-`, and colliding basename reports have a serialized tiebreaker.

## 3. Sanitize externally supplied filenames in every user-visible diagnostic — complete

Implemented in commit `1dffae1`: all user-visible log/profile labels and OS error details use the shared terminal-control normalizer and safe fallbacks.

## 4. Decode GitHub Actions annotation escaping without weakening terminal safety — complete

Implemented in commit `4ed1b5c`: escaped GitHub annotation values decode once after attribute splitting and normalize again before entering events.

## 5. Recognize Microsoft Visual C++ diagnostics — complete

**Priority:** high — Windows CI failures commonly use MSVC's parenthesized locations and error codes; today they are silently omitted.

**Files:** `src/ci_log_summarizer/parser.py`, `tests/test_parser.py`, `README.md`.

- Add a deterministic matcher for MSVC errors such as `src\\main.cpp(12,4): error C2143: message` and `main.c(8): fatal error C1083: message`.
- Emit the existing `compiler-error` kind, preserving the path spelling and rendering locations as `file:line` or `file:line:column`; omit the MSVC code from the message.
- Keep matching after the shared normalizer so colored MSVC output remains safe and recognized.
- Add parser and subprocess JSON coverage for ordinary, fatal, columnless, and ANSI-colored diagnostics, including regression assertions for output safety.
- Document the MSVC syntax alongside the existing compiler format.

**Expected outcome:** GCC/Clang and MSVC compiler failures receive the same stable event schema across Linux and Windows CI.

**Verification:** run `PYTHONPATH=src python -m unittest discover -s tests -v`, `python -m compileall -q src tests`, and pipe a colored MSVC error through the installed CLI in JSON mode.
