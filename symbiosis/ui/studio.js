"use strict";
const $ = (selector) => document.querySelector(selector);
const esc = (value) =>
  String(value ?? "").replace(
    /[&<>"']/g,
    (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch],
  );
const paths = {
  automation: "M4 7h16v13H4zM12 7V3m-2 0h4M8 12h1m6 0h1M9 16h6M2 12v3m20-3v3",
  ai: "M4 4h16v13H9l-5 4zM8 11h.1m3.9 0h.1m3.9 0h.1",
  flow: "M5 3h5v5H5zM14 16h5v5h-5zM10 5.5h5a3 3 0 0 1 3 3V12m-3-3 3 3 3-3M14 18.5H9a3 3 0 0 1-3-3V12m-3 3 3-3 3 3",
  jobs: "M4 5h16v16H4zM4 10h16M8 3v4m8-4v4M8 14h2m4 0h2m-8 3h2",
  history: "M3 12a9 9 0 1 1 3 6.7M3 5v7h6m3-5v5l3 2",
  db: "M4 6a8 3 0 1 0 16 0 8 3 0 1 0-16 0M4 6v12a8 3 0 0 0 16 0V6M4 12a8 3 0 0 0 16 0",
  code: "m7 7-5 5 5 5m10-10 5 5-5 5m-3-14-4 18",
  erp: "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
  out: "M6 18 18 6M6 6h12v12",
  plus: "M5 12h14M12 5v14",
  file: "M5 3h9l5 5v13H5zM14 3v6h5M9 13h6m-6 4h4",
  upload: "M12 15V3M7 8l5-5 5 5M4 15v5h16v-5",
  box: "m12 2 9 5v10l-9 5-9-5V7zM3 7l9 5 9-5m-9 5v10M7.5 4.5l9 5",
  alert: "m12 3 10 17H2zM12 9v4m0 3v.5",
  next: "M4 12h16m-6-6 6 6-6 6",
  back: "M20 12H4m6-6-6 6 6 6",
  check: "m4 12 5 5L20 6",
  download: "M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4",
  play: "M6 4v16l14-8z",
  pause: "M8 4v16M16 4v16",
};
const icon = (name) =>
  `<svg class="icon ${name}" viewBox="0 0 24 24" aria-hidden="true"><path d="${paths[name]}"/></svg>`;
const pages = translatedLabels({
  flow: "Migracije",
  ai: "Ollama asistent",
  automation: "RPA i ETL",
  code: "Skripte",
  jobs: "Planovi i rasporedi",
  history: "Istorija izvoza",
  db: "Konekcije",
});
const steps = ["Izvor", "Mapiranje", "Provera", "Izvoz"];
const ops = translatedLabels({
  text: "Izvorni tekst",
  trim: "Ukloni razmake",
  upper: "Velika slova",
  lower: "Mala slova",
  date: "Datum → ISO",
  decimal: "Decimalna tačka",
  decimal_comma: "Decimalni zarez",
  boolean: "Da / ne",
  lookup: "Šifarnik",
});
const formats = translatedLabels({
  csv: "CSV",
  json: "JSON",
  jsonl: "JSON Lines",
  sqlite: "SQLite · tabela records",
  m3: "Infor M3 · MI JSON",
  aml: "ARAS · Part AML",
});
const defaults = () => ({
  step: 0,
  mode: "file",
  delimiter: "auto",
  encoding: "utf-8-sig",
  name: "",
  preset: "",
  format: "csv",
  entity: "items",
  spreadsheet: false,
  source: null,
  fields: [],
  columns: [],
  result: null,
  output: null,
  expr: "",
  next: "",
});
let draft = defaults(),
  page = "flow",
  catalog,
  activity,
  drivers,
  noticeTimer,
  working = false;

function notice(message, failure = false) {
  clearTimeout(noticeTimer);
  const node = $("#notice");
  node.textContent = localizedMessage(message);
  node.dataset.message = message;
  node.className = failure ? "failure" : "";
  node.hidden = false;
  noticeTimer = setTimeout(() => (node.hidden = true), failure ? 8500 : 3400);
}

async function request(route, data, raw = false) {
  const response = await fetch(
    "/studio/" + route,
    data === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": raw ? "application/octet-stream" : "application/json" },
          body: raw ? data : JSON.stringify(data),
        },
  );
  const result = await response.json();
  if (!response.ok) throw Error(result.error || tr("Operacija nije uspela."));
  return result;
}

async function perform(fn, message = tr("Obrada u toku…")) {
  if (working) return;
  working = true;
  $("#nav").inert = true;
  $("#notice").hidden = true;
  const timer = setTimeout(() => {
    $("#busy").textContent = message;
    $("#busy").hidden = false;
    $(".workspace").inert = true;
  }, 220);
  try {
    await fn();
  } catch (error) {
    notice(error.message, true);
  } finally {
    clearTimeout(timer);
    $("#busy").hidden = true;
    $(".workspace").inert = false;
    $("#nav").inert = false;
    working = false;
  }
}

function options(items, current) {
  return Object.entries(items)
    .map(
      ([key, label]) => `<option value="${esc(key)}"
    ${key === current ? "selected" : ""}>${esc(label)}</option>`,
    )
    .join("");
}
const field = (label, id, items, value) =>
  `<label class="field">${label}<select id="${id}">${options(items, value)}</select></label>`;
const button = (action, label, symbol = "", cls = "", extra = "") =>
  `<button class="${cls}" data-action="${action}" ${extra}>${symbol ? icon(symbol) : ""}${label}</button>`;
const title = (name, sub) => `<div><h1>${esc(name)}</h1><p>${esc(sub)}</p></div>`;
const tile = (symbol, cls = "") => `<span class="tile ${cls}">${icon(symbol)}</span>`;
const table = (
  fields,
  rows,
) => `<div class="scroll"><table><thead><tr>${fields.map((s) => `<th>${esc(s)}</th>`).join("")}
  </tr></thead><tbody>${rows.map((row) => `<tr>${row.map((s) => `<td>${esc(s)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
const download = (filename) =>
  `<a class="btn primary" href="/studio/files/${esc(filename)}" download>${icon("download")}${tr("Preuzmi")}</a>`;
const localDate = (value) =>
  new Date(value).toLocaleString(StudioLanguage.locale(), { dateStyle: "medium", timeStyle: "short" });
const back = () => button("back", tr("Nazad"), "back");
const example = (
  name,
  label,
  description,
  symbol,
  color,
) => `<button class="example" data-action="example" data-file="${name}">
  ${tile(symbol, color)}<span class="grow">${label}<small>${description}</small></span>${icon("next")}</button>`;

function sourceView() {
  const file = draft.mode === "file";
  const profiles = Object.fromEntries(catalog.profiles.map((p) => [p.id, p.name + " · " + p.conn_type]));
  const files = Object.fromEntries(catalog.files.map((f) => [f, f]));
  return `<div class="split"><div class="panel stack">
    <h2>${tr("Odakle stižu podaci?")}</h2>
    <div class="tabs">${button("file", tr("Datoteka"), "file", "", `aria-pressed="${file}"`)}
      ${button("database", tr("Baza"), "db", "", `aria-pressed="${draft.mode === "database"}"`)}
      ${button("erp", "ERP API", "erp", "", `aria-pressed="${draft.mode === "erp"}"`)}</div>
    ${
      file
        ? `<label class="drop" id="drop">
      <input id="upload" type="file" accept=".csv,.tsv,.txt,.json,.jsonl,.ndjson" aria-label="${tr("Izaberi datoteku")}">
      ${tile("upload")}<strong>${tr("Prevuci datoteku ili")} <u>${tr("izaberi sa diska")}</u></strong>
      <small>${tr("CSV, TSV, JSON ili JSONL · do 64 MiB")}</small></label>
      <details><summary>${tr("Kodiranje i separator")}</summary><div class="grid">
        ${field(tr("Kodiranje"), "encoding", { "utf-8-sig": "UTF-8", "utf-16": "UTF-16", cp1250: "Windows-1250", cp1252: "Windows-1252" }, draft.encoding)}
        ${field(tr("Separator"), "delimiter", { auto: tr("Automatski"), comma: tr("Zarez"), semicolon: tr("Tačka-zarez"), tab: tr("Tab"), pipe: tr("Uspravna crta") }, draft.delimiter)}
      </div></details>
      <div class="line"></div><div class="grid">
        ${field(tr("Lokalni ulazi"), "inbox", { "": tr("Izaberi datoteku"), ...files }, draft.source?.name)}
        <div class="row">${button("reload", tr("Osveži"))}${button("inbox", tr("Učitaj"), "next", "primary")}</div></div>
      <small>${tr("Otpremanje čuva lokalnu kopiju. Za veći fajl ili periodičnu zamenu koristi")} <code>data/studio/inbox</code>${tr(". JSON nizovi su ograničeni na 16 MiB.")}</small>`
        : draft.mode === "erp"
          ? erpView()
          : catalog.profiles.length
            ? `${field(tr("Profil konekcije"), "profile", profiles, draft.source?.id)}
      <label class="field">${tr("Tabela ili pogled")}<input id="table" placeholder="SCHEMA.TABLE" value="${esc(draft.source?.table)}"></label>
      <p>${tr("Unesi tačna velika i mala slova. Studio čita podatke upitom SELECT. Koristi nalog sa pristupom samo za čitanje.")}</p>
      <div class="spread">${catalog.mobile ? "" : button("probe", tr("Proveri vezu"), "db")}${button("read", tr("Učitaj kolone"), "next", "primary")}</div>
      <div id="probeResult" role="status"></div>`
            : `<p>${tr("Nema profila za bazu. Otvori Konekcije za podešavanje.")}</p>${button("page", tr("Konekcije"), "db", "", "data-page='db'")}`
    }
    </div>
    <div class="stack"><section class="panel stack">
      <div><h2>${tr("Probaj na primeru")}</h2><p>${tr("Koristi lokalne probne podatke bez pristupa ERP sistemu.")}</p></div>
      <div>${example("materials.csv", tr("SAP materijali"), tr("5 stavki · priprema za Infor"), "box", "blue")}
        ${example("checks.csv", tr("Neispravni zapisi"), tr("Duplikati, datum i jedinica mere"), "alert", "warn")}</div>
    </section>
    <section class="panel stack"><div class="row">${tile("check")}<h3>${tr("Kontrola pre izvoza")}</h3></div>
    <p>${tr("Proveri svaki red, ispravi greške i tek onda napravi datoteku. Izvoz ostaje na ovom računaru.")}</p></section></div></div>`;
}

function mapPreset(preset) {
  draft.preset = preset;
  const template = preset.split(" · ").at(-1);
  if (Object.hasOwn(m3Entities, template)) draft.entity = template;
  const map = catalog.presets[preset] || {};
  const example = draft.source.kind === "example";
  draft.columns = draft.fields.map((source) => {
    const matched = Object.keys(map).find((k) => k.toLowerCase() === source.toLowerCase());
    const op = example ? { NTGEW: "decimal_comma", ERSDA: "date" }[source] || "trim" : "text";
    return {
      source,
      target: matched ? map[matched] : source,
      active: !preset || !!matched,
      op,
      key: example && source === "MATNR",
      required: example && ["MAKTX", "MEINS"].includes(source),
    };
  });
}

function mappingView() {
  const name = draft.source.name || draft.source.table;
  const list = Object.fromEntries(
    Object.keys(catalog.presets).map((n) => [n, n.startsWith("6.0 ·") ? n : tr(n)]),
  );
  const rows = draft.columns
    .map((col, i) => {
      const attr = `data-index="${i}"`;
      const checkbox = (key, label) => `<input type="checkbox" data-prop="${key}" ${attr}
      aria-label="${label} ${esc(col.source)}" ${col[key] ? "checked" : ""}>`;
      return `<tr><td>${checkbox("active", tr("Uključi"))}</td><td class="mono ${!col.active ? "off" : ""}">${esc(col.source)}</td>
      <td><input type="text" data-prop="target" ${attr} aria-label="${tr("Cilj")} ${esc(col.source)}" value="${esc(col.target)}"></td>
      <td><select data-prop="op" ${attr} aria-label="${tr("Pravilo")} ${esc(col.source)}">${options(ops, col.op)}</select></td>
      <td>${checkbox("required", tr("Obavezno"))}</td><td>${checkbox("key", tr("Ključ"))}</td></tr>
      ${
        col.op === "lookup"
          ? `<tr><td colspan="6" class="lookup"><label class="field">${tr("Šifarnik ·")} ${esc(col.source)}
        <input type="text" ${attr} data-prop="lookup" value="${esc(col.lookup || "")}" placeholder='{"EA":"PCE","KG":"KGM"}'></label></td></tr>`
          : ""
      }`;
    })
    .join("");
  return `<div class="panel stack">
    <div class="spread"><div><h2>${esc(name)}</h2><p>${draft.fields.length} ${tr("izvornih kolona · označi kolone za izvoz")}</p></div>
      ${button("ask-map", tr("Predlog mapiranja"), "ai")}
      ${field(tr("Početno mapiranje"), "preset", { "": tr("Bez šablona"), ...list }, draft.preset)}</div>
    <p>${tr("Izbor šablona zamenjuje mapiranje. Proveri nazive sa ciljnom šemom. Šabloni služe za pripremu podataka.")}</p>
    ${draft.sample ? `<details><summary>${tr("Pregled izvora · prvih 5 redova")}</summary>${table(draft.fields, draft.sample)}</details>` : ""}
    <div class="scroll"><table><thead><tr><th>${tr("Izvoz")}</th><th>${tr("Izvor")}</th><th>${tr("Ciljno polje")}</th>
      <th>${tr("Pravilo")}</th><th>${tr("Obavezno")}</th><th>${tr("Ključ")}</th></tr></thead><tbody>${rows}</tbody></table></div>
    <small>${tr("Polja ključa su obavezna i zajedno moraju biti jedinstvena. Pravilo za datum prihvata YYYYMMDD i YYYY-MM-DD. SAP vrednost 00000000 daje prazno polje.")}</small>
    <div class="row">${field(tr("Format izvoza"), "format", formats, draft.format)}
      ${
        draft.format === "csv"
          ? `<label class="check"><input type="checkbox" id="spreadsheet" ${draft.spreadsheet ? "checked" : ""}>
      ${tr("Dodaj apostrof ispred mogućih formula za rad u tabelama")}</label>`
          : draft.format === "m3"
            ? field(tr("Šablon transakcije"), "entity", m3Entities, draft.entity)
            : ""
      }</div>
      ${targetHint()}
  </div><div class="actions">${back()}${button("preview", tr("Proveri sve redove"), "check", "primary")}</div>`;
}

function plan() {
  const columns = draft.columns
    .filter((c) => c.active)
    .map(({ active, lookup, values, ...col }) => {
      if (col.op === "lookup") {
        try {
          col.values = JSON.parse(lookup);
        } catch {
          throw Error(tr("Proveri JSON šifarnika za") + " " + col.source);
        }
      }
      return col;
    });
  if (!columns.length) throw Error(tr("Uključi bar jednu kolonu za izvoz."));
  return {
    source: draft.source,
    fields: draft.fields,
    columns,
    format: draft.format,
    ...(draft.format === "m3" ? { entity: draft.entity } : {}),
    spreadsheet: draft.spreadsheet,
  };
}

function reviewView() {
  const r = draft.result;
  return `<div class="panel stack"><div class="spread"><h2>${tr("Rezultat provere")}</h2>
    <span class="tag ${r.rejected ? "bad" : ""}">${r.rejected ? tr("Izvoz zaustavljen") : tr("Spremno za izvoz")}</span></div>
    <div class="summary"><div>${tr("Ukupno")}<b>${r.total}</b></div><div class="ok">${tr("Ispravno")}<b>${r.valid}</b></div>
      <div class="${r.rejected ? "bad" : ""}">${tr("Odbijeno")}<b>${r.rejected}</b></div></div>
    ${
      r.rejected
        ? `<div><h3>${tr("Greške · prvih 100")}</h3><p>${tr("Broj zapisa ne uključuje zaglavlje. Ispravi unos ili mapiranje i ponovi proveru.")}</p></div>
      ${table(
        [tr("Zapis"), tr("Ciljno polje"), tr("Razlog")],
        r.errors.map((e) => [e.record, e.field, localizedMessage(e.message)]),
      )}`
        : ""
    }
    ${r.risky && !draft.spreadsheet ? `<div class="hint">${tr("Moguće formule u CSV poljima (")}${r.risky}${tr("). Za otvaranje u programu za tabele uključi zaštitu u mapiranju.")}</div>` : ""}
    <div class="spread"><h3>${tr("Pregled izlaza · do 5 ispravnih zapisa")}</h3>${button("ask-quality", tr("Analiziraj proveru"), "ai")}</div>${table(r.fields, r.sample)}
    </div><div class="actions">${back()}${
      r.rejected
        ? button("preview", tr("Ponovi proveru"), "check")
        : button("advance", tr("Nastavi na izvoz"), "next", "primary")
    }</div>`;
}

function exportView() {
  const r = draft.result;
  return `<div class="panel stack">
    <div class="spread"><h2>${tr("Priprema izlaza")}</h2><span class="tag">${formats[draft.format]} · ${r.valid} ${tr("redova")}</span></div>
    <label class="field">${tr("Naziv plana")}<input id="name" value="${esc(draft.name)}" maxlength="80"></label>
    <div class="line"></div>
    <div class="split"><div class="stack">
      <div><h3>${tr("Jednokratni izvoz")}</h3><p>${tr("Podaci se ponovo proveravaju pre upisa u")} <code>data/studio/exports</code>${tr(". Nema upisa u ERP.")}</p></div>
      <div class="row">${draft.output ? download(draft.output) : button("export", tr("Napravi datoteku"), "download", "primary")}
        ${button("plan", tr("Preuzmi JSON plan"), "code", "link")}</div>
      ${draft.output ? `<div class="tip">${tr("Izvoz je sačuvan. Možeš ga preuzeti i iz istorije.")}</div>` : ""}
    </div>
    <div class="stack">
      <div><h3>${tr("Sačuvaj za kasnije")}</h3><p>${tr("Raspored prati isti izvor dok je Studio pokrenut. Svaki novi skup prolazi proveru.")}</p></div>
      ${field(
        tr("Učestalost"),
        "frequency",
        {
          "": tr("Bez rasporeda"),
          "0 * * * *": tr("Svakog sata"),
          "0 8 * * 1-5": tr("Radnim danima u 08:00"),
          "0 0 * * *": tr("Svake ponoći"),
          custom: tr("Prilagođeni cron"),
        },
        draft.custom ? "custom" : draft.expr,
      )}
      ${
        draft.custom
          ? `<label class="field">${tr("Minut sat dan mesec dan-nedelje")}<input id="expr" class="mono" value="${esc(draft.expr)}" placeholder="0 8 * * 1-5"></label>
        <small>${tr("1 = ponedeljak, 0 ili 7 = nedelja.")}</small>${button("next", tr("Proveri termin"), "jobs")}`
          : ""
      }
      <small id="next">${draft.next ? tr("Sledeći termin ·") + " " + esc(localDate(draft.next)) : ""}</small>
      ${button("save", draft.expr ? tr("Sačuvaj i aktiviraj") : tr("Sačuvaj plan"), "jobs")}
    </div></div>
  </div><div class="actions">${back()}</div>`;
}

function flowView() {
  const progress = steps
    .map(tr)
    .map((label, i) => {
      const done = i < draft.step;
      return `${i ? "<i></i>" : ""}<button data-action="step" data-step="${i}" class="${done ? "done" : ""}"
      ${done ? "" : "disabled"} ${i === draft.step ? 'aria-current="step"' : ""}>
      <b>${done ? icon("check") : i + 1}</b>${label}</button>`;
    })
    .join("");
  return `${title(tr("Nova migracija"), tr("Pripremi i proveri podatke za prenos između sistema."))}
    <div class="steps">${progress}</div>${[sourceView, mappingView, reviewView, exportView][draft.step]()}`;
}

function logsView() {
  const jobs = page === "jobs";
  const status = {
    ready: tr("Sačuvano"),
    failed: tr("Greška"),
    skipped: tr("Bez promena"),
    blocked: tr("Zaustavljeno"),
  };
  const items = jobs ? activity.jobs : activity.runs;
  const rows = items
    .map((item) => {
      const id = `data-id="${esc(item.id)}"`;
      if (jobs)
        return `<div class="entry">${tile("jobs")}
      <div class="grow"><h3>${esc(item.name)}</h3><small>${item.plan.format === "zip" ? item.plan.jobs.length + " " + tr("koraka") : esc(item.plan.source.name || item.plan.source.table)} → ${esc(item.plan.format.toUpperCase())}</small>
      <small>${esc(item.cron || tr("Bez rasporeda"))} ${item.next ? " · " + localDate(item.next) : ""}</small></div>
      ${item.cron ? button("toggle", item.enabled ? tr("Pauziraj") : tr("Aktiviraj"), item.enabled ? "pause" : "play", "", id) : ""}
      ${button("open", tr("Otvori plan"), "next", "", id)}</div>`;
      return `<div class="entry">${tile("file")}
      <div class="grow"><h3>${esc(item.name)}</h3><small>${localDate(item.stamp)} · ${item.total} ${tr("redova")}</small>
      <small>${esc(localizedMessage(item.note))}</small></div>
      <span class="tag ${item.status === "ready" ? "" : item.status === "skipped" ? "off" : "bad"}">${status[item.status]}</span>
      ${item.filename ? download(item.filename) : ""}</div>`;
    })
    .join("");
  return `<div class="stack"><div class="spread">${title(
    pages[page],
    jobs
      ? tr("Lokalno vreme računara. Propušteni termini se ne nadoknađuju.")
      : tr("Poslednjih 100 izvršavanja u Studiju."),
  )}
    ${button("reload", tr("Osveži"))}</div>
    <div class="panel">${
      rows ||
      `<div class="empty"><h2>${jobs ? tr("Nema sačuvanih planova") : tr("Nema izvršenih izvoza")}</h2>
      <p>${tr("U poslednjem koraku migracije možeš sačuvati plan ili napraviti datoteku.")}</p>
      ${button("page", tr("Otvori migracije"), "flow", "link", "data-page='flow'")}</div>`
    }</div></div>`;
}

function dbView() {
  const kinds = Object.fromEntries(drivers.filter((d) => !d.problem).map((d) => [d.kind, d.kind]));
  return `<div class="stack">
    <div class="spread">${title(tr("Konekcije"), tr("Uspešna provera zahteva stvarni odgovor baze na upit."))}${button("reload", tr("Osveži"))}</div>
    <details class="panel" ${catalog.mobile ? "hidden" : ""}><summary>${tr("Dodaj proverenu konekciju")}</summary>
      <form class="stack" id="profileForm">
        <div class="grid">
          ${field(tr("Tip baze"), "dbKind", kinds, "sqlite")}
          <label class="field">${tr("Naziv profila")}<input name="name" required maxlength="80" placeholder="${tr("Ulazna baza")}"></label>
        </div>
        <label class="field"><span id="dbLabel">${tr("Apsolutna putanja do SQLite datoteke")}</span><input name="database" id="dbPath" required></label>
        <div class="stack" id="remote" hidden>
          <div class="grid">
            <label class="field">${tr("Adresa servera")}<input name="host" autocomplete="off"></label>
            <label class="field">Port<input name="port" type="number" min="1" max="65535"></label>
            <label class="field">${tr("Korisnik")}<input name="username" autocomplete="off"></label>
          </div>
          <label class="field">${tr("Naziv promenljive okruženja za lozinku")}<input name="password_env" placeholder="SYMBIOSIS_DB_ERP" pattern="SYMBIOSIS_DB_[A-Z0-9_]+"></label>
          <small>${tr("Pre pokretanja Studija postavi lozinku u promenljivu čije ime počinje sa SYMBIOSIS_DB_. Ovde unesi samo ime promenljive. Koristi nalog za čitanje.")}</small>
        </div>
        <div class="row"><button type="submit" class="primary">${tr("Proveri i sačuvaj")}</button><small id="profileStatus" role="status"></small></div>
      </form>
    </details>
    <div class="split"><section class="panel stack">
      <h2>${tr("Profili baza")}</h2>
      <div>${
        catalog.profiles
          .map(
            (p) => `<div class="entry">${tile("db", "blue")}<div class="grow">
        <h3>${esc(p.name)}</h3><small>${esc(p.conn_type)}</small>
        <small class="response" role="status">${tr("Veza nije proverena")}</small></div>
        ${catalog.mobile ? "" : button("probe", tr("Proveri"), "", "", `data-id="${esc(p.id)}"`)}</div>`,
          )
          .join("") || `<p>${tr("Nema podešenih profila.")}</p>`
      }</div>
      ${catalog.classic ? `<a class="btn" href="/classic" target="_blank" rel="noopener">${tr("Otvori stare profile u konzoli 6.0 ↗")}</a>` : ""}
      <small>${tr("Za mrežne baze potreban je TLS sa proverenim sertifikatom. SQLite zahteva postojeću lokalnu datoteku.")}</small>
    </section><section class="panel stack"><h2>${tr("Lokalni drajveri")}</h2>
      <div>${drivers
        .map(
          (d) => `<div class="entry"><div class="grow"><h3>${esc(d.kind)}</h3>
        <small>${esc(d.module)}</small><small>${esc(localizedMessage(d.problem))}</small></div>
        <span class="tag ${d.problem ? "warn" : ""}">${d.problem ? tr("Nedostaje") : tr("Učitan")}</span></div>`,
        )
        .join("")}</div>
      <small>${tr("Učitavanje drajvera ne proverava pristup serveru.")}</small></section></div></div>`;
}

function render(reset = true) {
  $("#menu").setAttribute("aria-expanded", "false");
  $("#nav").innerHTML =
    `<h3>${tr("Radni prostor")}</h3>` +
    Object.entries(pages)
      .map(([key, label]) =>
        button("page", label, key, "", `data-page="${key}" ${key === page ? 'aria-current="page"' : ""}`),
      )
      .join("") +
    (catalog.classic
      ? `<h3>${tr("Alati 6.0")}</h3><a href="/classic" target="_blank" rel="noopener">${icon("code")}${tr("Skripte i tokovi")}${icon("out")}</a>
      <a href="/erp" target="_blank" rel="noopener">${icon("erp")}${tr("ERP konzola")}${icon("out")}</a>`
      : "");
  $("#crumb").textContent = pages[page];
  $("#new").innerHTML = icon("plus") + tr("Nova migracija");
  $("#new").setAttribute("aria-label", tr("Nova migracija"));
  $("#time").textContent = Intl.DateTimeFormat().resolvedOptions().timeZone || catalog.clock;
  $("#pair").hidden = catalog.mobile || location.port !== "8765";
  const views = {
    ai: assistant.view,
    flow: flowView,
    db: dbView,
    automation: automation.view,
    code: editor.view,
  };
  $("#main").innerHTML = "<section>" + (views[page] || logsView)() + "</section>";
  if (page === "ai") assistant.bottom();
  if (reset) {
    window.scrollTo(0, 0);
    $("#main").focus({ preventScroll: true });
  }
}

// View state lives in the draft, except for native form controls and open details.
window.addEventListener("studio-language", () => {
  if (!catalog) {
    if (location.search === "?pair") pairScreen();
    return;
  }
  const controls = () => [
    ...document.querySelectorAll("#main input:not([type=file]),#main select,#main textarea"),
  ];
  const saved = controls().map((e) => ({ value: e.value, checked: e.checked, id: e.id }));
  const expanded = [...document.querySelectorAll("#main details")].map((e) => e.open);
  const menu = $("#menu").getAttribute("aria-expanded");
  const broadcast = $("#notice");
  if (!broadcast.hidden) broadcast.textContent = localizedMessage(broadcast.dataset.message);
  render(false);
  $("#menu").setAttribute("aria-expanded", menu);
  controls().forEach((el, i) => {
    if (!saved[i] || el.id !== saved[i].id || el.readOnly || el.id === "consent" || el.id === "bundleName")
      return;
    el.value = saved[i].value;
    el.checked = saved[i].checked;
    if (el.id === "dbKind") el.dispatchEvent(new Event("change", { bubbles: true }));
  });
  document.querySelectorAll("#main details").forEach((e, i) => (e.open = expanded[i] || false));
});

async function navigate(to) {
  if (["jobs", "history", "automation"].includes(to)) activity = await request("activity");
  else catalog = await request("catalog");
  if (to === "db") drivers = await request("drivers");
  if (to === "ai") await assistant.load();
  if (to === "automation") await automation.load();
  if (to === "code") await editor.load();
  page = to;
  render();
}

async function inspect(source) {
  const result = await request("inspect", { source });
  draft = {
    ...defaults(),
    ...result,
    source,
    step: 1,
    name: source.name || source.table,
    mode: source.kind === "example" ? "file" : source.kind,
    encoding: source.encoding || "utf-8-sig",
    delimiter: source.delimiter || "auto",
  };
  mapPreset(source.kind === "example" ? Object.keys(catalog.presets)[0] : "");
  render();
}

const inspectFile = (name) =>
  inspect({ kind: "file", name, encoding: draft.encoding, delimiter: draft.delimiter });

async function upload(file) {
  if (!file || file.size > 64 * 1024 * 1024)
    throw Error(tr("Izaberi datoteku do 64 MiB ili koristi lokalni folder."));
  const saved = await request("upload?name=" + encodeURIComponent(file.name), file, true);
  catalog = await request("catalog");
  await inspectFile(saved.name);
}

async function checkNext() {
  draft.next = "";
  if (draft.expr) draft.next = (await request("next", { cron: draft.expr })).next;
  $("#next").textContent = draft.next ? tr("Sledeći termin ·") + " " + localDate(draft.next) : "";
}

function discard(fn) {
  if (!draft.step || draft.output) return fn();
  const dialog = $("#confirm");
  dialog.returnValue = "cancel";
  dialog.onclose = () => {
    if (dialog.returnValue === "confirm") fn();
  };
  dialog.showModal();
}

async function act(node) {
  const data = node.dataset;
  const job = activity?.jobs.find((j) => j.id === data.id);
  if (data.action.startsWith("bundle-")) return automation.edit(data.action, data.id);
  if (data.action === "open" && job.plan.format === "zip") {
    automation.open(job);
    return navigate("automation");
  }
  switch (data.action) {
    case "pair":
      $("#pairCode").textContent = (await request("pair", {})).code;
      $("#pairDialog").showModal();
      return;
    case "revoke":
      await request("unpair", {});
      $("#pairDialog").close();
      return;
    case "bot-copy":
      await navigator.clipboard.writeText($("#botCode").value);
      return notice(tr("Kopirano."));
    case "ask-map":
    case "ask-quality":
      assistant.fromPlan(data.action === "ask-map" ? "mapping" : "quality");
      return navigate("ai");
    case "page":
      return navigate(data.page);
    case "reload":
      return navigate(page);
    case "new":
      return discard(() => {
        draft = defaults();
        page = "flow";
        render();
      });
    case "back":
      draft.step--;
      break;
    case "step":
      draft.step = Number(data.step);
      break;
    case "file":
    case "erp":
    case "database":
      draft.mode = data.action;
      break;
    case "example":
      return inspect({ kind: "example", name: data.file });
    case "read-erp": {
      const id = $("#erpProfile").value;
      return inspect({ kind: "erp", id, name: id });
    }
    case "read":
      return inspect({ kind: "database", id: $("#profile").value, table: $("#table").value.trim() });
    case "inbox":
      if (!$("#inbox").value) throw Error(tr("Izaberi lokalni ulaz."));
      return inspectFile($("#inbox").value);
    case "probe": {
      const status = node.closest(".entry")?.querySelector(".response") || $("#probeResult");
      status.textContent = tr("Provera…");
      const result = await request("probe", { id: data.id || $("#profile").value }).catch((e) => ({
        ok: false,
        error: e.message,
      }));
      status.textContent = result.ok
        ? tr("Upit uspešan ·") + " " + result.latency_ms + " ms"
        : localizedMessage(result.error);
      status.classList.toggle("bad", !result.ok);
      return;
    }
    case "preview":
      draft.result = await request("preview", { plan: plan() });
      draft.step = 2;
      draft.output = null;
      break;
    case "advance":
      draft.step = 3;
      break;
    case "export": {
      const result = await request("export", {
        plan: plan(),
        name: draft.name,
        digest: draft.result.digest,
      });
      if (result.status !== "ready") throw Error(result.note);
      draft.output = result.filename;
      break;
    }
    case "plan": {
      const link = document.createElement("a");
      link.href = URL.createObjectURL(
        new Blob([JSON.stringify(plan(), null, 2)], { type: "application/json" }),
      );
      link.download = "symbiosis-plan.json";
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 2000);
      return;
    }
    case "next":
      return checkNext();
    case "save":
      if (draft.custom && !draft.expr) throw Error(tr("Unesi cron izraz."));
      await request("save", {
        plan: plan(),
        name: draft.name,
        cron: draft.expr,
        digest: draft.result.digest,
      });
      draft = defaults();
      notice(tr("Plan je sačuvan."));
      return navigate("jobs");
    case "toggle":
      await request("toggle", { id: job.id, enabled: !job.enabled });
      return navigate("jobs");
    case "open":
      return discard(() => {
        const p = job.plan;
        draft = {
          ...defaults(),
          ...p,
          step: 1,
          name: job.name,
          mode: p.source.kind === "example" ? "file" : p.source.kind,
          encoding: p.source.encoding || "utf-8-sig",
          delimiter: p.source.delimiter || "auto",
          columns: p.fields.map((source) => {
            const c = p.columns.find((item) => item.source === source);
            return c
              ? { ...c, active: true, lookup: JSON.stringify(c.values) }
              : { source, target: source, active: false, op: "text" };
          }),
        };
        page = "flow";
        render();
        notice(tr("Otvorena je kopija plana bez aktivnog rasporeda."));
      });
  }
  render();
}

$("#menu").onclick = (event) => {
  const menu = event.currentTarget;
  menu.setAttribute("aria-expanded", String(menu.getAttribute("aria-expanded") !== "true"));
};
document.addEventListener("click", (event) => {
  const node = event.target.closest("[data-action]");
  if (node)
    perform(
      () => act(node),
      node.dataset.action === "preview" ? tr("Proveravam sve redove…") : tr("Obrada u toku…"),
    );
});
document.addEventListener("input", (event) => {
  const el = event.target;
  if (el.dataset.prop) {
    draft.columns[Number(el.dataset.index)][el.dataset.prop] =
      el.type === "checkbox" ? el.checked : el.value;
  }
  if (el.id === "name") draft.name = el.value;
  if (el.id === "expr") {
    draft.expr = el.value.trim();
    draft.next = "";
    $("#next").textContent = "";
  }
});
document.addEventListener("change", (event) => {
  const el = event.target;
  if (el.id === "dbKind") {
    const remote = el.value !== "sqlite";
    $("#remote").hidden = !remote;
    $("#dbLabel").textContent = remote
      ? tr("Baza ili servis (opciono za HANA)")
      : tr("Apsolutna putanja do SQLite datoteke");
    $("#dbPath").required = el.value !== "hana";
    $("#dbPath").value = "";
    $("#remote input[name=port]").value = drivers.find((d) => d.kind === el.value).port || "";
    $("#remote")
      .querySelectorAll("input")
      .forEach((input) => (input.required = remote));
  }
  if (el.id === "upload") {
    const file = el.files[0];
    el.value = "";
    if (file) perform(() => upload(file));
  }
  if (el.id === "preset") {
    mapPreset(el.value);
    render(false);
  }
  if (["encoding", "delimiter"].includes(el.id)) draft[el.id] = el.value;
  if (el.id === "spreadsheet") draft.spreadsheet = el.checked;
  if (["format", "entity"].includes(el.id)) {
    draft[el.id] = el.value;
    render(false);
  }
  if (el.dataset.prop === "op" || el.dataset.prop === "active") {
    const scroller = el.closest(".scroll");
    const pos = [scroller.scrollLeft, scroller.scrollTop];
    render(false);
    const ref = $('[data-index="' + el.dataset.index + '"][data-prop="' + el.dataset.prop + '"]');
    ref.closest(".scroll").scrollTo(...pos);
    ref.focus({ preventScroll: true });
  }
  if (el.id === "frequency") {
    draft.custom = el.value === "custom";
    draft.expr = draft.custom ? "" : el.value;
    draft.next = "";
    render(false);
    if (draft.expr) perform(checkNext);
  }
});
document.addEventListener("submit", (event) => {
  if (event.target.id !== "profileForm") return;
  event.preventDefault();
  const data = Object.fromEntries(new FormData(event.target));
  data.conn_type = $("#dbKind").value;
  perform(async () => {
    const result = await request("add-profile", data);
    if (!result.ok) {
      $("#profileStatus").textContent = localizedMessage(result.error);
      return;
    }
    await navigate("db");
    notice(tr("Veza je proverena i profil je sačuvan."));
  }, tr("Proveravam konekciju…"));
});
for (const type of ["dragover", "dragleave", "drop"])
  document.addEventListener(type, (event) => {
    event.preventDefault();
    const drop = event.target.closest("#drop");
    if (!drop) return;
    drop.classList.toggle("drag", type === "dragover");
    if (type === "drop") perform(() => upload(event.dataTransfer.files[0]));
  });

function pairScreen() {
  $("#new").hidden = true;
  $("#main").innerHTML = `<form id="pairLogin" class="panel stack"><h1>Symbiosis</h1>
    <p>${tr("Unesi kod sa računara. Klikni na ikonu telefona u Studiju da ga dobiješ.")}</p>
    <label class="field">${tr("Jednokratni kod")}<input id="pairInput" type="text" inputmode="numeric" maxlength="8" pattern="[0-9]{8}" required autocomplete="off"></label>
    <button class="primary">${tr("Poveži")}</button></form>`;
  $("#pairLogin").onsubmit = (e) => {
    e.preventDefault();
    perform(async () => {
      await request("pair-login", $("#pairInput").value, true);
      location.reload();
    });
  };
}
perform(async () => {
  try {
    const token = location.hash.slice(1);
    if (token) {
      history.replaceState(null, "", "/");
      await request("session", token, true);
    }
    await navigate("flow");
  } catch (error) {
    if (location.search === "?pair") return pairScreen();
    $("#main").innerHTML =
      title(
        tr("Otvori lokalnu sesiju"),
        tr("Pokreni Symbiosis Studio i otvori vezu ispisanu u terminalu."),
      ) + `<p class="error">${esc(localizedMessage(error.message))}</p>`;
  }
});
