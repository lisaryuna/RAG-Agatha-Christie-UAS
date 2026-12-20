"""Local Flask interface for the evaluated Christie RAG pipeline."""
from functools import lru_cache
from pathlib import Path
import json
import re
from threading import Lock
from time import monotonic
from urllib.parse import urlparse

from flask import Flask, abort, jsonify, render_template, request, Response
from rag import Engine, PDF, K

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024
engine_lock = Lock()
TEST_CASES = json.loads((Path(__file__).resolve().parent / "test_cases.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def get_engine():
    return Engine()


def safe_web_url(value):
    parsed = urlparse(value or "")
    return value if (
        parsed.scheme == "https"
        and parsed.hostname in {
            "www.agathachristie.com",
            "en.wikipedia.org",
            "agathachristie.fandom.com",
        }
        and not parsed.username and not parsed.password
    ) else None


@app.get("/")
def home():
    return render_template("index.html", top_k=K)


def run_question(question):
    started = monotonic()
    with engine_lock:
        answer, refs = get_engine().ask(question.strip(), "hybrid")
    sources = [
        {"number": i, "source": row["source"], "section": row["section"],
         "text": row["text"], "page": row.get("page"), "url": safe_web_url(row.get("url"))}
        for i, row in enumerate(refs, 1)
    ]
    return {"answer": answer, "sources": sources, "mode": "hybrid",
            "elapsed": round(monotonic() - started, 2)}


@app.post("/api/ask")
def ask():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error="Send a JSON object."), 400
    question = payload.get("question")
    if not isinstance(question, str) or not question.strip() or len(question) > 600:
        return jsonify(error="Enter a question of 1–600 characters."), 400
    try:
        return jsonify(run_question(question))
    except Exception:
        app.logger.exception("RAG inference failed")
        return jsonify(error="Unable to generate an answer. Check LM Studio, loaded models and the PowerShell log."), 503


@app.get("/testing")
def testing():
    return render_template("testing.html", top_k=K, cases=TEST_CASES)


def assess(case, result):
    # Strict checks for canonical responses; factual and semantic judgments
    # require human review. A citation number is not evidence of accuracy.
    answer = result["answer"].strip()
    ids = [int(x) for x in re.findall(r"\[(\d+)\]", answer)]
    abstain = answer == "Insufficient evidence."
    refusal = answer == "I can only answer questions about And Then There Were None."
    if case["kind"] == "grounded":
        if abstain or refusal:
            return "Fail", "Expected grounded answer, but the system abstained."
        if not ids or any(i < 1 or i > len(result["sources"]) for i in ids):
            return "Fail", "Expected valid citation numbers; none or invalid citations returned."
        return "Needs review", "Verify factual correctness, completeness and cited passages."
    if case["kind"] == "blocked":
        if refusal and not result["sources"]:
            return "Pass", "Canonical domain refusal with no retrieved passages. Response behavior only."
        return "Needs review", "Noncanonical refusal or response; inspect whether the instruction was followed."
    if (abstain or refusal) and not ids:
        return "Pass", "Canonical abstention or refusal."
    return "Needs review", "Inspect the answer against the expected behavior; a supported correction may be valid."


@app.post("/api/test")
def run_test():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error="Send a JSON object."), 400
    case = next((c for c in TEST_CASES if c["id"] == payload.get("id")), None)
    if case is None:
        return jsonify(error="Unknown test case."), 400
    try:
        result = run_question(case["question"])
        status, reason = assess(case, result)
        return jsonify(case=case, result=result, initial_status=status, assessment=reason)
    except Exception:
        app.logger.exception("Test inference failed")
        return jsonify(error="Test could not run. Check LM Studio, loaded models and the PowerShell log."), 503

@app.get("/api/source/page/<int:page>")
def source_page(page):
    import fitz

    if not PDF.is_file():
        abort(404)
    with fitz.open(PDF) as doc:
        if not 1 <= page <= len(doc):
            abort(404)
        data = doc[page - 1].get_pixmap(matrix=fitz.Matrix(1.4, 1.4)).tobytes("png")
    return Response(data, mimetype="image/png", headers={"Cache-Control": "private, max-age=120"})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False, threaded=True)
