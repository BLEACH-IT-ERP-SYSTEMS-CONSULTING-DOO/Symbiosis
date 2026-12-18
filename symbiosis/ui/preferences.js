"use strict";
const StudioLanguage = (() => {
  const root = document.documentElement;
  function read(key) {
    try {
      return localStorage.getItem(key);
    } catch {
      return null;
    }
  }
  function write(key, value) {
    try {
      localStorage.setItem(key, value);
    } catch {
      /* private session */
    }
  }
  let language = read("symbiosis_lang") === "en" ? "en" : "sr";
  let theme = read("symbiosis_theme") === "dark" ? "dark" : "light";
  const text = (value) => (language === "en" ? studioEnglish[value] : studioSerbian[value]) ?? value;
  const locale = () => (language === "sr" ? "sr-Latn-RS" : "en-GB");
  function apply() {
    root.lang = locale();
    root.dataset.theme = theme;
    const dark = theme === "dark";
    document
      .querySelector('meta[name="theme-color"]')
      ?.setAttribute("content", dark ? "#0d1924" : "#f5f8fb");
    document
      .querySelectorAll("[data-text]")
      .forEach((node) => (node.textContent = text(node.dataset.text)));
    document
      .querySelectorAll("[data-aria]")
      .forEach((node) => node.setAttribute("aria-label", text(node.dataset.aria)));
    document.querySelectorAll("[data-choice]").forEach((node) => {
      node.setAttribute("aria-pressed", String(node.dataset.choice === language));
    });
    const btn = document.querySelector("#studioTheme");
    if (btn) {
      btn.title = text(dark ? "Svetla tema" : "Tamna tema");
      btn.setAttribute("aria-label", btn.title);
      btn.setAttribute("aria-pressed", String(dark));
      btn.innerHTML =
        '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="' +
        (dark
          ? "M12 1v3m0 16v3M1 12h3m16 0h3M4 4l2 2m12 12 2 2M4 20l2-2M18 6l2-2M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0"
          : "M21 14A9 9 0 0 1 10 3a9.1 9.1 0 1 0 11 11Z") +
        '"/></svg>';
    }
  }
  function change(next) {
    const changed = language !== next;
    language = next;
    write("symbiosis_lang", language);
    write("symbiosis_mp_lang", language);
    apply();
    if (changed) window.dispatchEvent(new CustomEvent("studio-language", { detail: language }));
  }
  apply();
  document.addEventListener("DOMContentLoaded", () => {
    const node = document.querySelector("#studioPreferences");
    if (!node) return;
    node.innerHTML =
      '<div class="languagePair" role="group" data-aria="Promeni jezik"><button type="button" lang="en" data-choice="en" aria-label="English">EN</button><button type="button" lang="sr-Latn" data-choice="sr" aria-label="Srpski">RS</button></div><button type="button" id="studioTheme"></button>';
    node.addEventListener("click", (event) => {
      const button = event.target.closest("button");
      if (!button) return;
      if (button.dataset.choice) change(button.dataset.choice);
      if (button.id === "studioTheme") {
        theme = theme === "light" ? "dark" : "light";
        write("symbiosis_theme", theme);
        apply();
      }
    });
    apply();
  });
  window.addEventListener("storage", (event) => {
    if (event.key === "symbiosis_theme") {
      theme = event.newValue === "dark" ? "dark" : "light";
      apply();
    }
    if (event.key === "symbiosis_lang") change(event.newValue === "en" ? "en" : "sr");
  });
  return { text, locale, language: () => language, change };
})();
const tr = StudioLanguage.text;
function translatedLabels(source) {
  return Object.defineProperties(
    {},
    Object.fromEntries(
      Object.entries(source).map(([key, value]) => [key, { get: () => tr(value), enumerable: true }]),
    ),
  );
}

function localizedMessage(message) {
  if (!message || typeof message !== "string") return message;
  if (tr(message) !== message) return tr(message);
  if (StudioLanguage.language() === "sr") {
    const failure = message.match(/^(\d+) rejected\. #(\d+) (.+?) · (.*)$/);
    if (failure)
      return (
        "Odbijeno " +
        failure[1] +
        ". #" +
        failure[2] +
        " " +
        failure[3] +
        " · " +
        localizedMessage(failure[4])
      );
    const fields = message.match(/^Expected (\d+) fields, found (\d+)$/);
    if (fields) return "Očekivano polja " + fields[1] + ", pronađeno " + fields[2];
    for (const key of [
      "Missing or incomplete driver:",
      "Duplicate of record",
      "JSON schema changed at record",
      "Expected Content-Length up to",
      "Cron field outside",
      "Expected 1–",
    ]) {
      if (message.startsWith(key)) return tr(key) + message.slice(key.length);
    }
  } else {
    return message
      .replace(/^Obavezna M3 polja:/, "Required M3 fields:")
      .replace(
        /^Nepoznato M3 polje (.*?)\. Proveri šablon za /,
        "Unknown M3 field $1. Check the template for ",
      )
      .replace(/^Najviše (\d+) znakova\./, "Up to $1 characters.")
      .replace("Proveri model i podržane priloge.", "Check the model and supported attachments.")
      .replace("Proveri adresu i ovlašćenja.", "Check the address and permissions.")
      .replace("page_size mora biti između 1 i 2000.", "page_size must be between 1 and 2000.");
  }
  return message;
}
