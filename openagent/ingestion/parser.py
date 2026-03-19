"""Parse PDF, MD, TXT, CSV files into plain text."""

from __future__ import annotations

import csv
import io
from pathlib import Path


def parse_file(path: Path) -> str:
    """Dispatch to the right parser by file extension. Returns plain text."""
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return _parse_pdf(path)
    if suffix in (".md", ".markdown"):
        return _parse_markdown(path)
    if suffix == ".txt":
        return path.read_text(encoding="utf-8", errors="replace")
    if suffix == ".csv":
        return _parse_csv(path)
    # Fallback: try reading as text
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except Exception as exc:
        raise ValueError(f"Unsupported or unreadable file: {path} ({exc})") from exc


def _parse_pdf(path: Path) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise ImportError("pypdf is required for PDF parsing. Install with: pip install pypdf") from exc

    reader = PdfReader(str(path))
    pages = []
    for page in reader.pages:
        text = page.extract_text()
        if text:
            pages.append(text.strip())
    return "\n\n".join(pages)


def _parse_markdown(path: Path) -> str:
    """Convert Markdown to plain text by stripping markup."""
    try:
        from markdown_it import MarkdownIt
    except ImportError:
        # Fall back to returning raw markdown text
        return path.read_text(encoding="utf-8", errors="replace")

    raw = path.read_text(encoding="utf-8", errors="replace")
    md = MarkdownIt()
    tokens = md.parse(raw)
    # Extract all inline text content from tokens
    lines = []
    for token in tokens:
        if token.children:
            for child in token.children:
                if child.type == "inline" or child.type == "text":
                    if child.content:
                        lines.append(child.content)
        elif token.content:
            lines.append(token.content)
    text = "\n".join(lines) if lines else raw
    return text


def _parse_csv(path: Path) -> str:
    """Convert CSV to a readable text representation."""
    raw = path.read_text(encoding="utf-8", errors="replace")
    reader = csv.DictReader(io.StringIO(raw))
    rows = list(reader)
    if not rows:
        return ""

    fieldnames = reader.fieldnames or []
    lines = [" | ".join(str(f) for f in fieldnames)]
    lines.append("-" * len(lines[0]))
    for row in rows:
        lines.append(" | ".join(str(row.get(f, "")) for f in fieldnames))
    return "\n".join(lines)
