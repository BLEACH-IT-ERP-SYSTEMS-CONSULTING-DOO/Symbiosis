"use strict";

const assistant = (() => {
  let provider = "local",
    session = {},
    models = {},
    model = "",
    question = "",
    mode = "chat",
    embedding = "",
    controller;
  const selected = new Set();
  const id = () => session.current?.id;
  const ask = (path, data, raw = false) => request("assistant/" + path, data, raw);
  const modes = { chat: "Razgovor", mapping: "Mapiranje", quality: "Kvalitet podataka", code: "Skripte" };
  const cmd = (key, label, symbol = "", value = "", cls = "") =>
    `<button type="button" data-ai="${key}" data-value="${esc(value)}" class="${cls}">${symbol ? icon(symbol) : ""}${esc(label)}</button>`;
  const examples = {
    mapping: "Predloži mapiranje materijala između SAP ECC i Infor LN. Koja polja čine poslovni ključ?",
    quality: "Koje provere treba obaviti pre migracije kupaca iz Oracle ERP-a?",
    code: "Napiši SQL proveru duplih ključeva za tabelu artikala i primer testa.",
  };
  function reset(p) {
    provider = p;
    session = {};
    question = "";
    mode = "chat";
    model = "";
    embedding = "";
    selected.clear();
  }
  function fromPlan(kind) {
    reset("local");
    mode = kind;
    const cols = draft.columns.filter((c) => c.active).map((c) => [c.source, c.target, c.op]);
    question =
      kind === "mapping"
        ? "Proveri ovo mapiranje. Predloži poboljšanja i navedi nepoznanice.\n" + JSON.stringify(cols)
        : "Analiziraj rezultat provere i predloži ispravke.\n" +
          JSON.stringify({
            total: draft.result.total,
            rejected: draft.result.rejected,
            errors: draft.result.errors.slice(0, 15),
          });
    question = question.slice(0, 6000);
  }
  async function load() {
    session = await ask("state" + (id() ? "?id=" + id() : ""));
    models = await ask("models?provider=" + provider);
    const names = models.models.filter((m) => !m.embedding).map((m) => m.name);
    const preferred =
      mode === "code"
        ? names.find((n) => n.includes("coder"))
        : names.find((n) => n.startsWith("llama3.2:3b"));
    if (!names.includes(model))
      model = [session.current?.model, preferred, names[0]].find((n) => names.includes(n)) || "";
    if (!models.models.some((m) => m.name === embedding)) embedding = "";
  }
  function bottom() {
    const node = $("#aiFeed");
    if (node) node.scrollTop = node.scrollHeight;
  }
  function turn(t, i) {
    return `<article class="userBubble"><strong>Ti</strong><div>${esc(t.question)}</div>
      <small>${esc(t.files.join(" · "))}</small></article>
      <article><div class="spread"><strong>${esc(t.model)}</strong>${cmd("copy", "Kopiraj", "", i, "link")}</div>
      <div>${esc(t.answer)}</div>
      ${t.evidence?.length ? `<details class="evidence"><summary>Odlomci poslati modelu · ${t.evidence.length}</summary>${t.evidence.map((e) => `<strong>${esc(e.name)} · ${e.section}</strong><div>${esc(e.text)}</div>`).join("")}</details>` : ""}</article>`;
  }
  function view() {
    const local = provider === "local";
    const names = Object.fromEntries(
      models.models
        .filter((m) => !m.embedding)
        .map((m) => [m.name, m.name + (models.running.includes(m.name) ? " · učitan" : "")]),
    );
    const embeddings = Object.fromEntries(
      models.models.filter((m) => m.embedding).map((m) => [m.name, m.name]),
    );
    const turns = session.turns || [],
      docs = session.documents || [];
    const ready = models.ready && model && (local || models.key);
    return `<div class="stack"><div class="spread">
      ${title("Ollama asistent", "Pregledaj šemu, analiziraj priloge i pripremi skripte. Ti odlučuješ šta će se izvršiti.")}
      ${cmd("new", "Nov razgovor", "plus")}</div>
      <div class="aiGrid"><div class="panel stack aiMain">
        <div class="spread"><div class="tabs">
          <button data-ai="provider" data-value="local" aria-pressed="${local}">Lokalno</button>
          <button data-ai="provider" data-value="cloud" aria-pressed="${!local}">Ollama Cloud</button>
        </div><span class="tag ${ready ? "" : "warn"}">${models.ready ? "Dostupni modeli · " + Object.keys(names).length : "Servis nedostupan"}</span></div>
        <div class="grid">${field("Model", "aiModel", names, model)}${field("Zadatak", "aiMode", modes, mode)}</div>
        ${
          !models.ready
            ? `<div class="hint">${esc(models.error)} ${models.can_start ? cmd("start", "Pokreni lokalnu Ollamu", "play") : cmd("reload", "Pokušaj ponovo")}</div>`
            : !model
              ? '<p class="hint">Nema dostupnog modela za razgovor.</p>'
              : ""
        }
        ${!local ? `<div class="hint">${models.key ? "Slanje u cloud traži potvrdu za svaku poruku." : "Postavi OLLAMA_API_KEY na serveru i restartuj Studio."}</div>` : ""}
        <div id="aiFeed" tabindex="0" aria-label="Razgovor">
          ${
            turns.length
              ? turns.map(turn).join("")
              : `<div class="aiIntro">${tile("ai")}<h2>Šta pripremamo?</h2><p>Počni pitanjem ili izaberi primer.</p>
          <div class="row">${Object.keys(examples)
            .map((k) => cmd("example", modes[k], "", k))
            .join("")}</div></div>`
          }
        </div>
        <form id="aiForm" class="stack">
          <textarea id="aiQuestion" rows="4" maxlength="6000" required aria-label="Poruka" placeholder="Opiši zadatak ili prevuci priloge ovde…">${esc(question)}</textarea>
          ${!local ? `<label class="check"><input type="checkbox" id="consent" required>Odobravam da Ollama Cloud dobije ovu poruku, kontekst razgovora i označene priloge (${selected.size}).</label>` : ""}
          <div class="spread"><label class="btn">${icon("upload")}Dodaj priloge<input id="aiFiles" type="file" hidden multiple></label>
          <small>Ctrl + Enter</small><button class="primary" type="submit" ${ready ? "" : "disabled"}>Pošalji ${icon("next")}</button></div>
        </form>
        <div id="aiProgress" class="spread" hidden><div role="status">Odgovor je u toku…</div>${cmd("stop", "Zaustavi", "pause")}</div>
      </div>
      <div class="stack">
        <section class="panel stack">
          <div class="spread"><h2>Prilozi</h2><span class="tag">${docs.length} / 8</span></div>
          <small>Tekst, kod, CSV, JSON, XML, PDF, DOCX, XLSX, PPTX i slike. Do 12 MiB po fajlu i 32 MiB ukupno.</small>
          ${docs
            .map(
              (
                d,
              ) => `<div class="aiDoc"><label class="check"><input type="checkbox" data-include="${d.id}" ${selected.has(d.id) ? "checked" : ""}>
            <span>${esc(d.name)}<small>${d.kind === "text" ? d.chars + " znakova" : "Slika"} · ${Math.ceil(d.size / 1024)} KiB</small></span></label>
            ${cmd("remove", "Ukloni", "", d.id, "link")}</div>`,
            )
            .join("")}
          ${local ? field("Pretraga označenih priloga", "aiEmbedding", { "": "Sav tekst do 12.000 znakova", ...embeddings }, embedding) : ""}
          <small>${embedding ? "Lokalni embedding model bira do šest odlomaka za odgovor." : "Model dobija samo označene priloge, poruke i kontekst ovog razgovora."}</small>
        </section>
        <section class="panel stack"><div class="spread"><h2>Razgovori</h2>${cmd("reload", "Osveži", "", "", "link")}</div>
          <div class="threadList">${
            session.chats
              .filter((c) => c.provider === provider)
              .map((c) => cmd("open", c.title, "ai", c.id, c.id === id() ? "active" : ""))
              .join("") || "<small>Nema sačuvanih razgovora.</small>"
          }</div>
          ${id() ? cmd("delete", "Obriši razgovor i priloge") : ""}
          <small>Istorija ostaje lokalno. Ne unosi lozinke ili pristupne ključeve.</small>
        </section>
      </div></div></div>`;
  }
  async function ensure() {
    if (!id()) session = await ask("new", { provider });
  }
  async function attach(files) {
    if (!files.length || controller) return;
    await ensure();
    try {
      for (const f of files) {
        if (f.size > 12 * 1024 * 1024) throw Error("Prilog je veći od 12 MiB.");
        const before = new Set(session.documents.map((d) => d.id));
        session = await ask("upload?id=" + id() + "&name=" + encodeURIComponent(f.name), f, true);
        const doc = session.documents.find((d) => !before.has(d.id));
        if (provider === "local") selected.add(doc.id);
      }
    } finally {
      render(false);
    }
  }
  async function action(el) {
    const { ai, value } = el.dataset;
    if (controller) {
      if (ai === "stop") controller.abort();
      return;
    }
    switch (ai) {
      case "start":
        await ask("start", {});
        break;
      case "provider":
        if (provider === value) return;
        reset(value);
        break;
      case "new":
        reset(provider);
        break;
      case "open":
        reset(provider);
        session = await ask("state?id=" + value);
        break;
      case "remove":
        session = await ask("delete", { id: id(), document: value });
        selected.delete(value);
        break;
      case "delete":
        if (!confirm("Obriši ovaj razgovor i sve njegove priloge sa računara?")) return;
        await ask("delete", { id: id() });
        reset(provider);
        break;
      case "copy":
        await navigator.clipboard.writeText(session.turns[Number(value)].answer);
        return notice("Kopirano.");
      case "example":
        question = examples[value];
        mode = value;
        render(false);
        $("#aiQuestion").focus();
        return;
    }
    await load();
    render(false);
  }
  async function send() {
    if (controller || working || !question.trim()) return;
    const payload = {
      provider,
      model,
      mode,
      question,
      embedding,
      documents: [...selected],
      consent: $("#consent")?.checked === true,
    };
    controller = new AbortController();
    $(".aiIntro")?.remove();
    const bubble = document.createElement("article");
    bubble.className = "userBubble";
    bubble.innerHTML = `<strong>Ti</strong><div>${esc(question)}</div>`;
    $("#aiFeed").append(bubble);
    const output = document.createElement("article");
    const header = document.createElement("strong");
    header.textContent = model;
    const content = document.createElement("div");
    output.append(header, content);
    $("#aiFeed").append(output);
    bottom();
    $("#aiForm").hidden = true;
    $("#aiProgress").hidden = false;
    const locked = document.querySelectorAll(
      ".rail, header, .aiGrid .panel:not(.aiMain), .aiMain > .spread:not(#aiProgress), .aiMain > .grid, [data-ai=new]",
    );
    locked.forEach((e) => (e.inert = true));
    try {
      await ensure();
      payload.id = id();
      const res = await fetch("/studio/assistant/ask", {
        method: "POST",
        signal: controller.signal,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!res.ok) throw Error("Proveri lokalnu sesiju i vezu.");
      const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
      let pending = "",
        complete = false;
      while (true) {
        const part = await reader.read();
        if (part.done) break;
        const lines = (pending + part.value).split("\n");
        pending = lines.pop();
        for (const line of lines.filter(Boolean)) {
          const event = JSON.parse(line);
          if (event.error) throw Error(event.error);
          if (event.delta) content.append(document.createTextNode(event.delta));
          if (event.done) complete = true;
        }
        bottom();
      }
      if (!complete) throw Error("Odgovor je prekinut.");
      question = "";
      session = await ask("state?id=" + id());
    } catch (e) {
      notice(e.name === "AbortError" ? "Odgovor je zaustavljen." : e.message, true);
    } finally {
      controller = null;
      locked.forEach((e) => (e.inert = false));
      render(false);
    }
  }
  document.addEventListener("submit", (e) => {
    if (e.target.id === "aiForm") {
      e.preventDefault();
      send();
    }
  });
  document.addEventListener("click", (e) => {
    const el = e.target.closest("[data-ai]");
    if (el) perform(() => action(el));
  });
  document.addEventListener("input", (e) => {
    if (e.target.id === "aiQuestion") {
      question = e.target.value;
      if ($("#consent")) $("#consent").checked = false;
    }
  });
  document.addEventListener("keydown", (e) => {
    if (e.target.id === "aiQuestion" && e.ctrlKey && e.key === "Enter") {
      e.preventDefault();
      $("#aiForm").requestSubmit();
    }
  });
  document.addEventListener("change", (e) => {
    const el = e.target;
    if (["aiModel", "aiMode"].includes(el.id) && $("#consent")) $("#consent").checked = false;
    if (el.id === "aiModel") model = el.value;
    if (el.id === "aiMode") mode = el.value;
    if (el.id === "aiEmbedding") {
      embedding = el.value;
      render(false);
    }
    if (el.id === "aiFiles") {
      const files = Array.from(el.files);
      el.value = "";
      perform(() => attach(files));
    }
    if (el.dataset.include) {
      if (el.checked) selected.add(el.dataset.include);
      else selected.delete(el.dataset.include);
      render(false);
    }
  });
  document.addEventListener("drop", (e) => {
    if (page === "ai" && e.target.closest(".aiGrid"))
      perform(() => attach(Array.from(e.dataTransfer.files)));
  });
  function fromCode(language, source) {
    reset("local");
    mode = "code";
    question = "Pregledaj " + language + " skriptu i predloži provere i poboljšanja.\n" + source;
  }
  return { view, load, bottom, fromPlan, fromCode };
})();
