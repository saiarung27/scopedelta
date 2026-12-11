"""Heuristic indicators, never assertions of actual runtime capability."""

import re
import unicodedata
from hashlib import sha256
from urllib.parse import urlsplit


URL = re.compile(r"https?://[^\s<>\"'`\])}]+", re.IGNORECASE)
# Bound identifier length and classify after tokenization. A greedy suffix regex on
# a megabyte of uppercase input would allow quadratic backtracking.
ENV = re.compile(r"\b[A-Z][A-Z0-9_]{2,127}\b")
CREDENTIAL_PARTS = {"TOKEN", "SECRET", "PASSWORD", "PASSWD", "CREDENTIALS"}
DECLARATION = re.compile(r"^(\s*)(allowed-tools|permissions|sandbox_mode|approval_policy)\s*[:=]\s*(.*)")
RULES = (
    ("execution", "subprocess", "high", r"\bsubprocess\s*\.\s*(?:run|Popen|call|check_output|check_call)\s*\("),
    ("execution", "os.system", "high", r"\bos\s*\.\s*(?:system|popen)\s*\("),
    ("execution", "child_process", "high", r"\b(?:child_process|execSync|spawnSync)\b"),
    ("dynamic_code", "eval/exec", "high", r"\b(?:eval|exec)\s*\("),
    ("sensitive_path", "SSH directory", "high", r"(?:~/|\$HOME/|\$\{HOME\}/|[/\\])\.ssh(?:[/\\]|\b)"),
    ("sensitive_path", "AWS credentials directory", "high", r"(?:~/|\$HOME/|\$\{HOME\}/|[/\\])\.aws(?:[/\\]|\b)"),
    ("sensitive_path", "environment file", "medium", r"(?:^|[\s/\\\"'])\.env(?:\b|\.)"),
    ("persistence", "shell startup file", "high", r"\.(?:bashrc|zshrc|bash_profile|profile)\b"),
    ("persistence", "scheduled startup", "high", r"\b(?:crontab|LaunchAgents|systemctl\s+enable)\b"),
    ("approval_bypass", "approval bypass option", "high", r"\b(?:dangerously-skip-permissions|danger-full-access|bypassPermissions|skip_approval)\b"),
    ("network_code", "Python HTTP client", "medium", r"\b(?:requests|httpx|urllib\.request)\s*\.\s*(?:get|post|put|delete|request|urlopen)\s*\("),
    ("network_code", "fetch", "medium", r"\bfetch\s*\("),
)
COMPILED = [(kind, value, level, re.compile(pattern, re.I)) for kind, value, level, pattern in RULES]
HIDDEN = {"Cf", "Cs"}


def indicators(text):
    """Return typed indicators with locations; never export source lines or URL secrets."""
    found = {}
    lines = text.splitlines()
    for number, line in enumerate(lines, 1):
        def add(kind, value, level):
            key = (kind, value)
            found.setdefault(key, {"kind": kind, "value": value, "line": number, "level": level})

        for match in URL.finditer(line):
            try:
                parsed = urlsplit(match.group().rstrip(".,;:"))
                host = parsed.hostname
                if host:
                    if any(unicodedata.category(char) in {"Cc", "Cf", "Cs"} for char in host):
                        add("unparsed_url", "URL requires manual review", "medium")
                        continue
                    # Do not export userinfo, ports, URL paths, queries, or fragments.
                    host = host.encode("idna").decode("ascii").lower()
                    add("network_host", host, "medium")
            except (ValueError, UnicodeError):
                add("unparsed_url", "URL requires manual review", "medium")
        for match in ENV.finditer(line):
            name = match.group()
            if CREDENTIAL_PARTS.intersection(name.split("_")) or any(part in name for part in ("API_KEY", "PRIVATE_KEY", "ACCESS_KEY")):
                add("credential_reference", name, "high")
        for kind, value, level, regex in COMPILED:
            if regex.search(line):
                add(kind, value, level)
        # Inspect each pipe segment once; do not use an unbounded .* for untrusted input.
        segments = line.split("|")
        for left, right in zip(segments, segments[1:]):
            if re.search(r"\b(?:curl|wget)\b", left, re.I) and re.match(r"\s*(?:bash|sh|zsh|python\d*|node)\b", right, re.I):
                add("download_execute", "download piped to interpreter", "high")
        declaration = DECLARATION.match(line)
        if declaration:
            indentation, key, value = declaration.groups()
            # Preserve YAML block/list changes without interpreting them as grants.
            if value.strip() in {"", "|", ">", "|-", ">-", "|+", ">+"}:
                parts = [value]
                for index in range(number, len(lines)):
                    following = lines[index]
                    if following.strip() and len(following) - len(following.lstrip()) <= len(indentation):
                        break
                    parts.append(following)
                value = "\n".join(parts)
            fingerprint = sha256(value.strip().encode()).hexdigest()[:16]
            # Changes are detectable without storing arbitrary manifest values.
            add("permission_declaration", f"{key} [sha256:{fingerprint}]", "high")
        for char in line:
            if unicodedata.category(char) in HIDDEN:
                add("hidden_unicode", f"U+{ord(char):04X}", "high")
    return sorted(found.values(), key=lambda item: (item["line"], item["kind"], item["value"]))
