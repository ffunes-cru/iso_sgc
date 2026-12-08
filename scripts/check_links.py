#!/usr/bin/env python3
"""Checks that the links of the README point to files that exist.

Sphinx already checks the links of the pages of docs/ (`sphinx-build -W`), both to other pages and to files of
the module; the README is outside the site, so nobody else checks it. Web links are not followed.

    python3 scripts/check_links.py        (exit code 1 if a link is broken)
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")


def broken_links():
    page = ROOT / "README.md"
    text = re.sub(r"```.*?```", "", page.read_text(encoding="utf-8"), flags=re.S)
    for target in LINK.findall(text):
        if re.match(r"^(https?:|mailto:|#)", target):
            continue
        if not (page.parent / target.split("#")[0]).resolve().exists():
            yield f"{page.relative_to(ROOT)}: {target}"


if __name__ == "__main__":
    broken = list(broken_links())
    for line in broken:
        print(line)  # noqa: T201 - command-line script
    sys.exit(1 if broken else 0)
