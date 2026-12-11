# ScopeDelta

[![Verify](https://github.com/saiarung27/scopedelta/actions/workflows/ci.yml/badge.svg)](https://github.com/saiarung27/scopedelta/actions/workflows/ci.yml)

**See what an AI skill update adds before you trust it.**

You reviewed a skill when you installed it. An update can add a new destination,
credential reference, tool declaration, or helper script. ScopeDelta compares the
actual files and puts those additions in front of the reviewer, with file and
line locations.

Offline CLI · zero runtime dependencies · self-contained HTML reports · MIT

**Status: public alpha, v0.2.0.** Linux and macOS; Python 3.11+. The core is a
static review aid. A quiet report does not prove safety.

**[Compare your own skill versions in the browser](https://saiarung27.github.io/scopedelta/)**

Choose two local folders, or paste two `SKILL.md` versions. Comparison runs on
your device. Download JSON or a self-contained HTML report without uploading
source code. The browser covers selected file bytes; use the CLI for executable
modes, symlink metadata, and immutable Git commits.

[Releases and downloadable demo](https://github.com/saiarung27/scopedelta/releases)
· [Validation](docs/VALIDATION.md) · [Security and limits](SECURITY.md)

The demo's formatter, credential, and execution scenarios are synthetic fixtures.
The live site also accepts your own inputs.

![A synthetic update review showing three added indicators, source locations, and report exports](docs/assets/ScopeDelta-Report.png)

[Watch the 27-second screen recording](https://github.com/saiarung27/scopedelta/raw/refs/heads/main/docs/assets/ScopeDelta-Launch.mp4) · [Animated preview](docs/assets/ScopeDelta-Preview.gif)

The recording and screenshot use clearly labeled synthetic inputs.

## Try it

Open the **[local comparator](https://saiarung27.github.io/scopedelta/)**, choose
“Paste versions” or “Choose folders,” and compare an update you are reviewing.
No account, setup, or API key is needed.


Clone the public repository and run the demo. The source CLI needs no installation
or third-party Python dependencies:

```bash
git clone https://github.com/saiarung27/scopedelta.git
cd scopedelta
python3 -m scopedelta demo
python3 -m scopedelta demo --format html -o ../review.html
```

Open `../review.html` in your browser. It includes five **synthetic** scenarios:
credential upload text, permission expansion, a documentation edit, an opaque
binary addition, and unchanged input. The snippets are never executed.

The report works without a server, account, AI model, or network connection.
It omits source lines, URL paths, query strings, and credential values matched as
URL userinfo. Filenames, hostnames, and credential variable names are still
potentially sensitive. Review before sharing.

## Compare two directories

```bash
python3 -m scopedelta compare ./old-skill ./new-skill
python3 -m scopedelta compare ./old-skill ./new-skill --format html -o ../upgrade-review.html
python3 -m scopedelta compare ./old-skill ./new-skill --format json
```

Point at the extension directory, not your home directory. The tool reads files
only inside the selected input, never discovers credentials elsewhere, never
follows symlinks, and never runs the extension or contacts an endpoint it finds.
Store reports and baselines outside the scanned directory.

## Compare local Git revisions

```bash
python3 -m scopedelta git --repo ./skill-repository --base v1.0 --head v1.1 --path skills/invoice-helper
```

Revisions must already be available locally. ScopeDelta reads commit objects
without checking them out, loading submodules, or running checkout filters. A
ref is resolved to a commit ID before reading files. The selected path is
relative to the Git repository root. The CLI does not fetch remote objects.

## Keep a reviewed baseline

After independently reviewing the directory:

```bash
python3 -m scopedelta snapshot ./installed-skill -o ../reviewed.json
python3 -m scopedelta check ./installed-skill --baseline ../reviewed.json
```

`snapshot` records file hashes, executable modes, and extracted indicators. It
does not declare the directory safe. Keep the baseline in a location the code
being reviewed cannot change. Its digest detects accidental corruption; it is
not a signature or an independent trust anchor. Incomplete scans cannot create
a baseline. Existing output files are never replaced.

## What the report means

| Result | Meaning | Exit code |
| --- | --- | --- |
| `UNCHANGED` | Scanned file bytes and executable modes match. | 0 |
| `REVIEW_REQUIRED` | At least one file was added, removed, modified, or changed executable mode. | 1 |
| `INCOMPLETE` | Missing, unreadable, excluded, oversized, unsupported, or unstable input prevents a complete comparison. | 2 |

All changes require review, including a plain wording edit with zero new
indicators. `demo` intentionally exits 0 while displaying example review states.
CLI usage errors also exit 2.

## Indicators

| Indicator | Evidence reported | Important limit |
| --- | --- | --- |
| Network host | Normalized host from an HTTP(S) URL literal | A link in documentation is also a match. Dynamic destinations can be missed. |
| Credential reference | Uppercase credential-like variable name | Does not prove it is read or transmitted. |
| Permission declaration | Fingerprint of recognized YAML/TOML-style scalar or YAML block declarations | Not a complete YAML parser or a view of effective runtime permissions. |
| Process execution | Selected Python and JavaScript execution patterns | Does not establish reachability or catch every execution API. |
| Download then execute | A curl/wget pipe into a recognized interpreter | Other download/execution flows are not comprehensively analyzed. |
| Sensitive path / persistence | Selected SSH, AWS, environment, startup, and scheduling patterns | Textual mention is not proof of access or persistence. |
| Hidden Unicode | Unicode format/surrogate code point | Some uses are legitimate. |
| New code / executable bit | New recognized code file or newly executable file | Entire file needs manual inspection. |
| Opaque artifact | Changed binary or non-UTF-8 file | No behavioral inspection of binaries. |

An indicator's priority helps order review. It is not a malware verdict or a
probability. Indicators are deduplicated per file by kind and value; moving the
same text to a new line does not create a new indicator. Exact-byte moves
between removed and added paths are paired deterministically and listed as
renames without repeating unchanged indicators. Path changes can change behavior
and still require review. Copies and edited moves remain additions. Changing a URL path on the same host remains a file change, even when it
does not add a host indicator.

## Tested on real public updates

We compared all files in three `anthropics/skills` subtrees at two pinned commits.
No skill code was executed. Namespace declarations such as WordprocessingML URIs
are identifiers; v0.2 lists recognized explicit declarations separately. It also
pairs identical-byte moves. Both changes reduce repeated review items.

| Skill | Files before / after | v0.1 added indicators | v0.2 added indicators | Identical-byte moves |
| --- | --- | --- | --- | --- |
| pdf | 12 / 12 | 1 | 1 | 0 |
| docx | 59 / 61 | 118 | 24 | 40 |
| xlsx | 3 / 54 | 115 | 69 | 0 |

All three remain `REVIEW_REQUIRED`, with no coverage gaps in these comparisons.
These counts measure report volume, **not vulnerabilities or detection accuracy**.
See [pinned inputs, reproduction, and caveats](docs/REAL_UPDATES.md) and
[machine-readable results](docs/real_update_evaluation.json).

## Why another tool?

Use a broad security scanner when you want a point-in-time audit. Use an
extension lockfile when you want source and version pinning. ScopeDelta focuses
on the **review between two sets of bytes**, including bundled scripts and prose,
without requiring the author to declare every capability correctly.

The projects overlap and can complement each other:

- [Snyk Agent Scan](https://github.com/snyk/agent-scan) discovers and scans agents, MCP servers, and skills.
- [SkillsGuard](https://github.com/Teycir/SkillsGuard) provides static skill scanning.
- [skill-lock](https://github.com/gaabsoares/skill-lock) pins source/digests and compares declared permissions.
- [skills-lock](https://github.com/luisalima/skills-lock) provides manifest-driven, pinned skill installs.
- [SkilLock](https://github.com/skills-lock/skil-lock) records a static capability surface and reviews drift in CI.
- [Agent Skills specification](https://agentskills.io/specification) describes instructions and bundled executable scripts.

This is a focused review aid, not a claim that upgrade scanning is a new category.

## Install an optional CLI entry point

No installation is needed when running `python3 -m scopedelta` from the source
directory. If you want a `scopedelta` command, install the local project into a
virtual environment:

```bash
python3 -m venv ../scopedelta-env
../scopedelta-env/bin/python -m pip install .
../scopedelta-env/bin/scopedelta demo
```

Existing v0.1 baselines remain readable. Recreate a baseline only after reviewing
the same source with v0.2 if you want namespace references recorded separately.

Package installation may fetch Python build tooling. The installed scanner has
no runtime dependencies and performs no network calls. Do not use a bare
`pip install scopedelta-review` until an official release and package ownership
are established.

## Development and verification

```bash
python3 -m unittest discover -s tests -v
node dev/check_report.cjs
python3 -m dev.build_web
```

Tests exercise real temporary Git repositories, baseline drift, file-mode
changes, symlinks, pipes, size limits, malformed input, output protection, URL
credential stripping, and HTML escaping. See [validation](docs/VALIDATION.md).

The CI runs both the generated report and the local comparator in Chromium at
desktop and mobile viewport sizes. The JavaScript and Python engines share rule
data and are checked against the same fixtures. Browser URL parsing uses the
WHATWG URL parser; unusual URL forms can differ from the Python CLI's parser. To run those development-only checks locally:

```bash
python3 -m pip install playwright==1.66.0
python3 -m playwright install chromium
python3 -m dev.check_report_browser
python3 -m dev.check_web_browser
```

See [security and limits](SECURITY.md), [contributing](CONTRIBUTING.md), and the
[changelog](CHANGELOG.md).
