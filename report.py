"""Create a PDF report and CSV comparison from saved evaluation results."""

import csv, statistics
from xml.sax.saxutils import escape
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph
from reportlab.lib.styles import ParagraphStyle
from rag import ROOT, read


def report():
    folder = ROOT / "reports" / read(ROOT / "reports/latest.json")["run"]
    data = read(folder / "results.json")
    rows = data["rows"]
    names = data["metrics"]
    pairs = [
        i
        for i in range(1, data["total"] + 1)
        if all(f"{i:02}-{m}" in rows for m in ["dense", "hybrid"])
    ]
    if not pairs:
        raise SystemExit("No paired questions yet.")
    index = ROOT / "index" / data["index"]
    chunks = read(index / "chunks.json")
    graph = read(index / "graph.json")
    with (folder / "scores.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["id", "question", "answer", "reference", *names, "errors"])
        for k, r in rows.items():
            w.writerow(
                [
                    k,
                    r["question"],
                    r["answer"],
                    r["reference"],
                    *[r["scores"].get(n) for n in names],
                    r["errors"],
                ]
            )
    c = Canvas(str(folder / "report.pdf"), pagesize=A4)
    c.setTitle("Retrieval evaluation | And Then There Were None")

    def text(y, s, size=12, bold=False):
        c.setFont("Times-Bold" if bold else "Times-Roman", size)
        c.drawString(60, y, s)

    def para(y, s):
        p = Paragraph(
            escape(s),
            ParagraphStyle("p", fontName="Times-Roman", fontSize=12, leading=17),
        )
        h = p.wrap(475, 800)[1]
        p.drawOn(c, 60, y - h)
        return y - h - 10

    text(780, "And Then There Were None", 21, True)
    text(753, "Noor Khalisa   |   2410817220012", 12)
    text(717, "Retrieval design", 15, True)
    y = para(
        702,
        "Sources: "
        + ", ".join(sorted(set(x["source"] for x in chunks)))
        + ". PDF pages and web sections are split into passages of up to 800 characters with up to 100 characters of overlap.",
    )
    for y0, title, detail in [
        (
            628,
            "1   Index",
            f"{len(chunks)} passages, normalized vectors, BM25 and {sum(map(len, graph.values()))} entity links",
        ),
        (
            573,
            "2   Retrieve",
            "Dense cosine search alone or combined with BM25 and entity links",
        ),
        (
            518,
            "3   Generate",
            "Top 3 passages and question sent to the local model with source IDs",
        ),
        (
            463,
            "4   Evaluate",
            "Same questions and reference answers for both retrieval methods",
        ),
    ]:
        c.rect(60, y0, 475, 42)
        text(y0 + 25, title, 12, True)
        text(y0 + 9, detail, 11)
        if y0 > 463:
            c.line(298, y0, 298, y0 - 13)
    y = para(
        447,
        "The hybrid method links names to passages through a hand-written alias list. Matching passages are ranked by entity count and cosine similarity. Reciprocal rank fusion sums 1 / (60 + rank) across up to 30 candidates per list. This is a lightweight graph adaptation.",
    )
    y = para(
        y,
        "Models: "
        + " and ".join(data["models"])
        + ". The generator also judges the answers, which may introduce bias. RAGAS 0.2.15 uses one generated question for answer relevancy. Missing scores are excluded in pairs.",
    )
    text(
        y - 9,
        f"Paired questions: {len(pairs)} of {data['total']}"
        + ("   (partial run)" if len(pairs) < data["total"] else ""),
        13,
        True,
    )
    y -= 36
    for x, h in zip(
        [60, 245, 320, 396, 474], ["Metric", "Dense", "Hybrid", "Change", "Valid"]
    ):
        c.drawString(x, y, h)
    for name in names:
        values = [
            [rows[f"{i:02}-{m}"]["scores"].get(name) for m in ("dense", "hybrid")]
            for i in pairs
        ]
        valid = [v for v in values if None not in v]
        a, b = [statistics.mean(v) for v in zip(*valid)] if valid else (0, 0)
        vals = [f"{a:.4f}", f"{b:.4f}", f"{b - a:+.4f}"] if valid else ["N/A"] * 3
        y -= 19
        for x, h in zip(
            [60, 245, 320, 396, 474],
            [name.replace("_", " ").title(), *vals, f"{len(valid)}/{len(pairs)}"],
        ):
            c.drawString(x, y, h)
        print(name, *vals, "valid", len(valid), "/", len(pairs))
    c.showPage()
    text(780, "References and review", 19, True)
    y = 740
    for title, url in [
        (
            "Lewis et al. (2020). Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks.",
            "https://arxiv.org/abs/2005.11401",
        ),
        (
            "Cormack et al. (2009). Reciprocal Rank Fusion outperforms Condorcet and individual Rank Learning Methods.",
            "https://doi.org/10.1145/1571941.1572114",
        ),
        (
            "Edge et al. (2024). From Local to Global: A Graph RAG Approach to Query-Focused Summarization.",
            "https://arxiv.org/abs/2404.16130",
        ),
        (
            "Es et al. (2024). RAGAs: Automated Evaluation of Retrieval Augmented Generation.",
            "https://aclanthology.org/2024.eacl-demo.16/",
        ),
    ]:
        y = para(y, title)
        text(y, url, 11)
        c.linkURL(url, (60, y - 2, 510, y + 12))
        y -= 34
    y = para(
        y,
        "Source material: Agatha Christie, And Then There Were None, supplied PDF. Web addresses are stored in the passage metadata. The book and online editions may use different island names.",
    )
    y = para(
        y,
        "The baseline uses dense retrieval inspired by Lewis et al. The hybrid system uses the ranking rule of Cormack et al. The entity index draws on graph-based retrieval discussed by Edge et al. It does not implement community summarization. Evaluation follows the RAGAS framework of Es et al.",
    )
    for i in pairs:
        c.showPage()
        text(780, f"Question {i}", 17, True)
        a = rows[f"{i:02}-dense"]
        y = para(750, a["question"])
        y = para(y, "Reference: " + a["reference"] + " (" + a["evidence"] + ")")
        for mode in ["dense", "hybrid"]:
            r = rows[f"{i:02}-{mode}"]
            text(y - 14, mode.title(), 14, True)
            y = para(
                y - 26, r["answer"][:460] + (" ..." if len(r["answer"]) > 460 else "")
            )
            for j, s in enumerate(r["contexts"], 1):
                text(
                    y,
                    f"[{j}] {s['source']} | {s['section'][:48]} | "
                    + (f"PDF page {s['page']}" if s["page"] else "Web"),
                    11,
                )
                y -= 16
            y = para(
                y,
                "  /  ".join(
                    n.replace("_", " ")
                    + ": "
                    + (f"{r['scores'][n]:.3f}" if r["scores"].get(n) != None else "N/A")
                    for n in names
                ),
            )
    from reportlab.lib.utils import ImageReader

    notes = ROOT / "discussion.txt"
    if notes.is_file():
        c.showPage()
        text(780, "Discussion", 17, True)
        y = 748
        for line in notes.read_text(encoding="utf-8-sig").splitlines():
            for start in range(0, len(line), 450):
                if y < 250:
                    c.showPage()
                    y = 780
                y = para(y, line[start : start + 450])
    for image in sorted((ROOT / "screenshots").glob("*.png")):
        c.showPage()
        text(780, image.stem.replace("_", " ")[:65], 15, True)
        img = ImageReader(str(image))
        w, h = img.getSize()
        scale = min(475 / w, 680 / h)
        c.drawImage(img, 60, 750 - h * scale, w * scale, h * scale, mask="auto")
    c.save()
    print("Output:", folder)


if __name__ == "__main__":
    report()
