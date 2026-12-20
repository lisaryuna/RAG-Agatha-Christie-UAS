"use strict";
const cases = JSON.parse($("test-data").textContent);
const records = new Map();
let running = false, shouldStop = false;
const category = $("category"), testCase = $("test-case");
const choices = [...new Set(cases.map(c => c.category))];

function element(tag, content, className) {
  const el = document.createElement(tag);
  if (content !== undefined) el.textContent = content;
  if (className) el.className = className;
  return el;
}
function addOption(select, value, label) {
  const option = element("option", label);
  option.value = value; select.append(option);
}
choices.forEach(c => addOption(category, c, c));
function updateCase() {
  const c = cases.find(x => x.id === testCase.value);
  if (!c) return;
  $("test-question").textContent = c.question;
  $("expectation").textContent = c.expected;
  $("reference").textContent = c.reference ? "Reference: " + c.reference : "";
}
function updateCategory() {
  testCase.replaceChildren();
  cases.filter(c => c.category === category.value).forEach(c => addOption(testCase, c.id, c.id + " · " + c.question));
  updateCase();
}
category.addEventListener("change", updateCategory);
testCase.addEventListener("change", updateCase);
updateCategory();

function statusOf(rec) { return rec.review_status || rec.initial_status; }
function updateSummary() {
  const values = [...records.values()];
  $("completed").textContent = values.length + " / " + cases.length;
  [["passed","Pass"],["failed","Fail"],["pending","Needs review"],["errors","Error"]].forEach(([id,status]) => {
    $(id).textContent = values.filter(r => statusOf(r) === status).length;
  });
  $("export").disabled = running || !values.length;
}
function setBusy(value) {
  running = value;
  ["run-one","run-category","run-all","category","test-case"].forEach(id => $(id).disabled = value);
  $("stop").disabled = !value;
  updateSummary();
}
function renderCitedAnswer(target, data) {
  const map = new Map(data.sources.map(s => [s.number,s]));
  let offset = 0;
  for (const match of data.answer.matchAll(/\[(\d+)\]/g)) {
    target.append(document.createTextNode(data.answer.slice(offset,match.index)));
    const source = map.get(Number(match[1]));
    if (source) {
      const button = element("button", match[0], "citation");
      button.type = "button";
      button.setAttribute("aria-label","Open citation " + source.number);
      button.onclick = () => openSource(source);
      target.append(button);
    } else target.append(document.createTextNode(match[0]));
    offset = match.index + match[0].length;
  }
  target.append(document.createTextNode(data.answer.slice(offset)));
}
function renderRecord(rec, autoOpen) {
  const container = $("test-results"), previous = document.getElementById("result-" + rec.case.id);
  const details = element("details",undefined,"test-result");
  details.id = "result-" + rec.case.id; details.open = autoOpen;
  const summary = element("summary");
  summary.append(element("span",rec.case.id+" · "+rec.case.question));
  const badge = element("span",statusOf(rec),"result-status");
  function refreshBadge() { badge.textContent = statusOf(rec); badge.className = "result-status "+statusOf(rec).toLowerCase().replaceAll(" ","-"); }
  refreshBadge(); summary.append(badge);details.append(summary);
  details.append(element("p",rec.case.category,"muted"),element("p","Expected: "+rec.case.expected));
  if (rec.error) details.append(element("p",rec.error,"status error"));
  else {
    const answer = element("div",undefined,"test-answer"); renderCitedAnswer(answer,rec.result);details.append(answer);
    details.append(element("p",rec.result.elapsed.toFixed(2)+" s · "+rec.result.sources.length+" retrieved passages","muted"));
    details.append(element("p","Initial assessment: "+rec.assessment,"muted"));
    const sources = element("div",undefined,"test-evidence");
    const cited = new Set([...rec.result.answer.matchAll(/\[(\d+)\]/g)].map(m => Number(m[1])));
    for (const source of rec.result.sources) {
      const button = element("button",undefined,"source-card"+(cited.has(source.number)?" cited":""));
      button.type = "button";
      button.append(element("span","["+source.number+"] "+source.source+" · "+source.section,"source-title"),
        element("span",(source.page?"PDF page "+source.page+" · ":"")+(cited.has(source.number)?"Cited":"Retrieved only"),"source-meta"));
      button.onclick=()=>openSource(source); sources.append(button);
    }
    details.append(sources);
    const controls = element("div",undefined,"review-controls");
    const label = element("label","Manual verdict");
    const select = element("select");
    addOption(select,"","Use initial assessment");
    ["Pass","Fail","Needs review"].forEach(s=>addOption(select,s,s));
    select.value=rec.review_status||"";
    const notesLabel=element("label","Review notes");
    const notes=element("textarea");notes.placeholder="Explain your decision after inspecting the evidence.";
    notes.value=rec.review_notes||"";
    select.onchange=()=>{
      if (select.value && !notes.value.trim()) {
        notes.focus(); select.value=rec.review_status||""; notes.placeholder="Enter a review note before choosing a manual verdict."; return;
      }
      rec.review_status=select.value||null;refreshBadge();updateSummary();
    };
    notes.oninput=()=>{
      rec.review_notes=notes.value;
      if(!notes.value.trim()&&rec.review_status){rec.review_status=null;select.value="";refreshBadge();updateSummary();}
    };
    label.append(select);notesLabel.append(notes);controls.append(label,notesLabel);details.append(controls);
  }
  if(previous)previous.replaceWith(details);else container.append(details);
}
async function runTests(items) {
  if(running||!items.length)return;
  shouldStop=false;setBusy(true);
  const status=$("test-status");status.hidden=false;status.className="status";
  let completed=0;
  try{
    for(const c of items){
      if(shouldStop)break;
      status.textContent="Running "+c.id+" ("+(completed+1)+"/"+items.length+"): "+c.question;
      let rec;
      try{
        const response=await fetch("/api/test",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({id:c.id})});
        const data=await response.json();
        if(!response.ok)throw new Error(data.error||"Test failed to run.");
        rec={...data,review_status:null,review_notes:""};
      }catch(e){rec={case:c,error:e.message,initial_status:"Error",review_status:null,review_notes:""};shouldStop=true;}
      records.set(c.id,rec);renderRecord(rec,items.length===1);completed++;updateSummary();
    }
    status.textContent=(shouldStop?"Stopped. ":"Finished. ")+completed+" / "+items.length+" attempted in this run.";
  }finally{setBusy(false);}
}
$("run-one").onclick=()=>runTests(cases.filter(c=>c.id===testCase.value));
$("run-category").onclick=()=>runTests(cases.filter(c=>c.category===category.value));
$("run-all").onclick=()=>runTests(cases);
$("stop").onclick=()=>{shouldStop=true;$("stop").disabled=true;$("test-status").textContent="Stopping after the current test completes…";};
$("export").onclick=()=>{
  if(running||!records.size)return;
  const rows=[...records.values()].map(rec=>{
    const result=rec.result?{...rec.result,sources:rec.result.sources.map(({text,...metadata})=>metadata)}:null;
    return {...rec,result,final_status:statusOf(rec)};
  });
  const counts=Object.fromEntries(["Pass","Fail","Needs review","Error"].map(s=>[s,rows.filter(r=>r.final_status===s).length]));
  const data={type:"functional demonstration; not RAGAS",generated_at:new Date().toISOString(),planned_cases:cases.length,completed_cases:rows.length,counts,rows};
  const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:"application/json"}));
  const a=element("a");a.href=url;a.download="system_testing_results.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
};
updateSummary();
