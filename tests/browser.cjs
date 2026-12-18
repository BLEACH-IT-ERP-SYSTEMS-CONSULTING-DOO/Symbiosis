// Optional smoke test. Pass a fresh Studio URL for an isolated test data directory.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");

async function run(browser) {
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.setDefaultTimeout(8000);
  const click = (action) =>
    page
      .locator('[data-action="' + action + '"]')
      .first()
      .click();
  const snapshot = async (name) => {
    if (process.env.STUDIO_SCREENSHOTS)
      await page.screenshot({
        path: process.env.STUDIO_SCREENSHOTS + "/" + name + ".png",
        fullPage: true,
        animations: "disabled",
      });
  };
  const address = new URL(process.env.STUDIO_TEST_URL);
  assert.equal(address.hostname, "127.0.0.1");
  const privateEndpoint = address.origin + "/studio/catalog";
  assert.equal((await page.request.get(privateEndpoint)).status(), 401);
  await page.goto(address.href);
  const manifest = await (await page.request.get(address.origin + "/app.webmanifest")).json();
  for (const icon of manifest.icons) {
    const asset = await page.request.get(address.origin + icon.src);
    assert(asset.ok());
    if (icon.type === "image/png")
      assert.equal((await asset.body()).readUInt32BE(16), parseInt(icon.sizes, 10));
  }
  await page.waitForSelector("#drop");
  assert.equal(
    (
      await page.request.get(privateEndpoint, { headers: { Origin: "https://example.invalid" } })
    ).status(),
    403,
  );
  await page.waitForTimeout(300);
  await snapshot("source");
  const phone = await browser.newContext({ viewport: { width: 390, height: 844 } });
  const mobile = await phone.newPage();
  mobile.setDefaultTimeout(9000);
  const pairing = await page.request.post(address.origin + "/studio/pair", { data: {} });
  assert(pairing.ok());
  const { code } = await pairing.json();
  await mobile.goto(address.origin + "/?pair");
  await mobile.fill("#pairInput", code);
  await mobile.click("#pairLogin button");
  await mobile.locator("#drop").waitFor();
  assert((await (await mobile.request.get(privateEndpoint)).json()).mobile);
  assert.equal(
    (await mobile.request.post(address.origin + "/studio/pair-login", { data: code })).status(),
    403,
  );
  for (const path of ["/studio/pair", "/classic", "/erp", "/studio/scripts/run"]) {
    assert.equal((await mobile.request.post(address.origin + path, { data: {} })).status(), 403);
  }
  assert((await page.request.post(address.origin + "/studio/unpair", { data: {} })).ok());
  assert.equal((await mobile.request.get(privateEndpoint)).status(), 401);
  await phone.close();
  const language = (value) => page.locator('[data-choice="' + value + '"]').click();
  await language("en");
  await page.getByText("Where is your data?").waitFor();
  await page.locator("#studioTheme").click();
  await page.reload();
  await page.waitForSelector("#drop");
  assert.equal(await page.locator("html").getAttribute("data-theme"), "dark");
  assert.equal(await page.locator("html").getAttribute("lang"), "en-GB");
  await snapshot("english-dark");
  await page.locator("#studioTheme").click();
  await language("sr");
  await click("erp");
  await page.getByText("Dodaj prvi ERP profil").waitFor();
  await click("file");
  await page.setViewportSize({ width: 390, height: 844 });
  await snapshot("mobile");
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  await page.locator('[data-file="checks.csv"]').click();
  await click("preview");
  await page.waitForSelector(".summary .bad");
  assert.equal(await page.locator(".summary .bad b").textContent(), "3");
  await language("en");
  await page.getByText("Export blocked").waitFor();
  await page
    .getByText(/Duplicate of record/)
    .first()
    .waitFor();
  await language("sr");
  assert.equal(await page.locator('[data-action="advance"]').count(), 0);
  await click("new");
  await page.locator("dialog button[value=confirm]").click();
  await page.setViewportSize({ width: 1440, height: 900 });
  await click("example");
  await page.waitForSelector("#preset");
  await page.waitForTimeout(300);
  await snapshot("map");
  await click("preview");
  await click("advance");
  await click("export");
  const link = page.locator("a[download]");
  await link.waitFor();
  const response = await page.request.get(await link.evaluate((a) => a.href));
  assert(response.ok());
  assert((await response.text()).includes("000000000000001204"));
  await page.selectOption("#frequency", "0 8 * * 1-5");
  await page.waitForSelector("#next:not(:empty)");
  await click("save");
  await click("toggle");
  await page.getByText("Aktiviraj", { exact: true }).waitFor();
  await page.locator('[data-page="automation"]').first().click();
  await page.locator("#botCode").waitFor();
  assert((await page.inputValue("#botCode")).includes("@{ digest = $check.digest }"));
  await snapshot("rpa");
  await page.locator('[data-page="code"]').first().click();
  await page.fill("#scriptName", "Quick test");
  await language("en");
  assert.equal(await page.inputValue("#scriptName"), "Quick test");
  await language("sr");
  await page.selectOption("#scriptLanguage", "sql");
  await page.click('[data-script="example"]');
  await page.click('[data-script="save"]');
  await page.getByText("Verzija 1", { exact: true }).waitFor();
  page.once("dialog", (d) => d.accept());
  await page.click('[data-script="run"]');
  await page.locator("#scriptOutput").waitFor();
  assert((await page.textContent("#scriptOutput")).includes("000823"));
  await page.locator('[data-page="ai"]').click();
  await page.setInputFiles("#aiFiles", {
    name: "units.csv",
    mimeType: "text/csv",
    buffer: Buffer.from("code,unit\n000823,KG"),
  });
  await page.locator(".aiDoc").waitFor();
  await page.fill("#aiQuestion", "Koja je jedinica mere za šifru iz tabele?");
  await page.click("#aiForm button[type=submit]");
  await page.getByText("Merna jedinica je KG.", { exact: true }).waitFor();
  await page.locator(".evidence summary").click();
  await page.getByText(/000823,KG/).waitFor();
  await page.waitForTimeout(300);
  await snapshot("assistant");
  await page.setViewportSize({ width: 390, height: 844 });
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  await snapshot("assistant-mobile");
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.click('[data-ai="provider"][data-value="cloud"]');
  await page.locator("#consent").waitFor();
  assert.equal(await page.locator(".aiDoc").count(), 0);
  assert.equal(await page.locator("#consent").isChecked(), false);
  await page.locator('[data-page="history"]').click();
  await page.locator("a[download]").waitFor();
  await page.locator('[data-page="db"]').click();
  await page.getByText("Lokalni drajveri").waitFor();
  await click("probe");
  await page.getByText(/Upit uspešan/).waitFor();
  await page.getByText("Dodaj proverenu konekciju").click();
  await page.fill("#profileForm input[name=name]", "Local fixture");
  await page.fill("#dbPath", process.env.STUDIO_TEST_DB);
  await page.click("#profileForm button");
  await page.getByText("Local fixture", { exact: true }).waitFor();
  await page.locator('[data-page="flow"]').click();
  await click("database");
  await page.fill("#table", "materials");
  await click("read");
  await click("preview");
  await page.getByText("000239", { exact: true }).waitFor();
  await click("new");
  await page.locator("dialog button[value=confirm]").click();
  await page.setInputFiles("#upload", {
    name: "orders.csv",
    mimeType: "text/csv",
    buffer: Buffer.from("CODE,UNIT\n0001,EA\n0002,KG\n"),
  });
  await page.locator("select[data-prop=op]").last().selectOption("lookup");
  await page.locator("[data-prop=lookup]").fill('{"EA":"PCE","KG":"KGM"}');
  await click("preview");
  await page.getByText("PCE", { exact: true }).waitFor();
  await click("advance");
  await click("save");
  await page.locator('[data-action="open"]').first().waitFor();
  await page.locator('[data-page="automation"]').first().click();
  await click("bundle-add");
  await click("bundle-add");
  await click("bundle-preview");
  await click("bundle-export");
  await page.locator('a[download][href$=".zip"]').waitFor();
  await snapshot("bundle");
  await click("bundle-save");
  await page.getByText("2 koraka → ZIP", { exact: true }).waitFor();
  await click("open");
  await page.locator("#bundleName").waitFor();
  assert.equal(await page.inputValue("#bundleName"), "Paket migracije");
  if (await page.locator('a[href="/classic"]').count()) {
    for (const route of ["/erp", "/classic"]) {
      const popup = await page.context().newPage();
      popup.on("pageerror", (err) => errors.push(route + " " + err.message));
      popup.setDefaultTimeout(9000);
      await popup.goto(address.origin + route);
      await popup.locator("#studioTheme").waitFor();
      assert(!(await popup.locator("body").textContent()).includes("Agentic build"));
      await popup.locator('[data-choice="en"]').click();
      await popup.locator("#studioTheme").click();
      await popup.waitForTimeout(500);
      if (process.env.STUDIO_SCREENSHOTS)
        await popup.screenshot({ path: process.env.STUDIO_SCREENSHOTS + route + ".png" });
      await popup.locator('[data-choice="sr"]').click();
      await popup.locator("#studioTheme").click();
      await popup.waitForTimeout(400);
      if (route === "/classic") {
        await popup.getByText("Izaberi sistem za migraciju", { exact: true }).first().waitFor();
        assert.equal(await popup.locator(".ws-st.ok").first().textContent(), "1 konekcija");
      } else {
        const blank = popup.locator(".irec:empty").first();
        assert.match(
          await blank.evaluate((el) => getComputedStyle(el, "::before").content),
          /još nema zapisa/,
        );
      }
      if (process.env.STUDIO_SCREENSHOTS)
        await popup.screenshot({ path: process.env.STUDIO_SCREENSHOTS + route + "-sr.png" });
      if (route === "/erp")
        await popup.getByText("Učitaj tabelu", { exact: true }).first().waitFor({ state: "attached" });
      await popup.close();
    }
    for (const path of ["/classic", "/erp", "/app.js", "/api/scripts"]) {
      const result = await page.request.get(new URL(path, page.url()).href);
      assert(result.ok(), path + " " + result.status());
      console.log(path, (await result.body()).length);
    }
  }
  assert.deepEqual(errors, []);
  console.log("Browser workflow passed");
}

(async () => {
  const browser = await chromium.launch({ headless: true, channel: "msedge" });
  try {
    await run(browser);
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
