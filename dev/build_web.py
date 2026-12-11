"""Build the browser-local comparator with no external runtime assets."""
import base64
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def safe_json(value):
    return json.dumps(value, ensure_ascii=True).replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')


def script_hashes(page):
    return ' '.join("'sha256-" + base64.b64encode(hashlib.sha256(script.encode()).digest()).decode() + "'" for script in re.findall(r'<script>(.*?)</script>', page, re.S))


def build():
    template = (ROOT / 'scopedelta/report.html').read_text()
    template = template.replace('__SCRIPTHASHES__', script_hashes(template))
    page = (ROOT / 'web/index.html').read_text()
    values = {'__RULES__': safe_json(json.loads((ROOT / 'scopedelta/rules.json').read_text())), '__REPORT_TEMPLATE__': safe_json(template), '__ENGINE__': (ROOT / 'web/engine.js').read_text(), '__APP__': (ROOT / 'web/app.js').read_text()}
    for key, value in values.items():
        page = page.replace(key, value)
    page = page.replace('__SCRIPTHASHES__', script_hashes(page))
    output = ROOT / 'docs/site/index.html'
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(page)
    print(f'Built {output.relative_to(ROOT)} ({len(page.encode())} bytes)')
    return page


if __name__ == '__main__':
    build()
