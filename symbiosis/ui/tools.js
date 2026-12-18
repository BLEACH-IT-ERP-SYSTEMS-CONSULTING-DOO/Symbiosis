"use strict";

const m3Entities = {
  items: "Artikli",
  bom: "Sastavnice",
  warehouses: "Skladišta",
  inventory: "Stanje zaliha",
  work_centers: "Radni centri",
};

function targetHint() {
  if (draft.format === "aml")
    return "<p>Priprema Part sa akcijom add. Mapiraj item_number i proveri ostala svojstva u svojoj ARAS šemi pre uvoza.</p>";
  if (draft.format !== "m3") return "";
  const target = catalog.erp.infor[draft.entity];
  return `<div class="hint"><strong>${esc(target.m3_program)} · ${esc(target.m3_transaction)}</strong>
  <p>Obavezno mapiraj ${esc(
    target.fields
      .filter((f) => f.required)
      .map((f) => f.name)
      .join(", "),
  )}. Proveri šifre i ograničenja svoje instalacije pre uvoza. Izvoz pravi lokalni fajl.</p>
  <details><summary>Polja za M3</summary>${table(
    ["Naziv", "MI", "Dužina"],
    target.fields.map((f) => [f.name, f.m3, f.len]),
  )}</details></div>`;
}

function erpView() {
  const profiles = Object.fromEntries(
    Object.entries(catalog.erp_profiles).map(([k, v]) => [k, k + " · " + v]),
  );
  const groups = { sap: "SAP ECC", oracle: "Oracle EBS", infor: "Infor LN / M3", bapi: "SAP BAPI / RFC" };
  return `<div class="stack">
     ${
       Object.keys(profiles).length
         ? `${field("Izvor za čitanje", "erpProfile", profiles, draft.source?.id)}
     <div class="spread">${button("reload", "Osveži")}${button("read-erp", "Učitaj kolone", "next", "primary")}</div>`
         : `<div class="hint"><strong>${catalog.erp_config_error ? "Proveri format connectors.json" : "Dodaj prvi ERP profil"}</strong>
     <p>Prilagodi <code>examples/connectors.json</code> i sačuvaj ga kao <code>data/studio/connectors.json</code>. Koristi promenljive okruženja na serveru za pristupne podatke.</p>
     ${button("reload", "Osveži profile")}</div>`
     }
     <small>SAP RFC i OData, Oracle Fusion, Infor ION, ARAS i REST. Učitavanje kolona čita uzorak sa servera.</small>
     <div class="line"></div><h3>Katalog za mapiranje</h3>
     <small>Proveri predloge prema šemi svoje instalacije. Spisak nije provera veze.</small>
     ${Object.entries(groups)
       .map(([key, title]) => {
         const items = Object.entries(catalog.erp[key]);
         return `<details><summary>${title} · ${items.length}</summary><div class="stack reference">${items
           .map(
             ([name, item]) =>
               `<div><strong>${esc(name)}</strong><small>${esc(item.desc)}</small>
         <code>${esc(item.fields?.map((f) => f.name || f).join(", ") || (item.mode === "read" ? "Čitanje" : "Samo dokumentacija"))}</code></div>`,
           )
           .join("")}</div></details>`;
       })
       .join("")}
  </div>`;
}

const automation = (() => {
  let state = {},
    key = "";
  let bundle = { ids: [], name: "Paket migracije", cron: "" };
  function open(job) {
    bundle = { ids: [...job.plan.jobs], name: job.name, cron: "" };
    key = job.id;
  }
  function composer(plans) {
    const available = activity.jobs.filter((j) => j.plan.format !== "zip" && !bundle.ids.includes(j.id));
    const choices = Object.fromEntries(available.map((j) => [j.id, plans[j.id]]));
    const check = bundle.check;
    return `<section class="panel stack">
      <div class="spread"><h2>Paket migracije</h2><span class="tag">${bundle.ids.length} / 20</span></div>
      <p>Dodaj sačuvane planove redom kojim ih pripremaš za uvoz. ZIP sadrži rezultate i manifest. Jedna greška zaustavlja ceo paket.</p>
      ${available.length && bundle.ids.length < 20 ? `<div class="row">${field("Dodaj sledeći korak", "bundlePlan", choices, "")}${button("bundle-add", "Dodaj", "plus")}</div>` : ""}
      ${bundle.ids
        .map(
          (id, index) => `<div class="spread"><strong>${index + 1}. ${esc(plans[id])}</strong>
       ${button("bundle-remove", "Ukloni", "", "link", `data-id="${esc(id)}"`)}</div>`,
        )
        .join("")}
      ${
        bundle.ids.length < 2
          ? "<small>Za paket su potrebna barem dva različita plana.</small>"
          : `<div class="grid">
        <label class="field">Naziv paketa<input id="bundleName" maxlength="80" value="${esc(bundle.name)}"></label>
        <label class="field">Cron · opciono<input id="bundleCron" placeholder="0 8 * * 1-5" value="${esc(bundle.cron)}"></label></div>
        ${
          check
            ? table(
                ["Plan", "Fajl", "Redova", "Odbijeno"],
                check.steps.map((s) => [s.name, s.filename, s.rows, s.rejected]),
              )
            : ""
        }
        ${check?.rejected ? `<div class="hint">${esc(check.errors[0].field)} · ${esc(check.errors[0].message)}</div>` : ""}
        <div class="row">${button("bundle-preview", "Proveri paket", "check")}
        ${check && !check.rejected ? button("bundle-save", "Sačuvaj paket", "jobs") + button("bundle-export", "Napravi ZIP", "box", "primary") : ""}
        ${bundle.file ? download(bundle.file) : ""}</div>`
      }
    </section>`;
  }
  async function edit(action, id) {
    const plan = { format: "zip", jobs: bundle.ids };
    const data = { plan, cron: bundle.cron, name: bundle.name, digest: bundle.check?.digest };
    switch (action) {
      case "bundle-add":
        bundle.ids.push($("#bundlePlan").value);
        break;
      case "bundle-remove":
        bundle.ids = bundle.ids.filter((k) => k !== id);
        break;
      case "bundle-preview":
        bundle.check = await request("preview", { plan });
        bundle.file = "";
        return render(false);
      case "bundle-save": {
        const saved = await request("save", data);
        key = saved.id;
        bundle = { ids: [], name: "Paket migracije", cron: "" };
        await navigate("jobs");
        return notice("Paket je sačuvan.");
      }
      case "bundle-export": {
        const result = await request("export", data);
        if (result.status !== "ready") throw Error(result.note);
        bundle.file = result.filename;
        return render(false);
      }
    }
    bundle.check = null;
    bundle.file = "";
    render(false);
  }
  document.addEventListener("input", (e) => {
    if (e.target.id === "bundleName") bundle.name = e.target.value;
    if (e.target.id === "bundleCron") bundle.cron = e.target.value;
  });
  async function load() {
    state = await request("automation");
    if (!activity.jobs.some((j) => j.id === key)) key = activity.jobs[0]?.id || "";
  }
  function script() {
    return `$url = "${location.origin}/automation/v1/plans/${key}"
$headers = @\{ Authorization = "Bearer $env:SYMBIOSIS_RPA_TOKEN" }
$check = Invoke-RestMethod "$url/preview" -Method Post -Headers $headers -ContentType "application/json" -Body '{}' -ErrorAction Stop
if ($check.rejected -gt 0) { throw "Provera nije uspela" }
$body = @\{ digest = $check.digest } | ConvertTo-Json
Invoke-RestMethod "$url/run" -Method Post -Headers $headers -ContentType "application/json" -Body $body -ErrorAction Stop`;
  }
  function view() {
    const enabled = state.plans.includes(key) && state.configured;
    const plans = Object.fromEntries(activity.jobs.map((j) => [j.id, j.name + " · " + j.id.slice(0, 8)]));
    return `<div class="stack">
    ${title("RPA i ETL", "Poveži sačuvani plan sa lokalnim robotom ili HTTP korakom u UiPath, n8n ili Power Automate Desktop.")}
    ${composer(plans)}
    <div class="split botPanels"><div class="panel stack">
      <div class="spread"><h2>Pristup planu</h2><span class="tag ${enabled ? "" : "warn"}">${enabled ? "Odobren" : "Isključen"}</span></div>
      ${
        key
          ? `${field("Plan", "botPlan", plans, key)}
      <small>ID plana</small><code>${key}</code>`
          : `<p>Prvo proveri podatke i sačuvaj plan u koraku Izvoz. Raspored je opcionalan.</p>${button("page", "Otvori migracije", "flow", "", "data-page='flow'")}`
      }
      <div class="line"></div>
      <h3>1. Odobri plan na serveru</h3>
      <p>Postavi <code>SYMBIOSIS_RPA_PLANS</code> na odabrane ID vrednosti odvojene zarezom. Pauziranje rasporeda ne ukida RPA pristup.</p>
      <h3>2. Poveži robota</h3>
      <p>Generiši tajni token od najmanje 32 nasumična znaka. Postavi <code>SYMBIOSIS_RPA_TOKEN</code> u okruženje Studija i robota. Ponovo pokreni Studio.</p>
    </div><div class="panel stack">
      <h2>3. Proveri i pokreni</h2>
      <p>Robot prvo dobija broj zapisa, grešaka i kontrolni zbir. Ako se podaci promene, izvoz se zaustavlja.</p>
      ${
        key
          ? `<label class="field">PowerShell<textarea id="botCode" class="codebox" readonly rows="12">${esc(script())}</textarea></label>
      <div class="row">${button("bot-copy", "Kopiraj poziv", "code")}</div>`
          : ""
      }
      <small>ready · pripremljen fajl u exports<br>skipped · isti rezultat već postoji<br>blocked · ponovi proveru izvora</small>
      ${button("page", "Pogledaj istoriju", "history", "", "data-page='history'")}
    </div></div></div>`;
  }
  document.addEventListener("change", (e) => {
    if (e.target.id === "botPlan") {
      key = e.target.value;
      render(false);
    }
  });
  return { load, view, open, edit };
})();
