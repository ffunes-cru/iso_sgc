"""The user guide: read from `docs/guia/<role>.md` and turned into HTML for the printable report.

The Markdown files are the only source: the documentation site (Sphinx) publishes them as they are and the PDF
printed from Odoo is rendered from the same text, so the two cannot drift apart. Only the small subset of
Markdown the guide uses is supported: `#`/`##` headings, paragraphs, `-` and `1.` lists, `**bold**`, `*italic*`
and `` `code` ``.
"""
import re
from pathlib import Path

from markupsafe import Markup, escape

GUIDE_DIR = Path(__file__).resolve().parent.parent / "docs" / "guia"
# Role key -> file name (without .md). `index` is the introduction every role gets first.
ROLES = {
    "owner": "dueno",
    "analyst": "analista",
    "action": "responsable-accion",
    "reviewer": "revisor",
    "admin": "administrador",
}

_INLINE = (
    (re.compile(r"\*\*(.+?)\*\*"), r"<strong>\1</strong>"),
    (re.compile(r"\*(.+?)\*"), r"<em>\1</em>"),
    (re.compile(r"`(.+?)`"), r"<code>\1</code>"),
)


def _inline(text):
    html = str(escape(text))
    for pattern, replacement in _INLINE:
        html = pattern.sub(replacement, html)
    return html


def markdown_to_html(text):
    """Convert the guide's Markdown subset to HTML. The text is escaped first: no raw HTML gets through."""
    out, paragraph, list_tag = [], [], None

    def close():
        nonlocal list_tag
        if paragraph:
            out.append(f"<p>{_inline(' '.join(paragraph))}</p>")
            paragraph.clear()
        if list_tag:
            out.append(f"</{list_tag}>")
            list_tag = None

    for raw in text.splitlines():
        line = raw.rstrip()
        heading = re.match(r"^(#{1,3})\s+(.*)$", line)
        item = re.match(r"^\s*(-|\d+\.)\s+(.*)$", line)
        if heading:
            close()
            level = len(heading.group(1)) + 1  # the report title is the h1
            out.append(f"<h{level}>{_inline(heading.group(2))}</h{level}>")
        elif item:
            tag = "ul" if item.group(1) == "-" else "ol"
            if paragraph or list_tag != tag:
                close()
                out.append(f"<{tag}>")
                list_tag = tag
            out.append(f"<li>{_inline(item.group(2))}</li>")
        elif not line.strip():
            close()
        elif list_tag and raw.startswith(" "):  # a list item continued on the next line
            out[-1] = out[-1][:-5] + " " + _inline(line.strip()) + "</li>"
        else:
            if list_tag:
                close()
            paragraph.append(line.strip())
    close()
    return Markup("\n".join(out))  # noqa: S704 - built from escaped text and our own tags


def guide_html(role):
    """HTML of the guide of one role: the introduction followed by the page of the role."""
    pages = [GUIDE_DIR / "index.md", GUIDE_DIR / f"{ROLES[role]}.md"]
    return Markup("\n").join(markdown_to_html(page.read_text(encoding="utf-8")) for page in pages)
