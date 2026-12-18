"use strict";

const m3Entities = translatedLabels({
  items: "Artikli",
  bom: "Sastavnice",
  warehouses: "Skladišta",
  inventory: "Stanje zaliha",
  work_centers: "Radni centri",
});

function targetHint() {
  if (draft.format === "aml")
    return `<p>${tr("Priprema Part sa akcijom add. Mapiraj item_number i proveri ostala svojstva u svojoj ARAS šemi pre uvoza.")}</p>`;
  if (draft.format !== "m3") return "";
  const target = catalog.erp.infor[draft.entity];
  return `<div class="hint"><strong>${esc(target.m3_program)} · ${esc(target.m3_transaction)}</strong>
  <p>${tr("Obavezno mapiraj")} ${esc(
    target.fields
      .filter((f) => f.required)
      .map((f) => f.name)
      .join(", "),
  )}${tr(". Proveri šifre i ograničenja svoje instalacije pre uvoza. Izvoz pravi lokalni fajl.")}</p>
  <details><summary>${tr("Polja za M3")}</summary>${table(
    [tr("Naziv"), "MI", tr("Dužina")],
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
         ? `${field(tr("Izvor za čitanje"), "erpProfile", profiles, draft.source?.id)}
     <div class="spread">${button("reload", tr("Osveži"))}${button("read-erp", tr("Učitaj kolone"), "next", "primary")}</div>`
         : `<div class="hint"><strong>${catalog.erp_config_error ? tr("Proveri format connectors.json") : tr("Dodaj prvi ERP profil")}</strong>
     <p>${tr("Prilagodi")} <code>examples/connectors.json</code> ${tr("i sačuvaj ga kao")} <code>data/studio/connectors.json</code>${tr(". Koristi promenljive okruženja na serveru za pristupne podatke.")}</p>
     ${button("reload", tr("Osveži profile"))}</div>`
     }
     <small>${tr("SAP RFC i OData, Oracle Fusion, Infor ION, ARAS i REST. Učitavanje kolona čita uzorak sa servera.")}</small>
     <div class="line"></div><h3>${tr("Katalog za mapiranje")}</h3>
     <small>${tr("Proveri predloge prema šemi svoje instalacije. Spisak nije provera veze.")}</small>
     ${Object.entries(groups)
       .map(([key, title]) => {
         const items = Object.entries(catalog.erp[key]);
         return `<details><summary>${title} · ${items.length}</summary><div class="stack reference">${items
           .map(
             ([name, item]) =>
               `<div><strong>${esc(name)}</strong><small>${esc(tr(item.desc))}</small>
         <code>${esc(item.fields?.map((f) => f.name || f).join(", ") || (item.mode === "read" ? tr("Čitanje") : tr("Samo dokumentacija")))}</code></div>`,
           )
           .join("")}</div></details>`;
       })
       .join("")}
  </div>`;
}

const automation = (() => {
  let state = {},
    key = "";
  let bundle = { ids: [], name: null, cron: "" };
  function open(job) {
    bundle = { ids: [...job.plan.jobs], name: job.name, cron: "" };
    key = job.id;
  }
  function composer(plans) {
    const available = activity.jobs.filter((j) => j.plan.format !== "zip" && !bundle.ids.includes(j.id));
    const choices = Object.fromEntries(available.map((j) => [j.id, plans[j.id]]));
    const check = bundle.check;
    return `<section class="panel stack">
      <div class="spread"><h2>${tr("Paket migracije")}</h2><span class="tag">${bundle.ids.length} / 20</span></div>
      <p>${tr("Dodaj sačuvane planove redom kojim ih pripremaš za uvoz. ZIP sadrži rezultate i manifest. Jedna greška zaustavlja ceo paket.")}</p>
      ${available.length && bundle.ids.length < 20 ? `<div class="row">${field(tr("Dodaj sledeći korak"), "bundlePlan", choices, "")}${button("bundle-add", tr("Dodaj"), "plus")}</div>` : ""}
      ${bundle.ids
        .map(
          (id, index) => `<div class="spread"><strong>${index + 1}. ${esc(plans[id])}</strong>
       ${button("bundle-remove", tr("Ukloni"), "", "link", `data-id="${esc(id)}"`)}</div>`,
        )
        .join("")}
      ${
        bundle.ids.length < 2
          ? `<small>${tr("Za paket su potrebna barem dva različita plana.")}</small>`
          : `<div class="grid">
        <label class="field">${tr("Naziv paketa")}<input id="bundleName" maxlength="80" value="${esc(bundle.name ?? tr("Paket migracije"))}"></label>
        <label class="field">${tr("Cron · opciono")}<input id="bundleCron" placeholder="0 8 * * 1-5" value="${esc(bundle.cron)}"></label></div>
        ${
          check
            ? table(
                [tr("Plan"), tr("Fajl"), tr("Redova"), tr("Odbijeno")],
                check.steps.map((s) => [s.name, s.filename, s.rows, s.rejected]),
              )
            : ""
        }
        ${check?.rejected ? `<div class="hint">${esc(check.errors[0].field)} · ${esc(localizedMessage(check.errors[0].message))}</div>` : ""}
        <div class="row">${button("bundle-preview", tr("Proveri paket"), "check")}
        ${check && !check.rejected ? button("bundle-save", tr("Sačuvaj paket"), "jobs") + button("bundle-export", tr("Napravi ZIP"), "box", "primary") : ""}
        ${bundle.file ? download(bundle.file) : ""}</div>`
      }
    </section>`;
  }
  async function edit(action, id) {
    const plan = { format: "zip", jobs: bundle.ids };
    const data = {
      plan,
      cron: bundle.cron,
      name: bundle.name ?? tr("Paket migracije"),
      digest: bundle.check?.digest,
    };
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
        bundle = { ids: [], name: null, cron: "" };
        await navigate("jobs");
        return notice(tr("Paket je sačuvan."));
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
if ($check.rejected -gt 0) { throw "${tr("Provera nije uspela")}" }
$body = @\{ digest = $check.digest } | ConvertTo-Json
Invoke-RestMethod "$url/run" -Method Post -Headers $headers -ContentType "application/json" -Body $body -ErrorAction Stop`;
  }
  function view() {
    const enabled = state.plans.includes(key) && state.configured;
    const plans = Object.fromEntries(activity.jobs.map((j) => [j.id, j.name + " · " + j.id.slice(0, 8)]));
    return `<div class="stack">
    ${title(tr("RPA i ETL"), tr("Poveži sačuvani plan sa lokalnim robotom ili HTTP korakom u UiPath, n8n ili Power Automate Desktop."))}
    ${composer(plans)}
    <div class="split botPanels"><div class="panel stack">
      <div class="spread"><h2>${tr("Pristup planu")}</h2><span class="tag ${enabled ? "" : "warn"}">${enabled ? tr("Odobren") : tr("Isključen")}</span></div>
      ${
        key
          ? `${field(tr("Plan"), "botPlan", plans, key)}
      <small>${tr("ID plana")}</small><code>${key}</code>`
          : `<p>${tr("Prvo proveri podatke i sačuvaj plan u koraku Izvoz. Raspored je opcionalan.")}</p>${button("page", tr("Otvori migracije"), "flow", "", "data-page='flow'")}`
      }
      <div class="line"></div>
      <h3>${tr("1. Odobri plan na serveru")}</h3>
      <p>${tr("Postavi")} <code>SYMBIOSIS_RPA_PLANS</code> ${tr("na odabrane ID vrednosti odvojene zarezom. Pauziranje rasporeda ne ukida RPA pristup.")}</p>
      <h3>${tr("2. Poveži robota")}</h3>
      <p>${tr("Generiši tajni token od najmanje 32 nasumična znaka. Postavi")} <code>SYMBIOSIS_RPA_TOKEN</code> ${tr("u okruženje Studija i robota. Ponovo pokreni Studio.")}</p>
    </div><div class="panel stack">
      <h2>${tr("3. Proveri i pokreni")}</h2>
      <p>${tr("Robot prvo dobija broj zapisa, grešaka i kontrolni zbir. Ako se podaci promene, izvoz se zaustavlja.")}</p>
      ${
        key
          ? `<label class="field">PowerShell<textarea id="botCode" class="codebox" readonly rows="12">${esc(script())}</textarea></label>
      <div class="row">${button("bot-copy", tr("Kopiraj poziv"), "code")}</div>`
          : ""
      }
      <small>${tr("ready · pripremljen fajl u exports")}<br>${tr("skipped · isti rezultat već postoji")}<br>${tr("blocked · ponovi proveru izvora")}</small>
      ${button("page", tr("Pogledaj istoriju"), "history", "", "data-page='history'")}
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
