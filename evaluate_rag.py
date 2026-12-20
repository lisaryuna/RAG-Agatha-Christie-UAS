"""Run both retrieval modes sequentially, saving every completed metric."""

import httpx
import os

os.environ["RAGAS_DO_NOT_TRACK"] = "true"
import asyncio, argparse, hashlib, json, math, re
from rag import ROOT, Engine, embed, read, write, models, BASE, K
from langchain_core.embeddings import Embeddings
from langchain_openai import ChatOpenAI
from ragas import SingleTurnSample
from ragas.llms import LangchainLLMWrapper
from ragas.embeddings import LangchainEmbeddingsWrapper
from ragas.metrics import Faithfulness, AnswerRelevancy, ContextPrecision, ContextRecall
from ragas.run_config import RunConfig


class Nomic(Embeddings):
    def embed_query(self, text):
        return embed([text], "search_query: ")[0].tolist()

    def embed_documents(self, texts):
        return [self.embed_query(t) for t in texts]


def metrics():
    config = RunConfig(timeout=240, max_retries=1, max_workers=1)
    llm = LangchainLLMWrapper(
        ChatOpenAI(
            http_client=httpx.Client(trust_env=False),
            http_async_client=httpx.AsyncClient(trust_env=False),
            base_url=BASE,
            api_key="lm-studio",
            model=models()[0],
            temperature=0,
            max_tokens=1100,
            max_retries=0,
        ),
        run_config=config,
    )
    em = LangchainEmbeddingsWrapper(Nomic(), run_config=config)
    return [
        Faithfulness(llm=llm),
        AnswerRelevancy(llm=llm, embeddings=em, strictness=1),
        ContextPrecision(llm=llm),
        ContextRecall(llm=llm),
    ]


async def run(limit, retry):
    engine = Engine()
    questions = read(ROOT / "questions.json")
    key = hashlib.sha256(
        json.dumps(
            [
                questions,
                models(),
                engine.key,
                K,
                (ROOT / "rag.py").read_text(encoding="utf8"),
                (ROOT / "evaluate_rag.py").read_text(encoding="utf8"),
            ]
        ).encode()
    ).hexdigest()[:12]
    file = ROOT / "reports" / key / "results.json"
    judges = metrics()
    result = (
        read(file)
        if file.exists()
        else dict(
            models=models(),
            index=engine.key,
            k=K,
            total=len(questions),
            metrics=[m.name for m in judges],
            rows={},
        )
    )
    for i, (q, ref, evidence) in enumerate(questions[:limit], 1):
        for mode in ("dense", "hybrid"):
            rid = f"{i:02}-{mode}"
            if rid not in result["rows"]:
                print("Answering", rid, flush=True)
                answer, refs = engine.ask(q, mode)
                result["rows"][rid] = dict(
                    question=q,
                    reference=ref,
                    evidence=evidence,
                    answer=answer,
                    contexts=refs,
                    scores={},
                    errors={},
                )
                write(file, result)
            row = result["rows"][rid]
            sample = SingleTurnSample(
                user_input=q,
                response=re.sub(r"\[\d+\]", "", row["answer"]).strip(),
                reference=ref,
                retrieved_contexts=[r["text"] for r in row["contexts"]],
            )
            for metric in judges:
                name = metric.name
                if name in row["scores"] and (
                    not retry or row["scores"][name] is not None
                ):
                    continue
                try:
                    val = float(
                        await asyncio.wait_for(
                            metric.single_turn_ascore(sample), timeout=300
                        )
                    )
                    if not math.isfinite(val):
                        raise ValueError("Non-finite score")
                    row["scores"][name] = val
                    row["errors"].pop(name, None)
                except Exception as e:
                    row["scores"][name] = None
                    row["errors"][name] = f"{type(e).__name__} {str(e)[:240]}"
                    print("Check:", row["errors"][name])
                print(rid, name, row["scores"][name], flush=True)
                write(file, result)
            write(ROOT / "reports/latest.json", dict(run=key))
    print("Results:", file)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--pilot", action="store_true")
    p.add_argument("--retry", action="store_true")
    a = p.parse_args()
    asyncio.run(run(1 if a.pilot else None, a.retry))
