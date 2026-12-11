import argparse
import json
import os
import sys
from pathlib import Path

from . import __version__
from .core import MAX_TOTAL_BYTES, clean_label, compare, load_snapshot, snapshot_directory, snapshot_git
from .demo import demo_reports
from .render import html_report, text_report


def emit(content, output):
    if not output:
        sys.stdout.write(content)
        return
    # Output must be new. Never follow a symlink or replace the reviewed baseline.
    fd = os.open(output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(content)
    except BaseException:
        Path(output).unlink(missing_ok=True)
        raise


def report_options(parser):
    parser.add_argument("--format", choices=("text", "json", "html"), default="text")
    parser.add_argument("-o", "--output", help="Write to a new file; existing files are never replaced")


def build_parser():
    parser = argparse.ArgumentParser(prog="scopedelta", description="Review what an AI skill update adds. Offline; no code from the input is executed.")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    diff = commands.add_parser("compare", help="Compare two local directories")
    diff.add_argument("before")
    diff.add_argument("after")
    report_options(diff)
    git = commands.add_parser("git", help="Compare two local Git commits without checkout")
    git.add_argument("--repo", default=".")
    git.add_argument("--base", required=True)
    git.add_argument("--head", default="HEAD")
    git.add_argument("--path", default="", help="Skill directory relative to the Git repository root")
    report_options(git)
    snapshot = commands.add_parser("snapshot", help="Save a baseline after reviewing the input")
    snapshot.add_argument("directory")
    snapshot.add_argument("-o", "--output", required=True)
    check = commands.add_parser("check", help="Report drift from a previously reviewed baseline")
    check.add_argument("directory")
    check.add_argument("--baseline", required=True)
    report_options(check)
    demo = commands.add_parser("demo", help="Run built-in synthetic examples; no network or installation")
    report_options(demo)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "snapshot":
            value = snapshot_directory(args.directory)
            if value["issues"] or value["excluded"]:
                sys.stderr.write("ScopeDelta: baseline refused because scan coverage is incomplete.\n")
                for item in value["issues"]:
                    sys.stderr.write(f"  {item}\n")
                return 2
            emit(json.dumps(value, indent=2, ensure_ascii=True) + "\n", args.output)
            return 0
        if args.command == "demo":
            reports = demo_reports()
            # Demonstrations show review-required states intentionally and exit successfully.
            exit_code = 0
        else:
            if args.command == "compare":
                before, after = snapshot_directory(args.before), snapshot_directory(args.after)
            elif args.command == "check":
                before, after = load_snapshot(args.baseline), snapshot_directory(args.directory)
            else:
                before = snapshot_git(args.repo, args.base, args.path)
                after = snapshot_git(args.repo, args.head, args.path)
            reports = [compare(before, after)]
            exit_code = {"UNCHANGED": 0, "REVIEW_REQUIRED": 1, "INCOMPLETE": 2}[reports[0]["verdict"]]
        if args.format == "html":
            content = html_report(reports)
        elif args.format == "json":
            content = json.dumps(reports if args.command == "demo" else reports[0], indent=2, ensure_ascii=True) + "\n"
        else:
            content = "\n".join(text_report(report) for report in reports)
        if len(content.encode("utf-8")) > MAX_TOTAL_BYTES * 4:
            raise ValueError("Report output limit reached")
        emit(content, args.output)
        return exit_code
    except FileExistsError:
        sys.stderr.write("ScopeDelta: output already exists. Choose a new filename.\n")
        return 2
    except ValueError as exc:
        sys.stderr.write(f"ScopeDelta: {clean_label(str(exc))}\n")
        return 2
    except (OSError, RecursionError):
        sys.stderr.write("ScopeDelta: input or output is unavailable. Check paths and permissions.\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
