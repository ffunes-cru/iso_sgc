#!/usr/bin/env python3
"""Checks that the links between the README and the documentation point to files that exist.

MkDocs already checks the links between the pages of docs/ (`mkdocs build --strict`); this covers the README,
which is outside the site, and the anchors nobody else checks. Web links are not followed.

    python3 scripts/check_links.py        (exit code 1 if a link is broken)
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")


def broken_links():
    pages = [ROOT / "README.md", *sorted((ROOT / "docs").rglob("*.md"))]
    for page in pages:
        text = re.sub(r"```.*?```", "", page.read_text(encoding="utf-8"), flags=re.S)
        for target in LINK.findall(text):
            if re.match(r"^(https?:|mailto:|#)", target):
                continue
            path = (page.parent / target.split("#")[0]).resolve()
            if not path.exists():
                yield f"{page.relative_to(ROOT)}: {target}"


if __name__ == "__main__":
    broken = list(broken_links())
    for line in broken:
        print(line)  # noqa: T201 - command-line script
    sys.exit(1 if broken else 0)
