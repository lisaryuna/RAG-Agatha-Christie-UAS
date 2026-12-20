"""Reference-passage retrieval diagnostics. No language-model generation."""
import re
import time
import rag

# These references are used for evaluation only, never for retrieval.
# Each case specifies one or more acceptable evidence anchors.
CASES = [
    ("Age", "How old was Emily Brent?", [
        ("novel", 6, r"sixty-five"),
        ("web", None, r"(?:emily.{0,100}\b65\b|\b65\b.{0,100}emily)")]),
    ("Age paraphrase", "What was Emily Brent's age?", [
        ("novel", 6, r"sixty-five"),
        ("web", None, r"(?:emily.{0,100}\b65\b|\b65\b.{0,100}emily)")]),
    ("Occupation", "What was Vera Claythorne's occupation?", [
        ("novel", 3, r"games mistress"),
        ("web", None, r"vera.{0,100}(?:sports|games) mistress")]),
    ("Train detail", "What was Emily Brent doing during her train journey?", [
        ("novel", 6, r"sat very upright")]),
    ("Chronology", "What happened immediately after the mysterious recording was played?", [
        ("novel", 35, r"dropped the coffee tray")]),
    ("Relationship", "What is the relationship between Mr. Rogers and Mrs. Rogers?", [
        ("novel", 91, r"rogers put his wife"),
        ("novel", 123, r"rogers killing his wife"),
        ("web", None, r"(?:thomas rogers.{0,100}husband|ethel rogers.{0,100}wife)")]),
    ("Publication", "When was And Then There Were None first published?", [
        ("web", None, r"first published.{0,100}6 november 1939")]),
    ("Newspaper", "Which newspaper was Justice Wargrave reading on the train?", [
        ("novel", 2, r"political news in the times")]),
    ("Recording title", "What was the title of the recording identified by Lombard?", [
        ("novel", 40, r"entitled swan song")]),
    ("Object description", "What shape was the white marble block in Vera's room?", [
        ("novel", 24, r"marble shaped like a bear")]),
    ("Signature", "Who signed the closing manuscript?", [
        ("novel", 235, r"signed lawrence wargrave")]),
]

METHODS = ("dense", "bm25", "hybrid_no_entity", "hybrid")

def matches(row, anchor):
    source, page, pattern = anchor
    if source == "web":
        if row["source"] not in ("official", "wikipedia", "fandom"):
            return False
    elif row["source"] != source:
        return False
    if page is not None and row.get("page") != page:
        return False
    return bool(re.search(pattern, row["text"], re.I))


def rank_details(order, gold, rows):
    ranks = [rank for rank, idx in enumerate(order, 1) if idx in gold]
    return {
        "first_reference_rank": ranks[0] if ranks else None,
        "hit_at_1": bool(ranks and ranks[0] <= 1),
        "hit_at_3": bool(ranks and ranks[0] <= 3),
        "hit_at_5": bool(ranks and ranks[0] <= 5),
        "hit_at_10": bool(ranks and ranks[0] <= 10),
        "hit_at_30": bool(ranks and ranks[0] <= 30),
        "top_10": [rows[i] for i in order[:10]],
    }


def run():
    engine = rag.Engine()
    print("Loading CPU reranker:", rag.RERANK_MODEL, flush=True)
    rag.get_reranker()
    output = rag.ROOT / "reports" / "reranking_diagnostics.json"
    results = {
        "index": engine.key,
        "embedding": rag.models()[1],
        "chunk_count": len(engine.rows),
        "reranker": rag.RERANK_MODEL,
        "candidate_k": rag.RERANK_DEPTH,
        "final_k": rag.K,
        "method_labels": {"dense": "Dense", "bm25": "BM25", "hybrid_no_entity": "Hybrid RRF before reranking", "hybrid": "Hybrid RRF + Cross-Encoder"},
        "note": "Reference-anchor hit rates, not RAGAS scores or exhaustive relevance judgments. Timings include retrieval and reranking but not initial model loading.",
        "cases": [],
    }
    for n, (name, question, anchors) in enumerate(CASES, 1):
        start = time.monotonic()
        gold = {i for i, row in enumerate(engine.rows)
                if any(matches(row, anchor) for anchor in anchors)}
        rankings = engine.search_rankings(question)
        row = {
            "name": name, "question": question, "reference_available": bool(gold),
            "reference_passages": [engine.rows[i] for i in sorted(gold)],
            "methods": {m: rank_details(rankings[m], gold, engine.rows) for m in METHODS},
            "seconds": round(time.monotonic() - start, 3),
        }
        results["cases"].append(row)
        rag.write(output, results)
        ranks = " | ".join(f"{m}: {row['methods'][m]['first_reference_rank']}" for m in METHODS)
        print(f"[{n}/{len(CASES)}] {name} | {ranks}", flush=True)

    valid = [c for c in results["cases"] if c["reference_available"]]
    results["summary"] = {
        m: {
            "reference_cases": len(valid),
            **{f"hit_rate_at_{k}": round(sum(c["methods"][m][f"hit_at_{k}"] for c in valid) / len(valid), 4)
               if valid else None for k in (1, 3, 5, 10, 30)},
            "mrr": round(sum(1 / c["methods"][m]["first_reference_rank"]
                             if c["methods"][m]["first_reference_rank"] else 0
                             for c in valid) / len(valid), 4) if valid else None,
        } for m in METHODS
    }
    rag.write(output, results)
    print("\nReference cases:", len(valid), "/", len(CASES))
    for m, s in results["summary"].items():
        print(results["method_labels"][m], "| Hit@3:", s["hit_rate_at_3"], "| Hit@5:", s["hit_rate_at_5"], "| MRR:", s["mrr"])
    print("\nReport:", output)


if __name__ == "__main__":
    run()
