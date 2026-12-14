// @file desktop/ui/update.js
// @description The update window (update.html): the offer, the download's progress, the installation, a message.
//
// main.rs calls window.aehubUpdate.show(state) with what update_progress.rs
// builds:
// - {stage: "offer", version, current, notes}: the question, Install or Later;
// - {stage: "downloading", version, downloaded, total, percent}: total and
//   percent are null when the server does not say the size, and the bar
//   then moves instead of staying at 0%;
// - {stage: "installing", version, asksPassword};
// - {stage: "message", kind, title, text}: the shell's own words, with OK.
// The page has no Tauri IPC: a button sends it to update.html?choice=...,
// a navigation main.rs reads and cancels. Esc answers Later, or OK.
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
      offerTitle: "ÆHub {v} is available",
      offerText: "You have {c}. Install it now? ÆHub downloads it, installs it and restarts by itself.",
      offerNotes: "What's new",
      install: "Install",
      later: "Later",
      ok: "OK",
    },
    it: {
      title: "Aggiornamento di ÆHub alla {v}",
      preparing: "Preparazione del download…",
      downloading: "Download dell'aggiornamento… {p}% ({d} di {t})",
      downloadingUnknown: "Download dell'aggiornamento… {d}",
      installing: "Installazione dell'aggiornamento…",
      password: "Installazione dell'aggiornamento… inserisci la password se il sistema la chiede.",
      note: "Non spegnere il computer. ÆHub si riavvia da solo quando ha finito.",
      offerTitle: "È disponibile ÆHub {v}",
      offerText: "Hai la {c}. Installarla ora? ÆHub la scarica, la installa e si riavvia da solo.",
      offerNotes: "Novità",
      install: "Installa",
      later: "Più tardi",
      ok: "OK",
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

  // The parts of the page each stage shows.
  var PARTS = {
    offer: ["text", "notes", "actions"],
    message: ["text", "actions"],
    downloading: ["track", "status", "note"],
    installing: ["track", "status", "note"],
  };

  function only(stage) {
    ["track", "status", "note", "text", "notes", "actions"].forEach(function (id) {
      element(id).hidden = PARTS[stage].indexOf(id) === -1;
    });
  }

  // The answer goes back to main.rs as a navigation it cancels.
  function answer(choice) {
    window.location.assign("update.html?choice=" + choice);
  }

  var escape = null;

  function buttons(list) {
    var actions = element("actions");
    actions.textContent = "";
    list.forEach(function (item) {
      var button = document.createElement("button");
      button.type = "button";
      button.textContent = item.label;
      if (item.primary) button.className = "primary";
      button.addEventListener("click", function () {
        answer(item.choice);
      });
      actions.appendChild(button);
    });
    escape = list[list.length - 1].choice;
    var first = actions.querySelector(".primary") || actions.firstChild;
    if (first) first.focus();
  }

  function ask(state, lang, text) {
    var version = typeof state.version === "string" ? state.version : "";
    if (state.stage === "offer") {
      element("title").textContent = fill(text.offerTitle, { v: version });
      element("text").textContent = fill(text.offerText, {
        c: typeof state.current === "string" ? state.current : "",
      });
      var notes = typeof state.notes === "string" ? state.notes : "";
      element("notes").textContent = notes ? text.offerNotes + "\n" + notes : "";
      only("offer");
      element("notes").hidden = !notes;
      buttons([
        { label: text.install, choice: "install", primary: true },
        { label: text.later, choice: "later" },
      ]);
    } else {
      element("title").textContent = typeof state.title === "string" ? state.title : "ÆHub";
      element("text").textContent = typeof state.text === "string" ? state.text : "";
      document.body.className = state.kind === "error" ? "error" : "";
      only("message");
      buttons([{ label: text.ok, choice: "ok", primary: true }]);
    }
  }

  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && escape && !element("actions").hidden) {
      event.preventDefault();
      answer(escape);
    }
  });

  function show(state) {
    if (!state || typeof state !== "object") return;
    var lang = language();
    var text = TEXT[lang];
    document.documentElement.lang = lang;
    if (state.stage === "offer" || state.stage === "message") {
      ask(state, lang, text);
      return;
    }
    if (state.stage !== "downloading" && state.stage !== "installing") return;
    escape = null;
    only(state.stage);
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
