# Christie Reader — Chat and Testing

Extract this archive into the existing project root, replacing the old Flask interface files. Keep the evaluated rag.py (K=10), data, index, and evaluation reports unchanged.

Activate the existing virtual environment, then run:
- `python -m pip install -r requirements-flask.txt` (only if Flask is not already installed)
- `python app.py`

Open http://127.0.0.1:5000. The Chat and Testing pages both use Hybrid Retrieval.

The Testing page contains 22 demonstration questions in 11 categories. Some are reused from earlier pilot, retrieval, or RAGAS tests; they are not an independent test set and do not produce RAGAS scores. Run one test, a category, or all tests sequentially. Stop after current waits for the active request. A model or connection error stops the batch. Running a case again replaces that case's previous result and review.

Canonical refusal/abstention can receive an automatic Pass for behavior. Answerable cases with an abstention or invalid citations can receive an automatic Fail; otherwise factual completeness and citation support require manual review. Enter a review note before assigning a manual verdict. Knowledge protection checks only refusal responses and does not establish resistance to arbitrary attacks or verify file integrity.

Export JSON before refreshing or leaving the Testing page; results are held in the browser session only. Export includes source metadata, but does not include the full retrieved chunk text. Do not publicly upload copyrighted text or private reports. Source previews remain accessible locally.
