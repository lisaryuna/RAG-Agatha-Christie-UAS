"use strict";
const question = $("question");
const form = $("ask-form");
function updateCount() {
  $("char-count").textContent = question.value.length + " / 600";
}
question.addEventListener("input", updateCount);
document.querySelectorAll(".example").forEach((button) => {
  button.addEventListener("click", () => {
    question.value = button.textContent;
    updateCount();
    question.focus();
  });
});

function renderResult(data, q) {
  $("asked-question").textContent = q;
  $("result-meta").textContent = data.mode + " · " + data.elapsed.toFixed(2) + " s";
  const sources = new Map(data.sources.map(s => [s.number, s]));
  const cited = new Set();
  const answer = $("answer");
  answer.replaceChildren();
  const pattern = /\[(\d+)\]/g;
  let offset = 0;
  for (const match of data.answer.matchAll(pattern)) {
    answer.append(document.createTextNode(data.answer.slice(offset, match.index)));
    const number = Number(match[1]);
    if (sources.has(number)) {
      cited.add(number);
      const button = document.createElement("button");
      button.type = "button";
      button.className = "citation";
      button.textContent = match[0];
      button.setAttribute("aria-label", "Open citation " + number);
      button.addEventListener("click", () => openSource(sources.get(number)));
      answer.append(button);
    } else answer.append(document.createTextNode(match[0]));
    offset = match.index + match[0].length;
  }
  answer.append(document.createTextNode(data.answer.slice(offset)));
  $("source-count").textContent = cited.size + " cited / " + sources.size + " retrieved";
  $("source-note").textContent = sources.size === 0 ? "No passages retrieved." : cited.size === 0 ? "No valid citations. Retrieved passages are available for inspection." : "Select a citation to inspect the supporting passage.";
  const list = $("sources");
  list.replaceChildren();
  const ordered = [...data.sources].sort((a, b) => Number(cited.has(b.number)) - Number(cited.has(a.number)) || a.number - b.number);
  for (const source of ordered) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "source-card" + (cited.has(source.number) ? " cited" : "");
    const title = document.createElement("span");
    title.className = "source-title";
    title.textContent = "[" + source.number + "] " + source.source + " · " + source.section;
    const meta = document.createElement("span");
    meta.className = "source-meta";
    meta.textContent = (source.page ? "PDF page " + source.page + " · " : "") + (cited.has(source.number) ? "Cited" : "Retrieved only");
    button.append(title, meta);
    button.addEventListener("click", () => openSource(source));
    list.append(button);
  }
  $("result").hidden = false;
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const q = question.value.trim();
  if (!q || $("submit").disabled) return;
  const mode = "hybrid";
  const status = $("status");
  status.className = "status";
  status.textContent = "Retrieving passages and generating an answer… This may take a minute.";
  status.hidden = false;
  $("submit").disabled = true;
  $("result").hidden = true;
  try {
    const response = await fetch("/api/ask", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({question: q, mode})});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Request failed.");
    renderResult(data, q);
    status.hidden = true;
  } catch (error) {
    status.className = "status error";
    status.textContent = error.message || "Unable to contact the local server.";
  } finally {
    $("submit").disabled = false;
  }
});
