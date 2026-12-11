"""Heuristic indicators, never assertions of actual runtime capability."""

import re
import json
import unicodedata
from hashlib import sha256
from importlib.resources import files
from urllib.parse import urlsplit


CONFIG = json.loads(files('scopedelta').joinpath('rules.json').read_text())
URL = re.compile(CONFIG['url_pattern'], re.IGNORECASE)
# Bound identifier length and classify after tokenization. A greedy suffix regex on
# a megabyte of uppercase input would allow quadratic backtracking.
ENV = re.compile(CONFIG['env_pattern'])
CREDENTIAL_PARTS = {"TOKEN", "SECRET", "PASSWORD", "PASSWD", "CREDENTIALS"}
DECLARATION = re.compile(CONFIG['declaration_pattern'])
RULES = CONFIG['rules']
COMPILED = [(kind, value, level, re.compile(pattern, re.I)) for kind, value, level, pattern in RULES]
HIDDEN = {"Cf", "Cs"}
NS_MAP = re.compile(CONFIG['ns_map_pattern'], re.I)
NS_VALUE = re.compile(CONFIG['ns_value_pattern'], re.I)
XMLNS = re.compile(CONFIG['xmlns_pattern'], re.I)


def indicators(text):
    """Return typed indicators with locations; never export source lines or URL secrets."""
    return analyze_text(text)[0]


def analyze_text(text):
    """Keep explicit namespace URI references separate; they are identifiers, not requests.

    This deliberately recognizes a small set of literal declaration shapes. An
    HTTP client call on the same line keeps URL hosts in the review indicators.
    """
    found = {}
    references = {}
    lines = text.splitlines()
    namespace_indent = None
    for number, line in enumerate(lines, 1):
        if namespace_indent is not None and line.strip() and len(line) - len(line.lstrip()) <= namespace_indent and not NS_MAP.search(line):
            namespace_indent = None
        namespace_map = NS_MAP.search(line)
        namespace = bool(namespace_map or namespace_indent is not None or NS_VALUE.search(line) or XMLNS.search(line))
        if namespace_map and '}' not in line:
            namespace_indent = len(line) - len(line.lstrip())
        network_call = any(kind == 'network_code' and regex.search(line) for kind, _, _, regex in COMPILED) or bool(re.search(r'\b(?:curl|wget)\b', line, re.I))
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
                    if namespace and not network_call:
                        references.setdefault(('namespace_reference', host), {"kind": "namespace_reference", "value": host, "line": number, "level": "info"})
                    else:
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
    sort = lambda item: (item["line"], item["kind"], item["value"])
    return sorted(found.values(), key=sort), sorted(references.values(), key=sort)
