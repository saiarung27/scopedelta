"""Plain text and self-contained offline HTML output."""

import base64
import hashlib
import json
import re
from importlib.resources import files


def text_report(report):
    lines = [f"ScopeDelta · {report['verdict']}", f"{report['before']['label']} → {report['after']['label']}", f"{len(report['changes'])} changed files · {len(report['added_signals'])} added indicators · {len(report['removed_signals'])} removed indicators", ""]
    for item in report["added_signals"]:
        lines.append(f"+ [{item['level']}] {item['kind']}: {item['value']} ({item['path']}:{item['line']})")
    for item in report["removed_signals"]:
        lines.append(f"- {item['kind']}: {item['value']} ({item['path']}:{item['line']})")
    for item in report["changes"]:
        lines.append(f"  {item['status']}: " + (f"{item['previous_path']} → " if item.get('previous_path') else '') + item['path'])
    for item in report.get("reference_changes", []):
        lines.append(f"  [reference {item['status']}] {item['value']} ({item['path']}:{item['line']})")
    for item in report["issues"]:
        lines.append(f"! {item['side']}: {item['message']}")
    lines.extend(["", report["notice"]])
    return "\n".join(lines) + "\n"


def html_report(reports):
    template = files("scopedelta").joinpath("report.html").read_text(encoding="utf-8")
    data = json.dumps({"reports": reports}, ensure_ascii=True).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    result = template.replace("__SCOPEDATA__", data)
    scripts = re.findall(r"<script>(.*?)</script>", result, re.S)
    hashes = " ".join("'sha256-" + base64.b64encode(hashlib.sha256(script.encode()).digest()).decode() + "'" for script in scripts)
    return result.replace("__SCRIPTHASHES__", hashes)
