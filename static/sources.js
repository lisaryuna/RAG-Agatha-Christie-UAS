"use strict";
const $ = (id) => document.getElementById(id);
const dialog = $("source-dialog");
const pagePreview = $("page-preview");
let activePage = null;
function openSource(source) {
  $("dialog-heading").textContent = "[" + source.number + "] " + source.source;
  $("dialog-location").textContent = source.section + (source.page ? " · PDF page " + source.page : "");
  $("dialog-text").textContent = source.text;
  const link = $("original-link");
  link.hidden = !source.url;
  if (source.url) link.href = source.url;
  else link.removeAttribute("href");
  activePage = source.page || null;
  pagePreview.hidden = !activePage;
  pagePreview.open = false;
  $("page-image").removeAttribute("src");
  dialog.showModal();
}

pagePreview.addEventListener("toggle", () => {
  if (pagePreview.open && activePage && !$("page-image").hasAttribute("src")) {
    $("page-image").src = "/api/source/page/" + encodeURIComponent(activePage);
  }
});
$("close-dialog").addEventListener("click", () => dialog.close());
dialog.addEventListener("click", (event) => {
  if (event.target === dialog) {
    const rect = dialog.getBoundingClientRect();
    if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) dialog.close();
  }
});

