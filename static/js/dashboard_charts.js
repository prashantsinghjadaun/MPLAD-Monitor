/*
 * Draws the two dashboard charts with Chart.js.
 * The numbers come from the Django view through {{ data|json_script:"id" }}.
 */
document.addEventListener("DOMContentLoaded", function () {
  if (typeof Chart === "undefined") {
    return; // Chart.js not loaded
  }

  Chart.defaults.font.family = '"Public Sans", system-ui, sans-serif';
  Chart.defaults.color = "#5F6B7E";

  // ----- Chart 1: projects by status (doughnut) -----
  var statusData = JSON.parse(document.getElementById("status-chart-data").textContent);
  new Chart(document.getElementById("statusChart"), {
    type: "doughnut",
    data: {
      labels: statusData.labels,
      datasets: [{
        data: statusData.values,
        backgroundColor: ["#9AA5B8", "#23458A", "#D9A23B", "#0E7C66"],
        borderColor: "#ffffff",
        borderWidth: 2
      }]
    },
    options: {
      maintainAspectRatio: false,
      cutout: "62%",
      plugins: { legend: { position: "bottom", labels: { boxWidth: 10, padding: 10 } } }
    }
  });

  // ----- Chart 2: allocated budget vs amount spent (horizontal bars) -----
  var budgetData = JSON.parse(document.getElementById("budget-chart-data").textContent);
  new Chart(document.getElementById("budgetChart"), {
    type: "bar",
    data: {
      labels: budgetData.labels,
      datasets: [
        { label: "Allocated", data: budgetData.allocated, backgroundColor: "#C9D3E6", borderRadius: 3 },
        { label: "Spent", data: budgetData.spent, backgroundColor: "#0E7C66", borderRadius: 3 }
      ]
    },
    options: {
      indexAxis: "y",
      maintainAspectRatio: false,
      scales: {
        x: { grid: { color: "#EEF1F5" }, ticks: { callback: function (v) { return "₹" + v + "L"; } } },
        y: { grid: { display: false }, ticks: { font: { size: 11 } } }
      },
      plugins: {
        legend: { position: "bottom", labels: { boxWidth: 10 } },
        tooltip: { callbacks: { label: function (ctx) { return ctx.dataset.label + ": ₹" + ctx.parsed.x + " lakh"; } } }
      }
    }
  });
});
