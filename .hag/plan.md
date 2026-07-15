# Night Build Plan — harden and stream `ci-log-summarizer`

The parser and normal CLI errors are hardened. One remaining usage-rendering boundary exists: argparse derives its program label from `sys.argv[0]` by default, then includes it verbatim in usage text. A control-bearing executable/symlink name can therefore bypass sanitized error-message text.

## 1–10. Terminal safety, streaming, profiles, GitHub annotations, compiler formats, stdin, argparse errors, and zero-limit validation — complete

Implemented in commits through `531f3f3`.

## 11. Use a fixed safe program label in argparse usage — complete

**Priority:** highest — sanitizing only the argparse error message is insufficient while its separately rendered usage header derives from an external executable name.

**Files:** `src/ci_log_summarizer/cli.py`, `tests/test_parser.py`, `README.md`.

- Set the argument parser program label explicitly to the canonical `ci-log-summarizer` name rather than accepting `sys.argv[0]`.
- Preserve ordinary CLI options, help, error formatting, and exit status.
- Add a regression that patches `sys.argv[0]` to an OSC/CSI-bearing string and triggers a parser error, asserting stable canonical usage, no payload, and no terminal controls.
- Document that usage/error rendering has a fixed safe tool label.

**Expected outcome:** argparse’s entire stderr output, including usage headers, is independent of attacker-controlled invocation paths.

**Verification:** run `PYTHONPATH=src python -m unittest discover -s tests -v` and `python -m compileall -q src tests`; run the installed CLI help and confirm its stable label.
