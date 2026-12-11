# Changelog

## 0.2.0

- Browser-local folder and pasted-version comparison with JSON and offline HTML exports.
- Identical-byte move pairing, preserving review requirements and mode-change indicators.
- Separate namespace references from recognized explicit XML namespace declarations.
- Shared Python/JavaScript rule fixtures, desktop/mobile input and export tests, and a recorded synthetic demo.
- Reproducible checks on three pinned public skill subtrees.
- Publish GitHub Pages automatically after successful verification on main.


## 0.1.0 — 2026-12-11

First public alpha of ScopeDelta.

- Compare two directories or immutable local Git revisions without executing input code.
- Review added and removed static indicators with file and line locations.
- Record reviewed baselines and check for byte or executable-mode drift.
- Generate private text, JSON, and self-contained offline HTML reports.
- Try five clearly labeled synthetic examples, including an unchanged case.
- Bound input sizes and Git reads; refuse symlinks, special files, and incomplete baselines.
- Include unit, real-Git integration, DOM, and desktop/mobile Chromium checks in CI.

Directory and baseline scans support Linux and macOS. Windows support is pending.
Static matches support human review; they do not certify safety or effective permissions.
