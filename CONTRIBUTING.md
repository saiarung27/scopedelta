# Contributing

The most useful first contribution is a reproducible update that the report
explains poorly: an old folder, a new folder, and the evidence a reviewer needed.
Use synthetic credentials and reserved example domains. Do not attach private
skills or transcripts without authorization.

For an indicator change, include a matching example, a nearby nonmatch, and a
test. Describe false positives and missed variants. Keep detector code offline
and deterministic. Do not add runtime execution of inspected content.

Run `python3 -m unittest discover -s tests -v` and `node dev/check_report.cjs`
before submitting a change. For report changes, also run
`python3 -m dev.build_web`, `python3 -m dev.check_report_browser`, and
`python3 -m dev.check_web_browser` after installing the development-only
Playwright dependency and Chromium as described in the README.

Planned first issues:

1. Complete structured declaration support with explicit parser coverage.
2. Windows scanning with equivalent no-follow and incomplete-result guarantees.
3. Local MCP configuration comparisons with client-specific interpretation.
4. A reproducible, independently labeled corpus of real version transitions.
5. GitHub review summaries that preserve source locations without uploading code.
