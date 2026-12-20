"""Extract web articles and citation metadata into Markdown and JSON.

Run python extract_web_sources.py with Python 3.9 or later.
Saved HTML files in data/html take priority over live downloads.
"""

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "data" / "web"
LOCAL = ROOT / "data" / "html"
SOURCES = {
    "wikipedia": "https://en.wikipedia.org/wiki/And_Then_There_Were_None",
    "official": "https://www.agathachristie.com/stories/and-then-there-were-none",
    "fandom": "https://agathachristie.fandom.com/wiki/And_Then_There_Were_None",
}


def read_html(key, url):
    local = LOCAL / (key + ".html")
    if local.is_file():
        return local.read_bytes(), "local_html"
    req = Request(
        url,
        headers={
            "User-Agent": "ChristieStudentRAG/1.0 (educational project; Python urllib)",
            "Accept": "text/html,application/xhtml+xml",
        },
    )
    with urlopen(req, timeout=25) as response:
        if "html" not in response.headers.get_content_type():
            raise ValueError("Expected an HTML response.")
        return response.read(), "web"


def clean(tag):
    return " ".join(tag.get_text(" ", strip=True).split())


def extract(raw, key, url):
    soup = BeautifulSoup(raw, "html.parser")
    title = clean(soup.title) if soup.title else ""
    if re.search(
        r"just a moment|access denied|captcha|security check|attention required",
        title,
        re.I,
    ):
        raise ValueError("Access is restricted or the site requires verification.")
    for t in soup.select(
        "script,style,nav,footer,aside,form,iframe,noscript,table,sup.reference,"
        ".mw-editsection,.reflist,.navbox,.toc,.advertisement,.portable-infobox,"
        ".printfooter,.catlinks,.mw-references-wrap,.wds-global-navigation"
    ):
        t.decompose()
    if key == "official":
        body = soup.find("main") or soup.body or soup
    else:
        body = (
            soup.select_one(".mw-parser-output")
            or soup.select_one("#mw-content-text")
            or soup.select_one("body.mw-parser-output")
        )
        if not body:
            raise ValueError("Could not locate the wiki article.")
    if "and then there were none" not in (title + " " + clean(body)).lower():
        raise ValueError("Novel title missing. Check the source HTML.")
    sections, seen = [], set()
    heading, anchor = "Introduction", ""
    for t in body.select("h2,h3,h4,p,li"):
        s = clean(t)
        if t.name.startswith("h"):
            if s.lower() in {
                "references",
                "external links",
                "notes",
                "see also",
                "footnotes",
                "further reading",
                "bibliography",
                "related stories",
                "related products",
            }:
                break
            h = t if t.get("id") else t.select_one("[id]")
            heading, anchor = s, h["id"] if h else ""
            continue
        if t.name == "li" and (key == "official" or t.find(["p", "li"])):
            continue
        if (
            len(s) < 20
            or s in seen
            or re.search(
                r"accept cookies|sign up for|subscribe to|privacy policy", s, re.I
            )
        ):
            continue
        seen.add(s)
        link = url + ("#" + quote(anchor) if anchor else "")
        if not sections or sections[-1]["heading"] != heading:
            sections.append({"heading": heading, "url": link, "paragraphs": []})
        sections[-1]["paragraphs"].append(s)
    if sum(map(len, seen)) < 350:
        raise ValueError("Too little article text. Check the source page.")
    return title or "And Then There Were None", sections


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    LOCAL.mkdir(parents=True, exist_ok=True)
    failures = []
    for key, url in SOURCES.items():
        try:
            raw, mode = read_html(key, url)
            title, sections = extract(raw, key, url)
            data = dict(
                source_id=key,
                title=title,
                url=url,
                mode=mode,
                processed_at=datetime.now(timezone.utc).isoformat(),
                sections=sections,
            )
            lines = ["# " + title, "", "Source: " + url, ""]
            for section in sections:
                lines.extend(
                    ["## " + section["heading"], "", *section["paragraphs"], ""]
                )
            for ext, content in [
                (".md", "\n\n".join(x for x in lines if x) + "\n"),
                (".json", json.dumps(data, ensure_ascii=False, indent=2)),
            ]:
                path = OUT / (key + ext)
                tmp = path.with_suffix(ext + ".tmp")
                tmp.write_text(content, encoding="utf-8")
                tmp.replace(path)
            print(f"[OK] {key} ({mode}) | Sections: {len(sections)}")
        except Exception as exc:
            failures.append(key)
            print(
                f"[ERROR] {key} | {exc}\n  Open {url}\n  Save the page as data/html/{key}.html and run the script again."
            )
    print(f"Processed {len(SOURCES) - len(failures)}/{len(SOURCES)} sources | {OUT}")
    if failures:
        print(
            "Files from previous runs may still exist for failed sources. Check their dates before indexing."
        )
        raise SystemExit(1)


if __name__ == "__main__":
    main()
