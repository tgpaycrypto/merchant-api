// The pages work without this file: the form posts, the order page shows the
// state it was loaded with. The script adds the live parts.
(function () {
  "use strict";

  // ---- the catalog: the request preview follows the choice, Buy shows it is working
  var shop = document.querySelector("form[data-shop]");
  if (shop) {
    var live = {};
    shop.querySelectorAll("[data-live]").forEach(function (el) {
      live[el.dataset.live] = el;
    });

    function put(name, html) {
      var el = live[name];
      if (!el || el.innerHTML === html) return;
      el.innerHTML = html;
      el.classList.add("flash");
      // Two frames: the flash is painted first, then fades out.
      requestAnimationFrame(function () {
        requestAnimationFrame(function () {
          el.classList.remove("flash");
        });
      });
    }

    // The values come ready from the server, as the same HTML the preview is drawn with.
    function showMethod(input) {
      put("payment_methods", input.dataset.code);
    }
    function showProduct(button) {
      put("amount", button.dataset.codeAmount);
      put("description", button.dataset.codeDescription);
    }

    shop.querySelectorAll('input[name="methods"]').forEach(function (input) {
      input.addEventListener("change", function () {
        showMethod(input);
      });
      if (input.checked) showMethod(input); // a choice the browser restored on «back»
    });
    shop.querySelectorAll('button[name="product"]').forEach(function (button) {
      var row = button.closest("li") || button;
      row.addEventListener("pointerenter", function () {
        showProduct(button);
      });
      button.addEventListener("focus", function () {
        showProduct(button);
      });
    });

    shop.addEventListener("submit", function (event) {
      if (shop.hasAttribute("data-busy")) {
        event.preventDefault(); // a second tap while the invoice is being created
        return;
      }
      var button = event.submitter;
      shop.setAttribute("data-busy", "");
      if (!button) return;
      button.setAttribute("data-busy", "");
      button.setAttribute("aria-busy", "true");
      button.dataset.label = button.innerHTML;
      var spin = document.createElement("span");
      spin.className = "spin";
      spin.setAttribute("aria-hidden", "true");
      button.textContent = shop.dataset.busyLabel || button.textContent;
      button.prepend(spin);
    });
    // Back from the order page (bfcache): the buttons work again.
    window.addEventListener("pageshow", function () {
      shop.removeAttribute("data-busy");
      shop.querySelectorAll("button[data-busy]").forEach(function (button) {
        button.removeAttribute("data-busy");
        button.removeAttribute("aria-busy");
        if (button.dataset.label) button.innerHTML = button.dataset.label;
      });
    });
  }

  // ---- the dashboard: fresh figures without a reload
  var dash = document.getElementById("dashboard");
  if (dash) {
    var dashUrl = location.pathname + "/state" + location.search;
    var dashTimer = null;
    var ask = function () {
      fetch(dashUrl, { cache: "no-store" })
        .then(function (r) {
          return r.ok ? r.json() : null;
        })
        .then(function (state) {
          if (!state || state.version === dash.dataset.version) return;
          // The code windows the visitor opened stay open.
          var open = {};
          dash.querySelectorAll("details[data-key]").forEach(function (d) {
            open[d.dataset.key] = d.open;
          });
          dash.innerHTML = state.html;
          dash.dataset.version = state.version;
          dash.querySelectorAll("details[data-key]").forEach(function (d) {
            if (d.dataset.key in open) d.open = open[d.dataset.key];
          });
        })
        .catch(function () {})
        .then(function () {
          clearTimeout(dashTimer);
          if (!document.hidden) dashTimer = setTimeout(ask, 20000);
        });
    };
    dashTimer = setTimeout(ask, 20000);
    // A hidden tab does not ask; coming back to it asks at once.
    document.addEventListener("visibilitychange", function () {
      clearTimeout(dashTimer);
      if (!document.hidden) ask();
    });
    return;
  }

  // ---- the order: the countdown and the state, without a reload
  var box = document.getElementById("order");
  if (!box) return;

  function waiting() {
    return (
      box.dataset.status === "new" ||
      (box.dataset.status === "paid" && box.dataset.hook !== "1")
    );
  }

  function countdown() {
    var el = box.querySelector("[data-expires]");
    if (!el) return;
    var left = Math.max(
      0,
      Math.round(Number(el.dataset.expires) - Date.now() / 1000),
    );
    var m = Math.floor(left / 60);
    var s = left % 60;
    el.textContent = m + ":" + (s < 10 ? "0" : "") + s;
  }
  countdown();
  setInterval(countdown, 1000);

  if (!waiting()) return;

  var url = location.pathname + "/state" + location.search;
  var started = Date.now();
  var timer = null;
  var busy = false;

  function swap(state) {
    // The blocks the visitor opened stay open.
    var open = {};
    box.querySelectorAll("details[data-key]").forEach(function (d) {
      open[d.dataset.key] = d.open;
    });
    box.innerHTML = state.html;
    box.dataset.status = state.status;
    box.dataset.hook = state.hook ? "1" : "0";
    box.querySelectorAll("details[data-key]").forEach(function (d) {
      if (d.dataset.key in open) d.open = open[d.dataset.key];
    });
    countdown();
  }

  function plan(delay) {
    clearTimeout(timer);
    if (waiting() && !document.hidden) timer = setTimeout(tick, delay);
  }

  function tick() {
    if (busy) return;
    busy = true;
    fetch(url, { cache: "no-store" })
      .then(function (r) {
        return r.ok ? r.json() : null;
      })
      .then(function (state) {
        busy = false;
        if (
          state &&
          (state.status !== box.dataset.status ||
            (state.hook ? "1" : "0") !== box.dataset.hook)
        ) {
          swap(state);
        }
        // Every 3 s for the first minutes, then slower: an invoice lives half an hour.
        plan(Date.now() - started < 180000 ? 3000 : 10000);
      })
      .catch(function () {
        busy = false;
        plan(10000);
      });
  }

  // A hidden tab does not ask; coming back to it (from the pay page, from Telegram) asks at once.
  document.addEventListener("visibilitychange", function () {
    if (document.hidden) clearTimeout(timer);
    else if (waiting()) tick();
  });
  plan(3000);
})();
