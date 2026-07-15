# Night Build Plan — harden and stream `ci-log-summarizer`

The parser now covers the intended CI annotations and compiler formats. The repository has no checked-in CI workflow to protect that behavior: tests only run when a developer remembers to invoke them. Add a minimal GitHub Actions workflow that validates the installed package on the supported Python versions.

## 1–17. Terminal safety, streaming, profiles, diagnostics, CLI safety, package API, release metadata, and CI annotation formats — complete

Implemented in commits through `b0e70ec`.

## 18. Add installed-package continuous integration — complete

**Priority:** high — a log summarizer without self-testing CI can regress silently while handling CI output.

**Files:** `.github/workflows/test.yml`, `README.md`.

- Run on pushes and pull requests with read-only repository permissions.
- Test Python 3.11 and 3.12, install the package normally (not through `PYTHONPATH`), then execute the unit suite and compile check.
- Exercise the installed console entry point with `--version` to protect packaging/entry-point metadata.
- Document the automated checks alongside local development commands.

**Expected outcome:** every change is checked against the supported runtimes using the distribution installation path users receive.

**Verification:** execute the same install, unit, compile, and console-version commands locally; inspect workflow YAML and `git diff --check`.
