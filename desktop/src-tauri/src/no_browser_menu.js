// @file desktop/src-tauri/src/no_browser_menu.js
// @description The window is ÆHub, not a browser (main.rs runs this in every frame).
//
// No right-click menu (Indietro, Aggiorna, Salva con nome, Stampa, Altri
// strumenti...) anywhere, text fields included: the context menu key and
// Shift+F10 raise the same event. Nor the browser's own keys: reload,
// back/forward (keys and the mouse's side buttons), print, save, find, view
// source, developer tools. On Windows main.rs also turns WebView2's browser
// keys off; this covers WebKitGTK on Linux and anything WebView2 still lets
// through.
//
// A file dropped where the page takes none is not opened in its place (with
// main.rs's drag-and-drop handler off, the page gets the drop): the
// Nucleo's own drop, which attaches it, still works.
//
// Editing stays as it is: Ctrl+C, Ctrl+X, Ctrl+V, Ctrl+A, Ctrl+Z, Ctrl+Y,
// arrows, Tab and typing. Only the default is prevented: ÆHub's own handlers
// still see every event.
(function () {
  "use strict";
  if (window.__aehubNoBrowserMenu) return;
  Object.defineProperty(window, "__aehubNoBrowserMenu", { value: true });

  // Keys with no modifier, or with Shift only.
  var PLAIN = ["F3", "F5", "F7", "F12", "BrowserBack", "BrowserForward", "BrowserRefresh", "BrowserHome", "BrowserSearch", "BrowserFavorites"];
  // Ctrl + key (key in lower case), with or without Shift.
  var CTRL = ["r", "p", "s", "u", "o", "f", "g", "F5"];
  // Ctrl + Shift + key: developer tools.
  var CTRL_SHIFT = ["i", "j", "c"];

  function name(event) {
    var key = event.key || "";
    return key.length === 1 ? key.toLowerCase() : key;
  }

  function browserKey(event) {
    var key = name(event);
    if (event.altKey && !event.ctrlKey && (key === "ArrowLeft" || key === "ArrowRight" || key === "Home")) {
      return true; // back, forward, home page
    }
    if (event.ctrlKey && !event.altKey) {
      if (CTRL.indexOf(key) !== -1) return true;
      if (event.shiftKey && CTRL_SHIFT.indexOf(key) !== -1) return true;
      return false;
    }
    return !event.altKey && !event.metaKey && PLAIN.indexOf(key) !== -1;
  }

  function stop(event) {
    if (event.cancelable) event.preventDefault();
  }

  window.addEventListener("contextmenu", stop, true);
  window.addEventListener(
    "keydown",
    function (event) {
      if (browserKey(event)) stop(event);
    },
    true
  );
  // A drag of files: the page's own handlers ran first (bubble phase) and
  // prevented the default where they take it; anywhere else it is refused.
  function carriesFiles(event) {
    var types = (event.dataTransfer && event.dataTransfer.types) || [];
    return Array.prototype.indexOf.call(types, "Files") !== -1;
  }
  window.addEventListener("dragover", function (event) {
    if (!carriesFiles(event) || event.defaultPrevented) return;
    stop(event);
    event.dataTransfer.dropEffect = "none";
  });
  window.addEventListener("drop", function (event) {
    if (carriesFiles(event)) stop(event);
  });
  // The mouse's back (3) and forward (4) buttons.
  ["mousedown", "mouseup", "auxclick"].forEach(function (type) {
    window.addEventListener(
      type,
      function (event) {
        if (event.button === 3 || event.button === 4) stop(event);
      },
      true
    );
  });
})();
