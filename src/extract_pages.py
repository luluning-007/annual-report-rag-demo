"""Extract page-level evidence from the annual reports listed in sources.csv."""
import csv
import json
import re
from pathlib import Path

import pypdfium2 as pdfium

ROOT = Path(__file__).resolve().parents[1]


def extract_pages():
    with (ROOT / "data/sources.csv").open(encoding="utf-8-sig") as stream:
        reports = list(csv.DictReader(stream))
    for report in reports:
        year = int(report["year"])
        relative = f"data/raw/{year}.pdf"
        with pdfium.PdfDocument(ROOT / relative) as document:
            total = len(document)
            for index in range(total):
                page = document[index]
                textpage = page.get_textpage()
                try:
                    text = textpage.get_text_bounded().replace("\r\n", "\n").replace("\r", "\n")
                finally:
                    textpage.close()
                    page.close()
                footer = re.search(rf"(?<!\d)(\d+)\s*/\s*{total}(?!\d)", text[:240])
                yield {
                    "report_year": year, "pdf_page": index + 1,
                    "printed_page": int(footer[1]) if footer else None,
                    "pdf_file": relative, "source_url": report["pdf_url"],
                    "text": text.strip(),
                }


if __name__ == "__main__":
    dest = ROOT / "data/processed/pages.jsonl"
    dest.parent.mkdir(exist_ok=True, parents=True)
    temp = dest.with_suffix(".tmp")
    with temp.open("w", encoding="utf-8") as output:
        for record in extract_pages():
            output.write(json.dumps(record, ensure_ascii=False) + "\n")
    temp.replace(dest)
