"use strict";
// Reuse the original source viewer and the $ helper in sources.js.
(() => {
  const input = $("question");
  const form = $("composer");
  const mobile = matchMedia("(max-width: 800px)");
  const currentKey = "christie.reader.selected.v1";
  const chats = new Map();
  const drafts = new Map();
  let selected = "";
  let db;
  let loading = true;
  let pending = null;

  function el(tag, cls, value) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (value != null) node.textContent = value;
    return node;
  }
  function icon(id) {
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    const use = document.createElementNS(ns, "use");
    use.setAttribute("href", "#" + id);
    svg.append(use);
    svg.setAttribute("aria-hidden", "true");
    return svg;
  }
  function action(label, cls, fn) {
    const button = el("button", cls, label);
    button.type = "button";
    button.addEventListener("click", fn);
    return button;
  }
  function notice(text) {
    $("notice").textContent = text;
    $("notice").hidden = false;
  }
  function remember() {
    try { localStorage.setItem(currentKey, selected); } catch { /* optional */ }
  }
  function store(op, value) {
    if (!db) return Promise.reject(new Error("Storage unavailable"));
    return new Promise((resolve, reject) => {
      const tx = db.transaction("chats", op === "getAll" ? "readonly" : "readwrite");
      const table = tx.objectStore("chats");
      const request = op === "getAll" ? table.getAll() : table.put(value);
      tx.oncomplete = () => resolve(request.result);
      tx.onabort = () => reject(tx.error);
    });
  }
  async function init() {
    $("new").disabled = $("quick").disabled = true;
    try {
      db = await new Promise((resolve, reject) => {
        const req = indexedDB.open("christie-reader", 1);
        req.onupgradeneeded = () => req.result.createObjectStore("chats", {keyPath: "id"});
        req.onsuccess = () => resolve(req.result);
        req.onerror = () => reject(req.error);
      });
      const saved = await store("getAll");
      for (const chat of saved) chats.set(chat.id, chat);
      let last;
      try { last = localStorage.getItem(currentKey); } catch {}
      selected = last == null ? recent()[0]?.id || "" : chats.has(last) ? last : "";
    } catch {
      db = null;
      $("privacy").textContent = "Session only";
      notice("Local storage unavailable. Your new chats will disappear on refresh.");
    }
    loading = false;
    $("new").disabled = $("quick").disabled = false;
    render();
  }
  function recent() {
    return [...chats.values()].sort((a,b) => b.time - a.time);
  }
  function rail(open) {
    document.body.classList.toggle("closed", !open);
    $("shade").hidden = !(open && mobile.matches);
    document.querySelector("main").inert = open && mobile.matches;
  }
  $("show").onclick = () => { rail(true); $("hide").focus(); };
  $("hide").onclick = $("shade").onclick = () => { rail(false); $("show").focus(); };
  document.addEventListener("keydown", e => {
    if (e.key === "Escape" && !$("shade").hidden) $("hide").click();
  });
  mobile.addEventListener("change", () => rail(!mobile.matches));
  rail(!mobile.matches);

  function choose(id) {
    drafts.set(selected, input.value);
    selected = id;
    input.value = drafts.get(id) || "";
    if (mobile.matches) rail(false);
    remember();
    render();
  }
  $("new").onclick = $("quick").onclick = () => {
    if (!selected) input.value = "";
    choose("");
    input.focus();
  };
  function sidebar() {
    const panel = $("threads");
    panel.replaceChildren();
    if (!chats.size) panel.append(el("p", "", "No conversations yet."));
    for (const chat of recent()) {
      const title = chat.turns[0].question;
      const row = el("div", "thread" + (chat.id === selected ? " active" : ""));
      const open = action(title, "title", () => choose(chat.id));
      open.title = title;
      if (selected === chat.id) open.setAttribute("aria-current", "true");
      row.append(open);
      panel.append(row);
    }
  }

  function inspect(source) {
    // Only allow the same external destinations as the Flask endpoint.
    let url = null;
    try {
      const link = new URL(source.url);
      if (link.protocol === "https:" && !link.username && !link.password &&
          ["www.agathachristie.com", "en.wikipedia.org", "agathachristie.fandom.com"].includes(link.hostname))
        url = link.href;
    } catch {}
    openSource({...source, url});
  }
  function answer(article, data) {
    // Each turn has its own numbering, including after a reload.
    const sources = new Map(data.sources.map(s => [s.number, s]));
    const cited = new Set();
    const content = el("div", "answer-text");
    let cursor = 0;
    for (const hit of data.answer.matchAll(/\[(\d+)\]/g)) {
      content.append(data.answer.slice(cursor, hit.index));
      const n = Number(hit[1]);
      const source = sources.get(n);
      if (source) {
        cited.add(n);
        const button = action(hit[0], "citation", () => inspect(source));
        button.setAttribute("aria-label", "Open citation " + n);
        content.append(button);
      } else content.append(hit[0]);
      cursor = hit.index + hit[0].length;
    }
    content.append(data.answer.slice(cursor));
    article.append(content);
    if (!sources.size) return;
    const details = el("details");
    details.append(el("summary", "", "Sources · " + cited.size + " cited / " + sources.size + " retrieved"));
    const sorted = [...sources.values()].sort((a,b) => Number(cited.has(b.number)) - Number(cited.has(a.number)));
    for (const s of sorted) {
      const used = cited.has(s.number);
      const item = action("", "source-card" + (used ? " cited" : ""), () => inspect(s));
      item.append(el("span", "source-title", "[" + s.number + "] " + s.source + " · " + s.section),
        el("span", "source-meta", (s.page ? "PDF page " + s.page + " · " : "") + (used ? "Cited" : "Retrieved only")));
      details.append(item);
    }
    article.append(details);
  }
  function render() {
    sidebar();
    const chat = chats.get(selected);
    $("welcome").hidden = !!chat;
    const log = $("messages");
    log.replaceChildren();
    for (const turn of chat?.turns || []) {
      const article = el("article");
      const name = el("div", "reply-name");
      name.append(icon("book"), "Christie Reader");
      article.append(el("p", "ask", turn.question), name);
      if (turn.result) {
        if (Number.isFinite(turn.result.elapsed)) name.append(el("small", "", turn.result.elapsed.toFixed(2) + " s"));
        answer(article, turn.result);
      } else if (pending?.turn === turn) {
        article.append(el("div", "muted", "Searching sources and preparing your answer…"));
      } else {
        article.append(el("div", "failure", turn.error || "The previous request was interrupted."));
        const retry = action("Retry", "retry", () => ask(chat, turn));
        retry.disabled = !!pending;
        article.append(retry);
      }
      log.append(article);
    }
    resize();
    $("scroll").scrollTop = $("scroll").scrollHeight;
  }
  function resize() {
    input.style.height = "auto";
    input.style.height = input.scrollHeight + "px";
    $("count").textContent = input.value ? input.value.length + " / 600" : "";
    $("send").disabled = loading || !!pending || !input.value.trim();
    input.placeholder = pending ? "Waiting for an answer…" : "Ask a question in English…";
  }
  input.oninput = resize;
  input.onkeydown = e => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      form.requestSubmit();
    }
  };
  for (const button of document.querySelectorAll("#prompts button")) {
    button.onclick = () => { input.value = button.textContent; resize(); input.focus(); };
  }
  function save(chat) {
    if (db) store("put", chat).catch(() => notice("This chat could not be saved. Check browser storage before refreshing."));
  }
  async function ask(chat, turn) {
    if (pending) return;
    pending = {chat, turn};
    chat.time = Date.now();
    delete turn.error;
    save(chat);
    render();
    try {
      const res = await fetch("/api/ask", {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({question: turn.question, mode: "hybrid"})
      });
      const data = await res.json();
      if (!res.ok) turn.error = data.error || "Request failed.";
      else if (typeof data.answer === "string" && Array.isArray(data.sources)) turn.result = data;
      else turn.error = "Unexpected server response.";
    } catch {
      turn.error = "Could not reach Christie Reader. Check the local server.";
    } finally {
      pending = null;
      save(chat);
      render();
    }
  }
  form.onsubmit = event => {
    event.preventDefault();
    const question = input.value.trim();
    if (!question || loading || pending) return;
    let chat = chats.get(selected);
    if (!chat) {
      selected = crypto.randomUUID();
      chat = {id: selected, turns: []};
      chats.set(selected, chat);
      drafts.delete("");
      remember();
    }
    input.value = "";
    drafts.delete(selected);
    const turn = {question};
    chat.turns.push(turn);
    ask(chat, turn);
    input.focus();
  };
  init();
})();
