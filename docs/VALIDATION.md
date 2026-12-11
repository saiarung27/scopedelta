# Validation

Run date: December 11, 2026.

## v0.2 verification

The v0.2 source passes 74 local tests, including shared Python/JavaScript fixtures,
exact-byte move and copy handling, namespace classification, old baseline
compatibility, and reference validation. The original 60 tests remain included.

The browser checks exercise real folder selection and pasted versions, filtering,
JSON and offline HTML exports, report invalidation after edits, hostile strings,
namespace references, identical-byte moves, unchanged inputs, and visible
synthetic-example labeling. Chromium desktop (1440×1000) and mobile (390×844)
checks recorded zero page/console errors and zero outbound HTTP requests. The
contexts were offline during comparison and export. These are Chromium viewport
tests, not independent Safari, Firefox, or physical-device certification.

Actual screenshots and a 26.72-second synthetic screen recording are in
`docs/assets`. The first v0.2 browser run passed the application checks and
recording, then failed its media-encoding step because FFmpeg was not installed.
The workflow now installs that development tool explicitly. The media in the repo
was encoded from that run's digest-verified browser artifact. Check the latest CI
run for the final merged source and all six Linux/macOS matrix results.

Three complete public skill subtrees were also compared at immutable commits,
without executing their source. See [real-update evaluation](REAL_UPDATES.md).
These cases assess report volume and coverage, not detection accuracy.

## Original v0.1 checks

| Check | Result | Scope |
| --- | --- | --- |
| Python unit and Git integration tests | 60 passed | Python 3.12.16 on Linux; real temporary Git repositories, CLI flows, bounded input, baseline checks, symlinks, output protection, HTML escaping, terminal-control rejection, and hostile text cases. |
| Generated JavaScript syntax | Passed | Node.js 24.24.0 syntax check of the actual generated report script. |
| Report DOM unit harness | Passed | Scenario selection, text filter, category filter, empty states, and verdict updates using a minimal simulated DOM. This is not a browser rendering test. |
| Wheel build | Passed | Local wheel built without network access or runtime dependencies. |
| Installed-package smoke test | Passed | Installed from a local wheel into a separate directory and generated an HTML demo outside the source tree. |
| One real public file transition | Changed bytes; zero new indicators | Limited benign sanity check described below. |

## Real public update sanity check

Repository: [anthropics/skills](https://github.com/anthropics/skills)

File: `skills/pdf/scripts/check_fillable_fields.py`

- [Before commit ef740771ac901e03fbca3ce4e1c453a96010f30a](https://github.com/anthropics/skills/commit/ef740771ac901e03fbca3ce4e1c453a96010f30a)
- [After commit 4e6907a33c3c0c9ce7c1836980546aaba78a34b5](https://github.com/anthropics/skills/commit/4e6907a33c3c0c9ce7c1836980546aaba78a34b5)

The two source versions were read from GitHub at their immutable commit IDs and
supplied as in-memory byte snapshots. The Python file was not executed, and
third-party source is not redistributed in this bundle. A source comment was
removed between versions. The comparison produced `REVIEW_REQUIRED`, one
modified file, no added indicators, and no removed indicators.

The report and provenance are included in `real_update_review.json`. This was a
single-file comparison, not a scan of either full skill directory or repository,
and not a claim of a vulnerability. It does not measure detection recall,
precision, market demand, or real-world security outcomes.

## Release verification

The public [Verify workflow](https://github.com/saiarung27/scopedelta/actions/workflows/ci.yml)
is the authoritative result for the exact commit being reviewed. It runs the
Python 3.11/3.12/3.14 matrix on Linux and macOS, installed-package checks, and real
Chromium checks at desktop (1440×1000) and mobile (390×844) viewport sizes. The
browser job checks scenario controls, filters, overflow, console errors, outbound
requests, and literal rendering of an injected report title. Browser screenshots
and results are retained in the run's `browser-evidence` artifact.

The release job publishes a version only after the test matrix and browser job
pass. Check the workflow result and release tag rather than treating configuration
alone as a successful run. Manual visual review, independent security review,
a labeled real-update corpus, and adoption measurements remain separate work.

The GitHub source and release assets are the distribution channels. The Python
distribution name is metadata only; this project has not been published on PyPI.

The synthetic credential and execution examples demonstrate implemented text
matches. They are not reports of observed attacks or independent benchmarks.
