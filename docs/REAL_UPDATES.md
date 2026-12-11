# A real-update check, with reproducible inputs

ScopeDelta v0.2 compared the full `skills/pdf`, `skills/docx`, and `skills/xlsx`
subtrees in [anthropics/skills](https://github.com/anthropics/skills) between:

- Before: [`ef740771ac901e03fbca3ce4e1c453a96010f30a`](https://github.com/anthropics/skills/commit/ef740771ac901e03fbca3ce4e1c453a96010f30a)
- After: [`4e6907a33c3c0c9ce7c1836980546aaba78a34b5`](https://github.com/anthropics/skills/commit/4e6907a33c3c0c9ce7c1836980546aaba78a34b5)

This is an engineering check on historical public updates. It is not a claim
that those skills are malicious or that their behavior was exercised. Source
was read directly from immutable Git blobs, without checkout or execution.

## What we learned

The original report repeated indicators for files moved without byte changes.
The docx update includes 40 such moves. v0.2 pairs only removed/added paths with
exactly identical SHA-256 byte hashes. If duplicates exist, sorted paths are
paired deterministically. This does not establish actual move history or
semantic equivalence: an import path or relative file lookup can change behavior.
A move still requires review. Executable-bit changes remain highlighted.

XML namespace URIs also appeared as network-host indicators. For example,
`WORD_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"`
identifies an XML vocabulary. It does not itself request that URL. Recognized
literal `xmlns` bindings, namespace constants, and namespace maps now appear in a
separate reference section. A recognized HTTP-client call on the same line keeps
the network indicator. The heuristic is intentionally limited and is not a
parser for every language or XML construction.

## Results

| Skill | Before / after files | v0.1 changes | v0.2 changes | v0.1 added indicators | v0.2 added indicators | v0.2 namespace reference changes |
| --- | --- | --- | --- | --- | --- | --- |
| pdf | 12 / 12 | 11 | 11 | 1 | 1 | 0 |
| docx | 59 / 61 | 111 | 71 | 118 | 24 | 13 |
| xlsx | 3 / 54 | 54 | 54 | 115 | 69 | 90 |

Each result is `REVIEW_REQUIRED`. No coverage issues were recorded. The original
engine was loaded from our v0.1.0 commit
`073b2df66a3b650dcf398b1c0ff2c0e1afd4ed53` for the reference counts. See the
[JSON results](real_update_evaluation.json).

Less report volume is not a measured false-positive rate. No expert-labeled
malware/benign corpus, runtime observation, or sensitivity/specificity evaluation
was performed. Some remaining indicators are ordinary documentation links or
legitimate credential references. No-match output does not establish safety.

## Reproduce

From a ScopeDelta checkout, with Git and Python 3.11+:

```bash
git clone https://github.com/anthropics/skills.git ../public-skills
python3 -m dev.evaluate_real_updates --repo ../public-skills
python3 -m scopedelta git --repo ../public-skills \
  --base ef740771ac901e03fbca3ce4e1c453a96010f30a \
  --head 4e6907a33c3c0c9ce7c1836980546aaba78a34b5 \
  --path skills/docx --format html -o ../docx-update-review.html
```

The final comparison exits 1 because files changed. Both commits must be present
locally; the comparator itself does not fetch or execute source. Full clones can
change in size over time. For a small fetch, initialize a separate local repo and
fetch the two explicit commit IDs from the public upstream instead.
