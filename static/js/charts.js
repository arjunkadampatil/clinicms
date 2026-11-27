/* global Chart */
(function () {
  "use strict";

  const charts = [];
  const inr = (v) =>
    "₹" + Number(v).toLocaleString("en-IN", { maximumFractionDigits: 0 });
  const inrShort = (v) => {
    if (v >= 100000) return "₹" + (v / 100000).toFixed(v % 100000 ? 1 : 0) + "L";
    if (v >= 1000) return "₹" + Math.round(v / 1000) + "k";
    return "₹" + v;
  };

  function base(p, money) {
    return {
      responsive: true,
      maintainAspectRatio: false,
      animation: { duration: 400 },
      interaction: { mode: "index", intersect: false },
      plugins: {
        legend: { display: false },
        tooltip: {
          backgroundColor: p.dark ? "#1E293B" : "#0F172A",
          titleColor: "#F8FAFC",
          bodyColor: "#E2E8F0",
          padding: 10,
          cornerRadius: 8,
          displayColors: false,
          callbacks: {
            title: (items) => "Week of " + items[0].label,
            label: (item) => (money ? inr(item.parsed.y) + " collected" : item.parsed.y + " appointments"),
          },
        },
      },
      scales: {
        x: {
          grid: { display: false },
          border: { display: false },
          ticks: { color: p.text, font: { family: "Inter", size: 11 } },
        },
        y: {
          beginAtZero: true,
          border: { display: false },
          grid: { color: p.grid },
          ticks: {
            color: p.text,
            font: { family: "Inter", size: 11 },
            maxTicksLimit: 5,
            callback: money ? inrShort : undefined,
            precision: 0,
          },
        },
      },
    };
  }

  function build(canvas) {
    const data = JSON.parse(document.getElementById(canvas.dataset.source).textContent);
    const kind = canvas.dataset.kind;
    const p = window.ClinicCharts.palette();
    const money = kind === "line";
    const color = money ? p.accent : p.primary;
    const dataset =
      kind === "line"
        ? {
            data: data.values,
            borderColor: color,
            backgroundColor: color + "1A",
            borderWidth: 2,
            fill: true,
            tension: 0.35,
            pointRadius: 0,
            pointHoverRadius: 5,
            pointHoverBorderWidth: 2,
            pointHoverBorderColor: p.surface,
            pointHoverBackgroundColor: color,
          }
        : {
            data: data.values,
            backgroundColor: color,
            hoverBackgroundColor: p.dark ? "#A5B4FC" : "#4338CA",
            borderRadius: { topLeft: 4, topRight: 4 },
            borderSkipped: "bottom",
            maxBarThickness: 28,
            categoryPercentage: 0.7,
          };
    return new Chart(canvas, {
      type: kind === "line" ? "line" : "bar",
      data: { labels: data.labels, datasets: [dataset] },
      options: base(p, money),
    });
  }

  function renderAll() {
    charts.splice(0).forEach((c) => c.destroy());
    document.querySelectorAll("canvas[data-chart]").forEach((canvas) => charts.push(build(canvas)));
  }

  renderAll();
  document.addEventListener("themechange", renderAll);
})();
