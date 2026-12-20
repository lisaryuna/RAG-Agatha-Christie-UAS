"""Extract the novel into page-aware JSON and readable Markdown."""

import json
import re
from pathlib import Path

import fitz

ROOT = Path(__file__).resolve().parent
PDF = ROOT / "data" / "pdf" / "and-then-there-were-none.pdf"
OUT = ROOT / "data" / "novel"
TITLE = "And Then There Were None"
HEADINGS = re.compile(
    r"^(Chapter [0-9]+|Epilogue|A MANUSCRIPT DOCUMENT SENT TO SCOTLAND YARD.*)$",
    re.M | re.I,
)


def extract():
    if not PDF.is_file():
        raise SystemExit(f"Missing PDF: {PDF}")
    source = PDF.relative_to(ROOT).as_posix()
    records, empty_pages = [], []
    section = "Title page"
    with fitz.open(PDF) as document:
        total = len(document)
        for page_number, page in enumerate(document, 1):
            lines = [" ".join(line.split()) for line in page.get_text().splitlines()]
            text = "\n".join(line for line in lines if line)
            if not text:
                empty_pages.append(page_number)
                continue
            # Keep both sections when a heading occurs midway through a page.
            for index, part in enumerate(HEADINGS.split(text)):
                if index % 2:
                    section = (
                        "Closing manuscript"
                        if part.upper().startswith("A MANUSCRIPT")
                        else part
                    )
                    if section != "Closing manuscript":
                        continue
                if not part.strip():
                    continue
                if (
                    records
                    and records[-1]["page"] == page_number
                    and records[-1]["section"] == section
                ):
                    records[-1]["text"] += "\n" + part.strip()
                    continue
                records.append(
                    {
                        "id": f"novel-{page_number:03d}-{index}",
                        "page": page_number,
                        "section": section,
                        "url": f"{source}#page={page_number}",
                        "text": part.strip(),
                    }
                )
    if not records:
        raise SystemExit("No readable text found. Check the PDF or use OCR.")
    return dict(
        source_id="novel",
        title=TITLE,
        author="Agatha Christie",
        file=source,
        page_count=total,
        empty_pages=empty_pages,
        records=records,
    )


def main():
    data = extract()
    OUT.mkdir(parents=True, exist_ok=True)
    md = [f"# {TITLE}"]
    chapters = set()
    for record in data["records"]:
        section, page = record["section"], record["page"]
        if section.startswith("Chapter "):
            chapters.add(section)
        md.extend(
            [
                f"## {section} · [PDF page {page}](../pdf/{PDF.name}#page={page})",
                record["text"],
            ]
        )
    for extension, content in [
        ("json", json.dumps(data, ensure_ascii=False, indent=2)),
        ("md", "\n\n".join(md)),
    ]:
        path = OUT / f"novel.{extension}"
        path.write_text(content + "\n", encoding="utf-8")
        print(f"[OK] {path.relative_to(ROOT).as_posix()}")
    print(f"PDF pages: {data['page_count']} | Chapters: {len(chapters)}")
    print("Pages without text:", ", ".join(map(str, data["empty_pages"])) or "None")
    if len(chapters) != 16:
        print("[WARNING] Check chapter headings before indexing.")


if __name__ == "__main__":
    main()
