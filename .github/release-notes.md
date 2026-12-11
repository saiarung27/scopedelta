ScopeDelta's first public alpha: review what an AI skill update adds before you trust it.

- Offline comparisons of directories or immutable local Git commits.
- Added hosts, credential references, execution patterns, declaration fingerprints, and file changes with source locations.
- Reviewed baselines and drift checks.
- Text, JSON, and self-contained HTML output.
- Five clearly labeled synthetic demos, with an unchanged case.

Download `ScopeDelta_Demo.html` and open it in your browser to try the report without installation. The wheel and source archive include the CLI. `SHA256SUMS` records the asset digests.

The release workflow requires the Linux/macOS Python test matrix and desktop/mobile Chromium checks to pass before publication. No runtime dependencies, account, AI API, or telemetry.

This is a static review aid. Indicators are text matches, not observed behavior or effective permissions; unchanged input is not a safety certificate. Directory scanning currently requires Linux or macOS. See the README and SECURITY.md for limits.
