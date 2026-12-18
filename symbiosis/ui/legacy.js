"use strict";
// The 6.0 consoles generate their own markup. Translate only known UI labels,
// retaining original text so a language change never edits business data.
(() => {
  const originals = new WeakMap();
  const skip =
    "script,style,pre,code,textarea,td,[contenteditable],.log,.out,.chat-msg,.doc-body,#docs-content,#output,#studioBar,[data-text],[data-i18n]";
  function localize(node) {
    const parent = node.parentElement;
    if (!parent || parent.closest(skip)) return;
    const value = node.nodeValue;
    const previous = originals.get(node);
    const raw = previous?.shown === value ? previous.raw : value;
    const key = raw.trim().replace(/\s+/g, " ");
    if (!key) return;
    const sr = StudioLanguage.language() === "sr";
    let v = (sr ? legacySerbian : legacyEnglish)[key];
    if (sr && parent.matches(".ws-st") && /^\d+ connections?$/.test(key)) {
      const count = parseInt(key, 10);
      const few = [2, 3, 4].includes(count % 10) && ![12, 13, 14].includes(count % 100);
      v = count + (few ? " konekcije" : " konekcija");
    }
    if (parent.matches(".cov-role") && key.toLowerCase() === "rpa") v = "RPA";
    if (!sr && parent.matches(".cov-role") && key.toLowerCase() === "long_context") v = "Long context";
    if (sr && parent.closest("#inspect")) {
      const status = key
        .replace(/^(\d+) tags:/, "$1 oznaka ·")
        .replace("🟢 LOCAL", "🟢 LOKALNO")
        .replace(/^updated /, "ažurirano ")
        .replace(/ model\(s\) installed/, " instaliranih modela")
        .replace(/ installed ·/, " instalirano ·")
        .replace(/^(\d+) scripts$/, "$1 skripti")
        .replace(/^(\d+) pipelines$/, "$1 tokova")
        .replace(/^(\d+) schedules$/, "$1 rasporeda")
        .replace(/^(\d+) extracts/, "$1 izvoda")
        .replace(/^(\d+) staging/, "$1 u pripremi");
      if (status !== key) v = status;
    }
    if (parent.id === "erp-tab-status" && /^Showing /.test(key) && sr)
      v = key.replace(/^Showing /, "Prikaz · ").replace(/ sections?$/, " odeljaka");
    if (typeof v !== "string" && !previous) return;
    if (parent.tagName === "OPTION" && !parent.hasAttribute("value")) parent.value = raw.trim();
    const shown = raw.replace(raw.trim(), v ?? raw.trim());
    originals.set(node, { raw, shown });
    if (value !== shown) node.nodeValue = shown;
  }
  const attributeSources = new WeakMap();
  function labels(scope) {
    if (scope.nodeType === Node.TEXT_NODE) return localize(scope);
    if (scope.nodeType !== Node.ELEMENT_NODE || scope.closest(skip)) return;
    const walker = document.createTreeWalker(scope, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) localize(walker.currentNode);
    for (const node of [scope, ...scope.querySelectorAll("[placeholder],[title],[aria-label]")]) {
      for (const attr of ["placeholder", "title", "aria-label"]) {
        if (!node.hasAttribute(attr)) continue;
        const values = attributeSources.get(node) || {};
        values[attr] ??= node.getAttribute(attr);
        attributeSources.set(node, values);
        const text = values[attr],
          dictionary = StudioLanguage.language() === "sr" ? legacySerbian : legacyEnglish;
        node.setAttribute(attr, dictionary[text] || text);
      }
    }
  }
  function update() {
    const lang = StudioLanguage.language();
    if (typeof setLang === "function") setLang(lang);
    if (typeof docsSetLangMP === "function") docsSetLangMP(lang);
    labels(document.body);
  }
  document.addEventListener("DOMContentLoaded", () => {
    update();
    new MutationObserver((list) => {
      for (const change of list) {
        if (change.type === "characterData") localize(change.target);
        else change.addedNodes.forEach(labels);
      }
    }).observe(document.body, { childList: true, subtree: true, characterData: true });
  });
  window.addEventListener("studio-language", update);
})();
