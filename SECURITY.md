# Security and limits

ScopeDelta is a static comparison aid. It does not install, update, execute,
approve, block, or sandbox the code it reviews. It does not protect against an
agent or attacker who can modify the reviewer, the baseline, or the report.
Permission names are declarations; indicators are text matches. Neither is an
observation of runtime behavior.

## Inputs and coverage

- Directory snapshots require POSIX directory-descriptor and no-follow support.
  Linux is tested locally. macOS is configured in CI but has not been run in the
  initial development session. Windows directory scanning returns incomplete.
- Symlinks and special files are not followed. Submodules are not traversed.
- The scan is capped at 2,000 files, 5,000 directory/tree entries, 1 MiB per file,
  16 MiB of scanned file content, and 32 directory levels. A cap violation is
  visible and makes the result incomplete.
- `.git`, `node_modules`, `.venv`, `venv`, and `__pycache__` are excluded. Exclusions
  make the comparison incomplete because those bytes were not inspected. This
  prevents an ignored dependency directory from becoming an implicit safety claim.
- A directory snapshot is not an atomic filesystem snapshot. Metadata checks can
  detect some concurrent edits, but files created after enumeration or changes
  between reads may escape detection. Freeze inputs or compare immutable Git
  commits for a repeatable review.
- Only regular file content and the presence of executable mode bits are
  compared. Ownership, ACLs, extended attributes, directory permissions,
  interpreter versions, runtime configuration, and dependencies outside the
  selected input are not modeled.
- UTF-8 text is scanned using a small, documented set of heuristics. Other content
  is hashed and flagged as opaque when changed. There is no deobfuscation,
  behavioral sandbox, call graph, data-flow analysis, malware database, or LLM.
- Git reads do not fetch missing objects. Commands have a 20-second timeout.

## Outputs

The CLI uses no shell to read Git data. It does not check out content or run
input scripts. New output files use mode 0600 and cannot replace existing files
or symlinks. Output JSON is ASCII escaped. Terminal labels escape control
characters. HTML embeds JSON with HTML delimiters escaped and renders data
through textContent; its content-security policy blocks connections and external
resources.

Reports and baselines omit full source lines and strip userinfo, path, query,
and fragment components from URL indicators. They still contain file names,
hostnames, credential variable names, hashes, labels, and locations. A secret
placed in a filename, hostname, or variable name can still appear. Treat reports
as private until reviewed. This is not a general-purpose secret redactor.

The baseline digest is unkeyed. A person able to edit a baseline can recompute
it. Protect the baseline independently if you use check in a review workflow.

## Reporting a vulnerability

For ordinary reproducible bugs, use the repository's issue templates. For a
suspected security vulnerability, use GitHub's private reporting option when it
is available on the Security tab. If it is unavailable, open an issue requesting
a private reporting channel without including exploit details or secrets.
Do not post a live credential or private skill contents in a public issue.

## Browser-local comparator (v0.2)

The public page accepts selected file bytes or two pasted SKILL.md versions. It
uses no analytics, model API, network fetch, or persistent browser storage. A
restrictive CSP blocks connection requests. Inputs remain in page memory until
reload. GitHub Pages serves the initial document and handles that request.
External links navigate to GitHub when clicked.

Browser selection cannot establish executable bits, symlink metadata, empty
directories, or unselected files. UNCHANGED covers matching selected paths and
bytes only. Folder roots are removed before comparing relative paths. The
Python CLI provides the fuller filesystem/Git mode checks described above.
Browser URL normalization uses WHATWG URL parsing; Python uses urllib and IDNA.
Some unusual URL forms may produce different manual-review items. Both omit URL
userinfo, path, query, and fragment.

Recognized explicit namespace URI declarations are retained as references, not
discarded. Identical-byte moves are deterministic content pairings, not proof
of history or behavioral equivalence. All such changes still require review.
