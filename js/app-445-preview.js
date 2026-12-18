
const DATA_URL = "preview445/funds_445_split_preview.json";
const MAX_FUNDS = 10;
const HISTORY_BASE = "preview445/";

let data = null;
let chart = null;
let selected = new Set();
let activePeriod = "all";
let historyCache = new Map();
let chartRequestId = 0;

const palette = [
  "#D4AF37", "#69B7FF", "#67D6A2", "#F28C8C", "#C5A4FF",
  "#F4A261", "#4DD0E1", "#E57373", "#AED581", "#BA68C8"
];

const $ = id => document.getElementById(id);

const fmtPct = v => v == null ? "—" :
  `${v >= 0 ? "+" : ""}${v.toLocaleString("hu-HU", {
    maximumFractionDigits: 2
  })}%`;

const fmtNum = v => v == null ? "—" :
  v.toLocaleString("hu-HU", { maximumFractionDigits: 6 });

function filteredFunds() {
  const q = $("fund-search").value.trim().toLocaleLowerCase("hu");

  return (data?.funds || []).filter(f =>
    (f.name + " " + f.isin).toLocaleLowerCase("hu").includes(q)
  );
}

function chosen() {
  return [...selected]
    .map(id => data.funds.find(f => f.isin === id))
    .filter(Boolean);
}

function renderFunds() {
  const list = $("fund-list");
  const funds = filteredFunds();

  $("selected-count").textContent =
    `${selected.size} / ${MAX_FUNDS} kiválasztva`;

  list.innerHTML = "";

  if (!funds.length) {
    list.innerHTML =
      '<div class="empty">Nincs találat az aktuális adatállományban.</div>';
    return;
  }

  funds.forEach(f => {
    const item = document.createElement("div");
    item.className = "fund";

    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.checked = selected.has(f.isin);
    cb.disabled = !cb.checked && selected.size >= MAX_FUNDS;
    cb.id = "fund-" + f.isin;

    cb.addEventListener("change", () => {
      if (cb.checked) selected.add(f.isin);
      else selected.delete(f.isin);
      render();
    });

    const label = document.createElement("label");
    label.htmlFor = cb.id;

    const name = document.createElement("strong");
    name.textContent = f.name;

    const small = document.createElement("small");
    small.textContent =
      `${f.isin} · ${f.currency || "Deviza nincs megadva"} · ` +
      `${f.category || "Kategória nincs megadva"} · ` +
      `${f.manager || "Alapkezelő nincs megadva"}`;

    label.append(name, small);
    item.append(cb, label);
    list.append(item);
  });
}

function renderMetrics() {
  const funds = chosen();
  $("metrics").innerHTML = "";

  const vals = [
    ["Összes elérhető alap", (data?.funds || []).length],
    ["Kiválasztott alapok", `${funds.length} / ${MAX_FUNDS}`],
    ["Legfrissebb adatsor", data?.asOf || "—"],
    ["Adatforrás állapota", "Tesztadat – BAMOSZ"]
  ];

  vals.forEach(([label, value]) => {
    const el = document.createElement("div");
    el.className = "metric";
    el.innerHTML = `<span>${label}</span><strong></strong>`;
    el.querySelector("strong").textContent = value;
    $("metrics").append(el);
  });
}

function renderTable() {
  const body = $("comparison-body");
  body.innerHTML = "";

  chosen().forEach(f => {
    const tr = document.createElement("tr");

    const values = [
      f.name,
      f.isin,
      f.currency || "—",
      fmtPct(f.returns?.oneYear),
      fmtPct(f.returns?.threeYearAnnualized),
      fmtPct(f.returns?.fiveYearAnnualized),
      fmtNum(f.latestNav),
      f.latestDate || "—"
    ];

    values.forEach((v, i) => {
      const td = document.createElement("td");
      td.textContent = v;

      if (i >= 3 && i <= 5) {
        const n = [
          f.returns?.oneYear,
          f.returns?.threeYearAnnualized,
          f.returns?.fiveYearAnnualized
        ][i - 3];

        if (typeof n === "number") {
          td.className = n >= 0 ? "positive" : "negative";
        }
      }

      tr.append(td);
    });

    body.append(tr);
  });

  if (!chosen().length) {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 8;
    td.textContent =
      "Válassz ki legalább egy alapot a fenti listából.";
    td.className = "empty";
    tr.append(td);
    body.append(tr);
  }
}

async function loadHistory(fund) {
  if (historyCache.has(fund.isin)) {
    return historyCache.get(fund.isin);
  }

  if (!fund.historyFile) {
    throw new Error("Hiányzó historyFile: " + fund.isin);
  }

  const url = HISTORY_BASE + fund.historyFile;

  const response = await fetch(url, { cache: "no-store" });

  if (!response.ok) {
    throw new Error(
      `Nem tölthető be az árfolyamtörténet: ${fund.isin} (HTTP ${response.status})`
    );
  }

  const json = await response.json();

  const history = Array.isArray(json)
    ? json
    : Array.isArray(json.history)
      ? json.history
      : Array.isArray(json.data)
        ? json.data
        : null;

  if (!history) {
    throw new Error("Érvénytelen árfolyamfájl: " + fund.isin);
  }

  const normalized = history
    .filter(p =>
      p &&
      typeof p.date === "string" &&
      Number.isFinite(Number(p.nav)) &&
      Number(p.nav) > 0
    )
    .map(p => ({
      date: p.date,
      nav: Number(p.nav)
    }))
    .sort((a, b) => a.date.localeCompare(b.date));

  historyCache.set(fund.isin, normalized);
  return normalized;
}

function getPeriodStart(period, funds) {
  const now = new Date();
  const start = new Date(now);

  if (period === "1m") start.setMonth(start.getMonth() - 1);
  else if (period === "3m") start.setMonth(start.getMonth() - 3);
  else if (period === "6m") start.setMonth(start.getMonth() - 6);
  else if (period === "ytd") return new Date(now.getFullYear(), 0, 1);
  else if (period === "1y") start.setFullYear(start.getFullYear() - 1);
  else if (period === "3y") start.setFullYear(start.getFullYear() - 3);
  else if (period === "5y") start.setFullYear(start.getFullYear() - 5);
  else if (period === "all") {
    const firstDates = funds
      .map(f => f.firstPriceDate)
      .filter(Boolean)
      .sort();

    return firstDates.length
      ? new Date(firstDates[0] + "T00:00:00")
      : null;
  }

  return start;
}

async function renderChart() {
  const requestId = ++chartRequestId;
  const funds = chosen();

  if (!window.Chart) return;

  if (!funds.length) {
    if (chart) {
      chart.destroy();
      chart = null;
    }

    $("chart-note").textContent =
      "Válassz ki legalább egy alapot a grafikon megjelenítéséhez.";

    updatePeriodButtons();
    return;
  }

  $("chart-note").textContent =
    "A kiválasztott alapok árfolyamtörténetének betöltése…";

  try {
    const histories = await Promise.all(
      funds.map(f => loadHistory(f))
    );

    if (requestId !== chartRequestId) return;

    const fundsWithHistory = funds.map((f, i) => ({
      ...f,
      history: histories[i]
    }));

    const cutoff = getPeriodStart(activePeriod, fundsWithHistory);

    const allDates = [
      ...new Set(
        fundsWithHistory.flatMap(f =>
          f.history.map(p => p.date)
        )
      )
    ].sort();

    const dates = allDates.filter(d =>
      !cutoff || new Date(d + "T00:00:00") >= cutoff
    );

    const datasets = fundsWithHistory.map((f, i) => {
      const h = new Map(
        f.history.map(p => [p.date, p.nav])
      );

      const first = dates
        .map(d => h.get(d))
        .find(v => Number.isFinite(v) && v > 0);

      return {
        label: f.name,
        data: dates.map(d => {
          const v = h.get(d);

          return Number.isFinite(v) && v > 0 && first
            ? +(v / first * 100).toFixed(3)
            : null;
        }),
        borderColor: palette[i % palette.length],
        backgroundColor: palette[i % palette.length],
        borderWidth: 2,
        pointRadius: 0,
        tension: .15,
        spanGaps: true
      };
    });

    if (requestId !== chartRequestId) return;

    if (chart) chart.destroy();

    chart = new Chart($("performance-chart"), {
      type: "line",
      data: { labels: dates, datasets },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: "index", intersect: false },
        plugins: {
          legend: {
            labels: {
              color: "#E7EDF5",
              usePointStyle: true,
              boxWidth: 8
            }
          },
          tooltip: {
            callbacks: {
              label: c =>
                `${c.dataset.label}: ${
                  c.parsed.y == null
                    ? "—"
                    : c.parsed.y.toLocaleString("hu-HU", {
                        maximumFractionDigits: 2
                      })
                }`
            }
          }
        },
        scales: {
          x: {
            ticks: { color: "#AEB8C5", maxTicksLimit: 8 },
            grid: { color: "#203651" }
          },
          y: {
            ticks: { color: "#AEB8C5" },
            grid: { color: "#203651" },
            title: {
              display: true,
              text: "Normalizált árfolyam (kezdőérték = 100)",
              color: "#AEB8C5"
            }
          }
        }
      }
    });

    $("chart-note").textContent = dates.length
      ? "A sorozatok a kiválasztott időszak első elérhető árfolyamához vannak normalizálva. Indulástól nézetben a legrégebbi kiválasztott alap első elérhető árfolyamának dátumától látható az összehasonlítás. A különböző devizájú alapok összevetése önmagában nem jelent devizakockázattal korrigált összehasonlítást."
      : "A kiválasztott időszakra nincs historikus árfolyamadat.";

  } catch (error) {
    if (requestId !== chartRequestId) return;

    $("chart-note").textContent =
      "Az egyik kiválasztott alap árfolyamtörténete nem tölthető be. Részletek a böngésző konzoljában.";

    console.error(error);
  }

  updatePeriodButtons();
}

function updatePeriodButtons() {
  document.querySelectorAll(".period-btn").forEach(btn => {
    const active = btn.dataset.period === activePeriod;
    btn.classList.toggle("active", active);
    btn.setAttribute("aria-pressed", String(active));
  });
}

function render() {
  renderFunds();
  renderMetrics();
  renderTable();
  renderChart();
}

async function init() {
  try {
    const response = await fetch(DATA_URL, { cache: "no-store" });

    if (!response.ok) {
      throw new Error("HTTP " + response.status);
    }

    data = await response.json();

    if (!Array.isArray(data.funds)) {
      throw new Error("A metaadatfájlban nincs funds lista.");
    }

    $("updated").textContent =
      `Utolsó adatfrissítés: ${data.updatedAt || "nincs megadva"}`;

    render();

  } catch (error) {
    $("fund-list").textContent =
      "Az adatállomány nem tölthető be. Ellenőrizd a preview adatfájlt és az elérési útját.";

    $("updated").textContent = "Betöltési hiba";
    $("chart-note").textContent = "Az adatok betöltése sikertelen.";
    console.error(error);
  }
}

$("fund-search").addEventListener("input", renderFunds);

$("clear-btn").addEventListener("click", () => {
  selected.clear();
  render();
});

document.querySelectorAll(".period-btn").forEach(btn =>
  btn.addEventListener("click", () => {
    activePeriod = btn.dataset.period;
    renderChart();
  })
);

init();

