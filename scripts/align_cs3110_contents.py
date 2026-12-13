"""Refresh native Word TOC result pages from a rendered manuscript's bookmarks."""

import argparse
import re
from html import unescape
from pathlib import Path
from zipfile import ZipFile

import pymupdf

_PARAGRAPH = re.compile(r"<w:p(?=[ >])[^>]*>.*?</w:p>", re.DOTALL)
_TOC_STYLE = re.compile(r'<w:pStyle w:val="TOC[12]"\s*/>')
_TEXT = re.compile(r"<w:t(?:\s[^>]*)?>(.*?)</w:t>", re.DOTALL)


def align_contents(docx: Path, pdf: Path, output: Path) -> int:
    """Copy an editable DOCX and refresh its cached TOC pages for the PDF layout."""
    with pymupdf.open(pdf) as rendered:
        bookmarks = {title: page for _, title, page in rendered.get_toc()}
    processed = 0

    def refresh(paragraph: re.Match[str]) -> str:
        nonlocal processed
        xml = paragraph.group()
        if not _TOC_STYLE.search(xml):
            return xml
        runs = list(_TEXT.finditer(xml))
        if not runs or not runs[-1].group(1).isdigit():
            return xml
        heading = "".join(unescape(run.group(1)) for run in runs[:-1]).strip()
        page = bookmarks[heading]
        start, end = runs[-1].span(1)
        processed += 1
        return f"{xml[:start]}{page}{xml[end:]}"

    with ZipFile(docx) as source:
        contents = source.read("word/document.xml").decode("utf-8")
        revised = _PARAGRAPH.sub(refresh, contents).encode("utf-8")
        if not processed:
            raise ValueError("No native Word contents page fields matched the PDF.")
        with ZipFile(output, "x") as destination:
            for file in source.infolist():
                data = revised if file.filename == "word/document.xml" else source.read(file)
                destination.writestr(file, data)
    return processed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("docx", type=Path)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(f"Refreshed {align_contents(args.docx, args.pdf, args.output)} native TOC pages.")
