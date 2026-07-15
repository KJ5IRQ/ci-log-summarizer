# ci-log-summarizer

A dependency-free Python 3.11+ CLI that extracts actionable failures from
plain-text CI logs. It never executes commands embedded in logs, follows no
links, and makes no network requests. Logs and supplied filenames are untrusted
text: terminal-control sequences (including ANSI color, hyperlinks, and
clipboard controls) are neutralized before matching, retaining context,
serializing JSON, or printing.

## Recognized diagnostics

- GitHub Actions `::error` annotations, including percent-escaped property and
  message values (such as `%2C` in a filename). Decoded controls are neutralized
  before they can enter a report.
- Azure Pipelines `##[error]message` annotations and structured
  `##vso[task.logissue type=error;...]message` commands.
- TeamCity `##teamcity[buildProblem description='...']` service messages. Its
  pipe-escaped descriptions are decoded and normalized before reporting.
- Conventional GCC/Clang compiler diagnostics such as
  `src/main.c:12:4: error: ...`, plus MSVC diagnostics such as
  `src\\main.cpp(12,4): error C2143: ...`, and Go diagnostics such as
  `pkg/main.go:12:4: undefined: name`.
- Rust two-line diagnostics such as `error[E0425]: ...` followed immediately by
  `--> src/main.rs:12:4`.
- pytest `FAILED nodeid - message` and `ERROR test.py` short-summary entries.
- unittest `FAIL:` and `ERROR:` summaries.

Duplicate diagnostics are collapsed within each log. Context retains only a
bounded number of preceding lines, defaulting to three.

## Checked-in parser profiles

Use `--profile .ci-log-summarizer.json` to add project-specific diagnostics.
Profiles are strict JSON and only support anchored patterns with a named
`message` group and an optional named `location` group:

```json
{
  "diagnostics": [
    {
      "kind": "lint-error",
      "pattern": "^LINT (?P<location>[^:]+): (?P<message>.+)$"
    }
  ]
}
```

Unknown keys, duplicate kinds, unanchored/invalid patterns, and unsupported
named groups are rejected with exit status 2.

## Usage

```sh
ci-log-summarizer build.log test.log
ci-log-summarizer --format json --context 5 --max-events 50 artifacts/ci.log
ci-log-summarizer --profile .ci-log-summarizer.json build.log
producer | ci-log-summarizer -
```

Exit status is `0` when no recognized failures are found, `1` when one or more
are found, and `2` for invalid invocation or an unreadable log. JSON uses schema
version 1 and basename-only log labels. `-` reads UTF-8 text from standard input
without closing it and is labeled `<stdin>`; it may be specified once. Files are
read incrementally, and the public `summarize_lines(iterable, ...)` API likewise
keeps only the configured preceding context and event limit in memory. File,
profile, standard-input read errors, and invalid-invocation diagnostics are
normalized before rendering. For regular files, `--max-events 0` suppresses
reports but still validates the complete UTF-8 stream and reports read failures.
Usage and error output always identify the tool with the fixed
`ci-log-summarizer` label.

## Python API

For incremental callers, import the streaming API from the package root:

```python
from ci_log_summarizer import summarize_lines

summary = summarize_lines(producer_lines(), context_lines=3, max_events=100)
```

Discover the installed version with `ci-log-summarizer --version` or
`ci_log_summarizer.__version__`. Build metadata derives from that package value.

## Development

```sh
PYTHONPATH=src python -m unittest discover -s tests -v
python -m compileall -q src tests
python -m venv .venv
.venv/bin/pip install -e .
.venv/bin/ci-log-summarizer --help
```

GitHub Actions runs the unit suite, compile check, and installed CLI version
check on Python 3.11 and 3.12 for pushes and pull requests.
