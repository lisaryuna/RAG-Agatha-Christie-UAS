"""Evaluate fixed top-k cutoffs on the same retrieved ranking, without generation."""
import argparse
import hashlib
import re
import time
from pathlib import Path
import rag

# Each evidence group uses a source, PDF page (if applicable), and a short anchor.
# The anchors are evaluation labels, never input to the retrieval system.
def n(page, phrase):
    return ("novel", page, phrase)

def w(source, phrase):
    return (source, None, phrase)

def case(category, question, *groups):
    return {"category": category, "question": question, "groups": groups}

CASES = [
    case("Facts", "How much money did Isaac Morris offer Philip Lombard?", n(5, "one hundred guineas")),
    case("Facts", "What was the make of Anthony Marston’s car?", n(10, "climbed into the Dalmain")),
    case("Facts", "What false surname did William Henry Blore introduce himself with?", n(18, "Name’s Davis")),
    case("Facts", "What job did Vera say she had accepted from Mrs. Owen?", n(15, "Mrs. Owen’s secretary")),
    case("Facts", "Which employment agency arranged the Rogerses' appointment?", n(42, "Regina Agency in Plymouth")),
    case("Facts", "What typewriter brand did Blore identify from Rogers's letter?", n(43, "Coronation machine")),
    case("Facts", "What was Wargrave's explanation of the initials U.N. Owen?", n(47, "UNKNOWN")),
    case("Facts", "What occupation did Inspector Maine say Vera had previously held?", n(222, "was governess")),
    case("Facts", "In which place did Dr. Armstrong have a consulting room?", n(222, "consulting room in Harley Street")),
    case("Facts", "Which person was charged with the death of Edward Seton in the recording?", n(35, "Lawrence John Wargrave")),
    case("Details", "What was the name of the inn where several guests waited before taking the boat?", n(18, "the Seven Stars")),
    case("Details", "Which compass direction did the island's house face?", n(21, "house was there facing south")),
    case("Details", "What color were the tiles in Vera's bathroom?", n(22, "pale blue tiled bathroom")),
    case("Details", "What had Blore been writing the guests' names in?", n(10, "a little notebook")),
    case("Details", "What was Emily Brent reading in her room before dinner?", n(30, "reading her Bible")),
    case("Details", "What small needlework activity did Emily begin in the drawing room?", n(33, "a small piece of embroidery")),
    case("Details", "What color were Anthony Marston's eyes?", n(10, "intensely blue eyes")),
    case("Details", "What geographical feature hides the little bay of Sticklehaven from the island?", n(83, "cliff of red rock")),
    case("Details", "What object did Vera notice on her bedroom ceiling later in the story?", n(185, "big black hook")),
    case("Details", "What kind of container did the confession's author use to preserve his written account?", n(228, "enclosing it in a bottle")),
    case("Relationships", "Who did Wargrave believe had sent his invitation?", n(48, "Lady Constance Culmington")),
    case("Relationships", "How had Beatrice Taylor been connected to Emily Brent?", n(223, "Beatrice Taylor, was in service with her")),
    case("Relationships", "How had Arthur Richmond been connected to General Macarthur during the war?", n(223, "Arthur Richmond was serving under him in France")),
    case("Relationships", "How had Dr. Armstrong and Wargrave encountered each other before coming to the island?", n(26, "given evidence once before him")),
    case("Relationships", "Who had previously employed Thomas and Ethel Rogers according to the police inquiry?", n(222, "in service with a Miss Brady")),
    case("Chronology", "After Wargrave suggested leaving that night, what prevented an immediate departure?", n(56, "there’s no boat on the island")),
    case("Chronology", "What did the guests plan to do the following morning when Narracott arrived?", n(56, "we all left tomorrow morning")),
    case("Chronology", "What did Emily suggest that Vera do with her after breakfast?", n(83, "walk up to the summit again")),
    case("Chronology", "How had the weather changed when three people were eating breakfast later in the novel?", n(195, "The storm was a thing of the past")),
    case("Chronology", "What did Vera say she would drink after refusing a drink brought from downstairs?", n(175, "I’ll have some water")),
    case("Compound", "What payment did Morris offer Lombard, and what was the maximum duration he specified?", n(5, "one hundred guineas"), n(5, "Not longer than a week")),
    case("Compound", "What false name did Blore introduce himself by, and what place did he claim to come from?", n(18, "Name’s Davis"), n(18, "Natal, South Africa")),
    case("Compound", "Which woman did Wargrave believe invited him, and which name did Emily think her own invitation bore?", n(48, "Lady Constance Culmington"), n(44, "either Ogden or Oliver")),
    case("Compound", "What agency recruited the Rogerses, and what was the stated number of household staff?", n(42, "Regina Agency in Plymouth"), n(23, "Just me and Rogers")),
    case("Compound", "What did Narracott normally deliver, and why were Emily and Vera watching for his boat after breakfast?", n(56, "bread and the milk and the post"), n(83, "watch for the boat")),
    case("Compound", "What did the judge formerly do professionally, and how did Armstrong know him before the island?", w("wikipedia", "Wargrave (Mr Justice Wargrave) – a retired criminal judge"), n(26, "given evidence once before him")),
    case("Compound", "What did Vera say was her new job, and what did the police report about her previous occupation?", n(15, "Mrs. Owen’s secretary"), n(222, "was governess")),
    case("Compound", "Where did Lombard have to travel to board the launch, and what was the nearest railway station?", n(5, "travel to Sticklehaven"), n(5, "nearest station is Oakbridge")),
    case("Compound", "What did Emily do privately before dinner, and what activity did she begin in the drawing room?", n(30, "reading her Bible"), n(33, "a small piece of embroidery")),
    case("Compound", "What island name appears in the supplied novel and what name is used in the official story introduction?", n(2, "Indian Island"), w("official", "Soldier Island")),
    case("Publication", "Which British newspaper serialized the story in 23 parts?", w("wikipedia", "23 parts in the Daily Express")),
    case("Publication", "Which publisher issued the first formal American edition?", w("wikipedia", "published by Dodd, Mead and Company")),
    case("Publication", "Which director made the 1945 American film adaptation?", w("wikipedia", "American film by René Clair")),
    case("Publication", "In what year did Christie's original stage adaptation premiere?", w("wikipedia", "premiered in 1943")),
    case("Publication", "What anniversary did the global World's Favourite Christie vote commemorate?", w("official", "125th anniversary")),
    case("Paraphrase", "Which sum was promised to the captain for accepting the island assignment?", n(5, "one hundred guineas")),
    case("Paraphrase", "What alias did the former police inspector initially use on meeting the party?", n(18, "Name’s Davis")),
    case("Paraphrase", "Which religious text occupied Miss Brent before the evening meal?", n(30, "reading her Bible")),
    case("Paraphrase", "What employment did the inquiry establish Miss Claythorne had held before the events?", n(222, "was governess")),
    case("Paraphrase", "What business put the married servants in touch with their employers?", n(42, "Regina Agency in Plymouth")),
]
KS = (3, 5, 10)

def matches(row, group):
    source, page, anchor = group
    return (row.get("source") == source
            and (page is None or row.get("page") == page)
            and anchor.casefold() in row["text"].casefold())

def summarize(cases):
    valid = [c for c in cases if c["reference_available"]]
    def for_k(k):
        per_case = [c["cutoffs"][str(k)] for c in valid]
        if not per_case:
            return {"cases": 0}
        return {
            "cases": len(per_case),
            "any_hit_rate": round(sum(c["any_hit"] for c in per_case)/len(per_case), 4),
            "complete_hit_rate": round(sum(c["complete_hit"] for c in per_case)/len(per_case), 4),
            "mean_evidence_group_coverage": round(sum(c["group_coverage"] for c in per_case)/len(per_case), 4),
            "mrr_at_k": round(sum(c["reciprocal_rank"] for c in per_case)/len(per_case), 4),
        }
    return {str(k): for_k(k) for k in KS}

def run(fresh=False):
    engine = rag.Engine()
    # Same index, configuration, and question set are required to resume.
    fingerprint = hashlib.sha256(
        Path(__file__).read_bytes() + Path(rag.__file__).read_bytes()
        + engine.key.encode() + str(rag.models()).encode()
    ).hexdigest()[:16]
    output = rag.ROOT / "reports" / "top_k_evaluation.json"
    saved = rag.read(output) if output.exists() and not fresh else {}
    if saved.get("fingerprint") != fingerprint:
        saved = {}
    report = saved or {
        "fingerprint": fingerprint, "index": engine.key,
        "models": list(rag.models()), "reranker": rag.RERANK_MODEL,
        "candidate_k": rag.RERANK_DEPTH, "cutoffs": list(KS), "planned_cases": len(CASES),
        "note": "Manually defined reference-anchor proxy; not exhaustive relevance judgments or RAGAS. Compound cases require all listed evidence groups for complete hit. Paraphrases share facts with earlier cases and are reported separately. One ranking per question.",
        "cases": [],
    }
    print("Loading CPU reranker:", rag.RERANK_MODEL, flush=True)
    rag.get_reranker()
    for i, c in enumerate(CASES, 1):
        if any(r["id"] == i for r in report["cases"]):
            continue
        groups = [{j for j, row in enumerate(engine.rows) if matches(row, group)}
                  for group in c["groups"]]
        start = time.monotonic()
        order = engine.search_rankings(c["question"])["hybrid"]
        seconds = round(time.monotonic()-start, 3)
        record = {
            "id": i, "category": c["category"], "question": c["question"],
            "reference_available": all(groups),
            "reference_groups": [
                {"anchor": group, "passage_ids": [engine.rows[j]["id"] for j in sorted(ids)]}
                for group, ids in zip(c["groups"], groups)
            ],
            "retrieval_seconds": seconds,
            "ranked_chunk_ids": [engine.rows[j]["id"] for j in order],
            "cutoffs": {},
        }
        for k in KS:
            chosen = set(order[:k])
            found = [bool(chosen.intersection(g)) for g in groups]
            first = next((rank for rank, j in enumerate(order[:k], 1)
                          if any(j in g for g in groups)), None)
            record["cutoffs"][str(k)] = {
                "any_hit": any(found), "complete_hit": all(found),
                "group_coverage": sum(found)/len(found),
                "reciprocal_rank": 1/first if first else 0,
                "first_reference_rank": first,
            }
        report["cases"].append(record)
        report["summary_all"] = summarize(report["cases"])
        report["summary_without_paraphrases"] = summarize([r for r in report["cases"] if r["category"] != "Paraphrase"])
        report["summary_by_category"] = {name: summarize([r for r in report["cases"] if r["category"] == name])
                                         for name in sorted({r["category"] for r in report["cases"]})}
        rag.write(output, report)
        flags = " | ".join(f"K={k}: {record['cutoffs'][str(k)]['group_coverage']:.2f}" for k in KS)
        print(f"[{i}/{len(CASES)}] {c['category']} | {flags} | {seconds}s"
              + ("" if all(groups) else " | CHECK REFERENCE"), flush=True)
    print("\nTop-K results (45 primary cases, excluding paraphrases):")
    for k, v in report["summary_without_paraphrases"].items():
        print(f"K={k}: {v}")
    print("Report:", output)

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--fresh", action="store_true", help="Ignore the saved progress")
    run(p.parse_args().fresh)
