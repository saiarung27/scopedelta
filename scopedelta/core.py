"""Bounded, read-only snapshots and deterministic before/after comparisons."""

import hashlib
import json
import os
import selectors
import stat
import subprocess
import time
from pathlib import Path, PurePosixPath

from .signals import analyze_text

SCHEMA = "scopedelta.snapshot.v1"
REPORT_SCHEMA = "scopedelta.report.v1"
MAX_FILES = 2000
MAX_ENTRIES = 5000
MAX_FILE_BYTES = 1024 * 1024
MAX_TOTAL_BYTES = 16 * 1024 * 1024
MAX_DEPTH = 32
GIT_TIMEOUT = 20
IGNORED = {".git", "node_modules", ".venv", "venv", "__pycache__"}
CODE_SUFFIXES = {".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".sh", ".bash", ".zsh", ".ps1", ".rb", ".pl", ".bat", ".cmd", ".exe", ".dll", ".so", ".dylib", ".wasm"}


def clean_label(value):
    """Make untrusted paths safe for terminals, logs, and report strings."""
    return "".join(char if char.isprintable() and ord(char) not in range(0x202A, 0x202F) else f"\\u{ord(char):04x}" for char in str(value))


def valid_path(value):
    return isinstance(value, str) and value != "" and not value.startswith("/") and "\\" not in value and "\x00" not in value and all(part not in {"", ".", ".."} for part in value.split("/"))


def file_record(data, mode):
    result = {"sha256": hashlib.sha256(data).hexdigest(), "size": len(data), "mode": mode, "binary": False, "signals": []}
    try:
        if b"\x00" in data:
            raise UnicodeError("binary")
        text = data.decode("utf-8")
    except UnicodeError:
        result["binary"] = True
    else:
        result["signals"], result["references"] = analyze_text(text)
    return result


def snapshot_digest(files):
    return hashlib.sha256(json.dumps(files, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()


def new_snapshot(label):
    return {"schema": SCHEMA, "label": clean_label(label), "files": {}, "issues": [], "excluded": [], "digest": ""}


def finish(snapshot):
    snapshot["digest"] = snapshot_digest(snapshot["files"])
    return snapshot


def snapshot_directory(directory):
    """Read using directory descriptors and NOFOLLOW on POSIX; never follow links."""
    root = Path(directory).absolute()
    snap = new_snapshot(root.name)
    budget = {"entries": 0, "bytes": 0}
    try:
        if root.is_symlink() or not root.is_dir():
            raise ValueError("Input must be a real directory, not a symlink")
        if os.name != "posix" or not hasattr(os, "O_NOFOLLOW"):
            snap["issues"].append("This preview requires POSIX no-follow file reads (Linux/macOS). Windows support is pending.")
            return finish(snap)
        root_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except (OSError, ValueError):
        snap["issues"].append("Input directory is missing, unreadable, or a symbolic link")
        return finish(snap)

    def visit(fd, parent="", depth=0):
        if depth > MAX_DEPTH:
            snap["issues"].append(f"Depth limit: {clean_label(parent)}")
            return
        # Consume lazily: listing a hostile directory must not allocate without a cap.
        try:
            with os.scandir(fd) as entries:
                names = []
                for entry in entries:
                    budget["entries"] += 1
                    if budget["entries"] > MAX_ENTRIES:
                        snap["issues"].append("Directory-entry limit reached")
                        return
                    names.append(entry.name)
            for name in sorted(names):
                relative = f"{parent}/{name}" if parent else name
                display = clean_label(relative)
                if not valid_path(relative):
                    snap["issues"].append(f"Unsupported path: {display}")
                    continue
                if name in IGNORED:
                    snap["excluded"].append(display)
                    continue
                try:
                    info = os.stat(name, dir_fd=fd, follow_symlinks=False)
                    if stat.S_ISLNK(info.st_mode):
                        snap["issues"].append(f"Symbolic link not followed: {display}")
                    elif stat.S_ISDIR(info.st_mode):
                        child = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                        try:
                            visit(child, relative, depth + 1)
                        finally:
                            os.close(child)
                    elif not stat.S_ISREG(info.st_mode):
                        snap["issues"].append(f"Special file not read: {display}")
                    else:
                        if len(snap["files"]) >= MAX_FILES:
                            snap["issues"].append("File-count limit reached")
                            return
                        if info.st_size > MAX_FILE_BYTES or budget["bytes"] + info.st_size > MAX_TOTAL_BYTES:
                            snap["issues"].append(f"Byte limit: {display}")
                            continue
                        child = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
                        try:
                            before = os.fstat(child)
                            if not stat.S_ISREG(before.st_mode):
                                snap["issues"].append(f"File changed type while scanning: {display}")
                                continue
                            with os.fdopen(os.dup(child), "rb") as stream:
                                data = stream.read(MAX_FILE_BYTES + 1)
                            after = os.fstat(child)
                            visible = os.stat(name, dir_fd=fd, follow_symlinks=False)
                            stable = (before.st_ino, before.st_dev, before.st_size, before.st_mtime_ns, before.st_ctime_ns) == (after.st_ino, after.st_dev, after.st_size, after.st_mtime_ns, after.st_ctime_ns)
                            if not stable or visible.st_ino != after.st_ino or visible.st_dev != after.st_dev or before.st_ino != info.st_ino or len(data) != after.st_size:
                                snap["issues"].append(f"File changed while scanning: {display}")
                                continue
                            if len(data) > MAX_FILE_BYTES or budget["bytes"] + len(data) > MAX_TOTAL_BYTES:
                                snap["issues"].append(f"Byte limit: {display}")
                                continue
                            budget["bytes"] += len(data)
                            mode = "100755" if after.st_mode & 0o111 else "100644"
                            snap["files"][relative] = file_record(data, mode)
                        finally:
                            os.close(child)
                except OSError:
                    snap["issues"].append(f"Unreadable or changed path: {display}")
        except OSError:
            snap["issues"].append(f"Unreadable directory: {clean_label(parent) or '.'}")

    try:
        visit(root_fd)
    finally:
        os.close(root_fd)
    if not snap["files"]:
        snap["issues"].append("No reviewable files found")
    return finish(snap)


class GitReadError(ValueError):
    pass


def git_read(repo, args, max_bytes=MAX_TOTAL_BYTES):
    """Read fixed Git plumbing commands. No checkout, hooks, filters, or shell."""
    process = None
    try:
        process = subprocess.Popen(["git", "--no-replace-objects", "-C", str(repo), *args], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env={**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_NO_LAZY_FETCH": "1", "GIT_TERMINAL_PROMPT": "0"})
        deadline = time.monotonic() + GIT_TIMEOUT
        chunks, total = [], 0
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ)
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not selector.select(remaining):
                    raise GitReadError("Git read timed out")
                chunk = os.read(process.stdout.fileno(), min(65536, max_bytes + 1 - total))
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise GitReadError("Git output limit reached")
                chunks.append(chunk)
        if process.wait(timeout=max(.001, deadline - time.monotonic())):
            raise GitReadError("Git object or revision is unavailable locally")
        return b"".join(chunks)
    except (OSError, subprocess.TimeoutExpired, ValueError) as exc:
        if isinstance(exc, GitReadError):
            raise
        raise GitReadError("Git read failed or timed out") from exc
    finally:
        if process is not None:
            if process.poll() is None:
                process.kill()
            process.wait()
            if process.stdout:
                process.stdout.close()


def snapshot_git(repo, revision, subpath=""):
    snap = new_snapshot(f"git:{revision}")
    if subpath and not valid_path(subpath):
        snap["issues"].append("Git path must be a relative POSIX path without traversal")
        return finish(snap)
    try:
        commit = git_read(repo, ["rev-parse", "--verify", "--end-of-options", f"{revision}^{{commit}}"], 128).decode().strip()
        if not all(c in "0123456789abcdef" for c in commit) or len(commit) not in {40, 64}:
            raise GitReadError("Invalid commit object")
        # Object IDs are frozen before any file reads; no ref drift during a scan.
        tree = f"{commit}:{subpath}" if subpath else commit
        inventory = git_read(repo, ["ls-tree", "-r", "-z", "-l", tree], MAX_ENTRIES * 2048)
        rows = inventory.split(b"\x00")
        if len(rows) - 1 > MAX_ENTRIES:
            raise GitReadError("Git entry-count limit reached")
        total = 0
        for row in rows:
            if not row:
                continue
            metadata, path_bytes = row.split(b"\t", 1)
            mode, kind, oid, size_bytes = metadata.split()
            relative = path_bytes.decode("utf-8", errors="strict")
            if not valid_path(relative):
                snap["issues"].append("Unsupported Git path")
                continue
            if any(part in IGNORED for part in PurePosixPath(relative).parts):
                snap["excluded"].append(clean_label(relative))
                continue
            if mode not in {b"100644", b"100755"} or kind != b"blob":
                snap["issues"].append(f"Link or submodule not inspected: {clean_label(relative)}")
                continue
            size = int(size_bytes)
            if len(snap["files"]) >= MAX_FILES or size > MAX_FILE_BYTES or total + size > MAX_TOTAL_BYTES:
                snap["issues"].append(f"Git file/byte limit: {clean_label(relative)}")
                continue
            data = git_read(repo, ["cat-file", "blob", oid.decode("ascii")], MAX_FILE_BYTES)
            if len(data) != size:
                raise GitReadError("Git blob size mismatch")
            total += size
            snap["files"][relative] = file_record(data, mode.decode())
        snap["label"] = f"git:{commit[:12]}" + (f":{clean_label(subpath)}" if subpath else "")
    except (GitReadError, ValueError, UnicodeError) as exc:
        snap["issues"].append(clean_label(str(exc)))
    if not snap["files"]:
        snap["issues"].append("No reviewable Git files found")
    return finish(snap)


def compare(before, after):
    files_before, files_after = before["files"], after["files"]
    changes, added_signals, removed_signals, reference_changes = [], [], [], []
    # Pair only removed/added paths with identical bytes. This is content
    # equivalence, not evidence of Git history or equivalent runtime behavior.
    removed_by_hash = {}
    for path in sorted(files_before.keys() - files_after.keys()):
        removed_by_hash.setdefault(files_before[path]['sha256'], []).append(path)
    moved = {}
    for path in sorted(files_after.keys() - files_before.keys()):
        matches = removed_by_hash.get(files_after[path]['sha256'], [])
        if matches:
            moved[path] = matches.pop(0)
    old_paths = set(moved.values())
    for path in sorted((set(files_before) | set(files_after)) - old_paths):
        previous = moved.get(path, path)
        old, new = files_before.get(previous), files_after.get(path)
        if old and new and (old["sha256"], old["mode"]) == (new["sha256"], new["mode"]):
            if path not in moved:
                continue
        status = "renamed" if path in moved else "added" if old is None else "removed" if new is None else "modified"
        change = {"path": clean_label(path), "status": status, "before": {k: old[k] for k in ("sha256", "size", "mode", "binary")} if old else None, "after": {k: new[k] for k in ("sha256", "size", "mode", "binary")} if new else None}
        if path in moved:
            change['previous_path'] = clean_label(previous)
        changes.append(change)
        old_keys = {(s["kind"], s["value"]): s for s in old["signals"]} if old else {}
        new_keys = {(s["kind"], s["value"]): s for s in new["signals"]} if new else {}
        for key in sorted(new_keys.keys() - old_keys.keys()):
            added_signals.append({"path": clean_label(path), **new_keys[key]})
        for key in sorted(old_keys.keys() - new_keys.keys()):
            removed_signals.append({"path": clean_label(previous), **old_keys[key]})
        for side, record, other, reference_path in (("added", new, old, path), ("removed", old, new, previous)):
            other_refs = {(s['kind'], s['value']) for s in other.get('references', [])} if other else set()
            for item in record.get('references', []) if record else []:
                if (item['kind'], item['value']) not in other_refs:
                    reference_changes.append({"status": side, "path": clean_label(reference_path), **item})
        if new and (not old or old["mode"] != new["mode"]) and new["mode"] == "100755":
            added_signals.append({"path": clean_label(path), "kind": "executable_file", "value": "Executable bit added", "line": 1, "level": "high"})
        if new and (not old or (path in moved and PurePosixPath(previous).suffix.lower() not in CODE_SUFFIXES)) and PurePosixPath(path).suffix.lower() in CODE_SUFFIXES:
            added_signals.append({"path": clean_label(path), "kind": "new_code_file", "value": "New code artifact; inspect the full file", "line": 1, "level": "medium"})
        if new and new["binary"] and (not old or new['sha256'] != old['sha256']):
            added_signals.append({"path": clean_label(path), "kind": "opaque_artifact", "value": "Changed binary or non-UTF-8 content; not semantically inspected", "line": 1, "level": "high"})
    issues = [{"side": side, "message": item} for side, snapshot in (("before", before), ("after", after)) for item in snapshot["issues"]]
    # Any excluded material prevents an exhaustive comparison, including excluded code.
    for side, snapshot in (("before", before), ("after", after)):
        if snapshot["excluded"]:
            issues.append({"side": side, "message": f"Excluded {len(snapshot['excluded'])} paths; content was not inspected"})
    verdict = "INCOMPLETE" if issues else "REVIEW_REQUIRED" if changes else "UNCHANGED"
    return {"schema": REPORT_SCHEMA, "scope": "file-bytes-and-modes", "verdict": verdict, "before": {"label": before["label"], "digest": before["digest"], "files": len(files_before)}, "after": {"label": after["label"], "digest": after["digest"], "files": len(files_after)}, "changes": changes, "added_signals": added_signals, "removed_signals": removed_signals, "reference_changes": reference_changes, "issues": issues, "limits": {"max_files": MAX_FILES, "max_file_bytes": MAX_FILE_BYTES, "max_total_bytes": MAX_TOTAL_BYTES}, "notice": "Indicators are static text matches, not observed behavior or effective permissions. UNCHANGED means matching scanned paths, bytes and executable modes, not safe. Identical-byte moves still require review: path changes can change behavior. Explicit namespace URI references are listed separately. Reports omit source lines and URL credentials but still contain filenames, hostnames and credential variable names; review before sharing."}


def load_snapshot(path):
    """Validate user-supplied baselines before using any fields in reports."""
    try:
        if not hasattr(os, "O_NOFOLLOW"):
            raise ValueError("Baseline reads require POSIX no-follow support")
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode):
                raise ValueError("Baseline must be a regular file")
            if info.st_size > MAX_TOTAL_BYTES:
                raise ValueError("Baseline is too large")
            with os.fdopen(os.dup(fd), "rb") as handle:
                data = handle.read(MAX_TOTAL_BYTES + 1)
        finally:
            os.close(fd)
        if len(data) > MAX_TOTAL_BYTES:
            raise ValueError("Baseline is too large")
        value = json.loads(data)
        if not isinstance(value, dict) or value.get("schema") != SCHEMA:
            raise ValueError("Unsupported baseline schema")
        if not isinstance(value.get("label"), str) or not isinstance(value.get("files"), dict) or len(value["files"]) > MAX_FILES:
            raise ValueError("Invalid baseline metadata")
        for field in ("issues", "excluded"):
            if not isinstance(value.get(field), list) or not all(isinstance(x, str) for x in value[field]):
                raise ValueError("Invalid baseline coverage")
        for name, record in value["files"].items():
            if not valid_path(name) or not isinstance(record, dict):
                raise ValueError("Invalid baseline path")
            if not isinstance(record.get("sha256"), str) or len(record["sha256"]) != 64 or any(c not in "0123456789abcdef" for c in record["sha256"]):
                raise ValueError("Invalid baseline digest")
            if type(record.get("size")) is not int or not 0 <= record["size"] <= MAX_FILE_BYTES or type(record.get("binary")) is not bool or record.get("mode") not in {"100644", "100755"}:
                raise ValueError("Invalid baseline file metadata")
            if not isinstance(record.get("signals"), list):
                raise ValueError("Invalid baseline signals")
            for item in record["signals"]:
                if not isinstance(item, dict) or not all(isinstance(item.get(k), str) for k in ("kind", "value", "level")) or type(item.get("line")) is not int or item["line"] < 1 or item["level"] not in {"medium", "high"}:
                    raise ValueError("Invalid baseline indicator")
            if not isinstance(record.get('references', []), list):
                raise ValueError('Invalid baseline references')
            for item in record.get('references', []):
                if not isinstance(item, dict) or item.get('kind') != 'namespace_reference' or not isinstance(item.get('value'), str) or item.get('level') != 'info' or type(item.get('line')) is not int or item['line'] < 1:
                    raise ValueError('Invalid baseline reference')
        if snapshot_digest(value["files"]) != value.get("digest"):
            raise ValueError("Baseline content digest mismatch")
        # Text imported from a baseline must be terminal-safe too.
        value["label"] = clean_label(value["label"])
        value["issues"] = [clean_label(x) for x in value["issues"]]
        value["excluded"] = [clean_label(x) for x in value["excluded"]]
        for record in value["files"].values():
            for item in record["signals"] + record.get('references', []):
                for field in ("kind", "value"):
                    item[field] = clean_label(item[field])
        return value
    except (OSError, UnicodeError, json.JSONDecodeError, RecursionError, TypeError, KeyError) as exc:
        raise ValueError("Unreadable or malformed baseline") from exc
