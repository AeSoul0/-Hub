// @file desktop/ui/update.js
// @description The update window (update.html): the download's progress, then the installation.
//
// main.rs calls window.aehubUpdate.show(state) with what update_progress.rs
// builds: {stage: "downloading", version, downloaded, total, percent} or
// {stage: "installing", version, asksPassword}. total and percent are null
// when the server does not say the size: the bar then moves instead of
// staying at 0%. The page has no Tauri IPC: it only shows.
//
// Italian when the system is in Italian, English otherwise.
(function () {
  "use strict";

  var TEXT = {
    en: {
      title: "Updating ÆHub to {v}",
      preparing: "Preparing the download…",
      downloading: "Downloading the update… {p}% ({d} of {t})",
      downloadingUnknown: "Downloading the update… {d}",
      installing: "Installing the update…",
      password: "Installing the update… enter your password if the system asks for it.",
      note: "Do not turn off the computer. ÆHub restarts by itself when it is done.",
    },
    it: {
      title: "Aggiornamento di ÆHub alla {v}",
      preparing: "Preparazione del download…",
      downloading: "Download dell'aggiornamento… {p}% ({d} di {t})",
      downloadingUnknown: "Download dell'aggiornamento… {d}",
      installing: "Installazione dell'aggiornamento…",
      password: "Installazione dell'aggiornamento… inserisci la password se il sistema la chiede.",
      note: "Non spegnere il computer. ÆHub si riavvia da solo quando ha finito.",
    },
  };

  function language() {
    var tag = (navigator.languages && navigator.languages[0]) || navigator.language || "";
    return /^it\b/i.test(tag) ? "it" : "en";
  }

  function fill(template, values) {
    return template.replace(/\{(\w)\}/g, function (_, key) {
      return values[key] === undefined ? "" : String(values[key]);
    });
  }

  // Bytes as MB with one decimal, in the language's own format (12,3 MB in Italian).
  function size(bytes, lang) {
    var mb = Math.max(0, Number(bytes) || 0) / (1024 * 1024);
    return mb.toLocaleString(lang === "it" ? "it-IT" : "en-US", {
      minimumFractionDigits: 1,
      maximumFractionDigits: 1,
    }) + "\u00a0MB"; // never "49,6" on one line and "MB" on the next
  }

  function element(id) {
    return document.getElementById(id);
  }

  function show(state) {
    if (!state || typeof state !== "object") return;
    if (state.stage !== "downloading" && state.stage !== "installing") return;
    var lang = language();
    var text = TEXT[lang];
    var track = element("track");
    var bar = element("bar");
    var status = element("status");
    var version = typeof state.version === "string" ? state.version : "";

    document.documentElement.lang = lang;
    if (version) element("title").textContent = fill(text.title, { v: version });
    element("note").textContent = text.note;

    var percent = typeof state.percent === "number" && isFinite(state.percent)
      ? Math.min(100, Math.max(0, Math.floor(state.percent)))
      : null;

    if (state.stage === "downloading" && percent !== null) {
      track.classList.remove("busy");
      bar.style.width = percent + "%";
      track.setAttribute("aria-valuenow", String(percent));
      status.textContent = fill(text.downloading, {
        p: percent,
        d: size(state.downloaded, lang),
        t: size(state.total, lang),
      });
    } else if (state.stage === "downloading") {
      track.classList.add("busy");
      bar.style.width = "";
      track.removeAttribute("aria-valuenow");
      status.textContent = fill(text.downloadingUnknown, { d: size(state.downloaded, lang) });
    } else if (state.stage === "installing") {
      track.classList.add("busy");
      bar.style.width = "";
      track.removeAttribute("aria-valuenow");
      status.textContent = state.asksPassword ? text.password : text.installing;
    }
  }

  function start() {
    var text = TEXT[language()];
    document.documentElement.lang = language();
    element("status").textContent = text.preparing;
    element("note").textContent = text.note;
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start);
  } else {
    start();
  }

  Object.defineProperty(window, "aehubUpdate", { value: Object.freeze({ show: show }) });
})();
