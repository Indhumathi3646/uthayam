/* UTHAYAM CAFE - small helpers: animations, sales cards, confirmations, charts */
(function () {
  "use strict";

  var reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (window.AOS) AOS.init({ duration: reduce ? 0 : 500, once: true, offset: 20, disable: reduce });

  // Auto-hide success messages
  document.querySelectorAll(".alert-success, .alert-info").forEach(function (el) {
    setTimeout(function () { if (window.bootstrap) bootstrap.Alert.getOrCreateInstance(el).close(); }, 5000);
  });

  // Confirm before destructive forms
  document.addEventListener("submit", function (e) {
    var msg = e.target.getAttribute && e.target.getAttribute("data-confirm");
    if (msg && !window.confirm(msg)) e.preventDefault();
  });

  // Indian-style rupee formatting
  function inr(n) {
    var neg = n < 0, v = Math.abs(n);
    var s = (Math.round(v * 100) / 100).toString();
    var parts = s.split("."), whole = parts[0], frac = parts[1] || "";
    if (whole.length > 3) {
      var tail = whole.slice(-3), head = whole.slice(0, -3);
      head = head.replace(/\B(?=(\d{2})+(?!\d))/g, ",");
      whole = head + "," + tail;
    }
    if (frac.length === 1) frac += "0";
    return (neg ? "-" : "") + "₹" + whole + (frac ? "." + frac : "");
  }
  window.formatINR = inr;

  // Sales cards: +/- buttons and live "2 × ₹15 = ₹30"
  document.querySelectorAll(".sale-card").forEach(function (card) {
    var price = parseFloat(card.dataset.price);
    var input = card.querySelector(".qty-input");
    var calc = card.querySelector(".calc");
    function update() {
      var q = parseInt(input.value, 10);
      if (isNaN(q) || q < 1) { calc.textContent = "Enter 1 or more"; return; }
      calc.textContent = q + " × " + inr(price) + " = " + inr(q * price);
    }
    card.querySelectorAll(".step-btn").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var q = parseInt(input.value, 10) || 0;
        q += parseInt(btn.dataset.step, 10);
        var max = parseInt(input.max, 10) || 1000;
        input.value = Math.min(Math.max(q, 1), max);
        update();
      });
    });
    input.addEventListener("input", update);
    card.addEventListener("submit", function () {
      var d = document.getElementById("saleDate");
      card.querySelector(".sale-date-field").value = d ? d.value : "";
    });
  });

  // Category chips on the Sales page
  var chips = document.querySelectorAll(".chip[data-filter]");
  chips.forEach(function (chip) {
    chip.addEventListener("click", function () {
      chips.forEach(function (c) { c.classList.remove("active"); });
      chip.classList.add("active");
      var f = chip.dataset.filter;
      document.querySelectorAll(".product-col").forEach(function (col) {
        col.style.display = (f === "all" || col.dataset.category === f) ? "" : "none";
      });
    });
  });

  // ---------- Charts ----------
  var css = getComputedStyle(document.documentElement);
  function token(n, fallback) { return (css.getPropertyValue(n) || fallback).trim() || fallback; }
  var BROWN = token("--mocha", "#7a4a2e"), ORANGE = token("--orange", "#e8873a"),
      GREEN = token("--green", "#2e7d4f"), RED = token("--red", "#b3382c"),
      GRID = "rgba(74,44,30,.10)", INK = token("--ink-soft", "#6b5545");

  if (window.Chart) {
    Chart.defaults.font.family = "Figtree, system-ui, sans-serif";
    Chart.defaults.color = INK;
    if (reduce) Chart.defaults.animation = false;
  }

  function base(label) {
    return {
      responsive: true, maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        tooltip: { callbacks: { label: function (c) { return " " + (label ? label.replace(/ \(.*\)/, "") + ": " : "") + inr(c.parsed.y); } } }
      },
      scales: {
        x: { grid: { display: false }, ticks: { maxRotation: 0, autoSkip: true, maxTicksLimit: 12 } },
        y: { beginAtZero: true, grid: { color: GRID }, ticks: { callback: function (v) { return inr(v); } } }
      }
    };
  }

  window.CafeCharts = {
    bar: function (id, data, label) {
      var el = document.getElementById(id); if (!el || !window.Chart) return;
      new Chart(el, { type: "bar",
        data: { labels: data.labels, datasets: [{ label: label, data: data.revenue, backgroundColor: ORANGE, borderRadius: 6, maxBarThickness: 36 }] },
        options: base(label) });
    },
    line: function (id, data, label) {
      var el = document.getElementById(id); if (!el || !window.Chart) return;
      new Chart(el, { type: "line",
        data: { labels: data.labels, datasets: [{ label: label, data: data.revenue, borderColor: BROWN, backgroundColor: "rgba(232,135,58,.18)", fill: true, tension: .3, pointRadius: 2 }] },
        options: base(label) });
    },
    profit: function (id, data) {
      var el = document.getElementById(id); if (!el || !window.Chart) return;
      new Chart(el, { type: "bar",
        data: { labels: data.labels, datasets: [{ label: "Profit / loss", data: data.net,
          backgroundColor: data.net.map(function (v) { return v >= 0 ? GREEN : RED; }), borderRadius: 6, maxBarThickness: 36 }] },
        options: base("Profit / loss") });
    }
  };
})();
