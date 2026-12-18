"use strict";

const editor = (() => {
  const languages = {
    python: "Python",
    sql: "SQL · SQLite",
    csharp: "C#",
    powershell: "PowerShell",
    javascript: "JavaScript · Node.js",
    bash: "Bash",
  };
  const example = {
    python:
      'import csv\nfrom io import StringIO\n\nrows = csv.DictReader(StringIO("code,unit\\n000823,KG\\n"))\nfor row in rows:\n    print(row["code"], row["unit"])',
    csharp: 'System.Console.WriteLine("000823 KG");',
    sql: "SELECT '000823' AS item, 'KG' AS unit",
    javascript: 'console.log("000823 KG");',
    powershell: 'Write-Output "000823 KG"',
    bash: 'printf "%s\\n" "000823 KG"',
  };
  const empty = () => ({ name: "", language: "python", source: "", revision: 0, profile: "" });
  let doc = empty(),
    library = {},
    dirty = false,
    result;
  async function load() {
    library = await request("scripts");
  }
  const control = (name, text, symbol = "", cls = "", attrs = "") =>
    `<button data-script="${name}" class="${cls}" ${attrs}>${symbol ? icon(symbol) : ""}${esc(text)}</button>`;
  function view() {
    const profiles = Object.fromEntries(
      catalog.profiles.filter((c) => c.conn_type === "sqlite").map((c) => [c.id, c.name]),
    );
    return `<div class="stack"><div class="spread">${title(tr("Skripte"), tr("Pripremi transformaciju, sačuvaj verziju i pregledaj rezultat."))}${control("new", tr("Nova skripta"), "plus")}</div>
    <div class="split">
    <div class="panel stack">
      <div class="grid"><label class="field">${tr("Naziv")}<input id="scriptName" maxlength="100" placeholder="${tr("Provera materijala")}" value="${esc(doc.name)}"></label>
      ${field(tr("Jezik"), "scriptLanguage", languages, doc.language)}</div>
      ${doc.language === "sql" ? field(tr("Izvor · samo za čitanje"), "scriptProfile", { "": tr("Memorijska baza"), ...profiles }, doc.profile) : ""}
      <div class="spread"><small>${dirty ? tr("Nesačuvana izmena") : doc.id ? tr("Verzija") + " " + esc(doc.revision) : tr("Nova skripta")}</small>
      ${control("example", tr("Učitaj primer"), "", "link")}</div>
      <textarea class="codebox" id="sourceCode" rows="14" autocomplete="off" autocorrect="off" spellcheck="false" maxlength="200000" placeholder="${tr("Unesi ili učitaj kod…")}" aria-label="${tr("Izvorni kod")}">${esc(doc.source)}</textarea>
      <div class="row">${control("save", tr("Sačuvaj verziju"), "check", "primary")}
      ${doc.id ? control("copy", tr("Sačuvaj kopiju")) : ""}
      ${control("analyze", tr("Pregled uz Ollamu"), "ai")}
      ${library.enabled ? control("run", tr("Pokreni"), "play") : ""}</div>
      <small>${library.enabled ? tr("Kod radi sa tvojim lokalnim ovlašćenjima. Pokreći isključivo proverene skripte.") : tr("Izvršavanje je isključeno. Na ličnom računaru pokreni Studio sa --allow-scripts da ga omogućiš.")}</small>
      ${result ? `<h3>${tr("Izlaz · kod")} ${result.code}</h3><pre id="scriptOutput">${esc(result.output || tr("Bez ispisa."))}</pre>` : ""}
    </div>
    <div class="panel stack"><h2>${tr("Biblioteka verzija")}</h2>
    <small>${tr("Verzije iz 6.0 otvaraju se za čuvanje u zasebnoj kopiji.")}</small>
    <div class="threadList versions">${library.versions.map((v, i) => control("open", v.name + " · v" + v.revision + " · " + languages[v.language], "code", doc.id === v.id && doc.revision === v.revision ? "active" : "", `data-index="${i}"`)).join("") || `<p>${tr("Ovde se pojavljuju sačuvane verzije.")}</p>`}</div>
    </div></div></div>`;
  }
  async function action(node) {
    const op = node.dataset.script;
    if ((op === "open" || op === "new") && dirty && !confirm(tr("Odbaci nesačuvane izmene?"))) return;
    if (op === "new") {
      doc = empty();
      dirty = false;
    }
    if (op === "open") {
      const v = library.versions[Number(node.dataset.index)];
      const saved = await request("scripts/get", { key: v.id, rev: v.revision });
      doc = { ...empty(), ...v, source: saved.source };
      dirty = false;
    }
    if (op === "example") {
      if (doc.source && !confirm(tr("Zameni sadržaj editora primerom?"))) return;
      doc.source = example[doc.language];
      dirty = true;
    }
    if (op === "save" || op === "copy") {
      const { name, source, language, id, revision } = doc;
      const saved = await request("scripts/save", {
        name,
        source,
        language,
        ...(id && op === "save" ? { key: id, revision } : {}),
      });
      Object.assign(doc, saved);
      dirty = false;
      await load();
      notice(tr("Verzija je sačuvana."));
    }
    if (op === "analyze") {
      if (!doc.source || doc.source.length > 5800) throw Error(tr("Unesi do 5.800 znakova za pregled."));
      assistant.fromCode(languages[doc.language], doc.source);
      return navigate("ai");
    }
    if (op === "run") {
      if (dirty || !doc.id || doc.id.startsWith("legacy-"))
        throw Error(tr("Prvo sačuvaj verziju u Studiju."));
      if (!confirm(tr("Pokreni sačuvanu skriptu sa svojim ovlašćenjima na ovom računaru?"))) return;
      result = await request("scripts/run", { key: doc.id, revision: doc.revision, profile: doc.profile });
    } else result = null;
    render(false);
  }
  document.addEventListener("click", (e) => {
    const node = e.target.closest("[data-script]");
    if (node) perform(() => action(node));
  });
  document.addEventListener("input", (e) => {
    const key = {
      scriptName: "name",
      sourceCode: "source",
      scriptLanguage: "language",
      scriptProfile: "profile",
    }[e.target.id];
    if (!key) return;
    doc[key] = e.target.value;
    if (key !== "profile") dirty = true;
    result = null;
    if (key === "language" || key === "profile") render(false);
    else {
      $("#sourceCode").previousElementSibling.querySelector("small").textContent = tr("Nesačuvana izmena");
      if ($("#scriptOutput")) {
        $("#scriptOutput").previousElementSibling.remove();
        $("#scriptOutput").remove();
      }
    }
  });
  window.addEventListener("beforeunload", (e) => {
    if (dirty) {
      e.preventDefault();
      e.returnValue = true;
    }
  });
  return { view, load };
})();
