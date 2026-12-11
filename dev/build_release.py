"""Create checksums and a demo alongside already-built release distributions."""

import hashlib
from pathlib import Path

from scopedelta.demo import demo_reports
from scopedelta.render import html_report


def main():
    target = Path("dist")
    target.mkdir(exist_ok=True)
    (target / "ScopeDelta_Demo.html").write_text(html_report(demo_reports()), encoding="utf-8")
    (target / 'ScopeDelta_Local_Compare.html').write_bytes(Path('docs/site/index.html').read_bytes())
    for name in ('ScopeDelta-Launch.mp4', 'ScopeDelta-Report.png'):
        (target / name).write_bytes((Path('docs/assets') / name).read_bytes())
    paths = sorted(path for path in target.iterdir() if path.is_file() and path.name != "SHA256SUMS")
    lines = [f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}" for path in paths]
    (target / "SHA256SUMS").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
