"use strict";
const $ = (id) => document.getElementById(id);
const data = JSON.parse($("payload").textContent);
const modes = [...document.querySelectorAll("#modes button")];
const cap = data.capacity;
const defaults = {
  main: cap,
  side: Math.ceil(cap * 0.43),
  local: Math.round(cap * 0.22),
  limit: Math.ceil(cap * 0.33),
};
let scenario = 0,
  current,
  cfg,
  result,
  suggested;
const dateAt = (t, step) =>
  new Date(Date.parse(t.replace(" ", "T") + "Z") + step * 300000)
    .toISOString()
    .slice(0, 16)
    .replace("T", " ");
const clock = (step) => dateAt(current.time, step).slice(11);
const num = (x) => (x == null ? "—" : x.toFixed(1));
const stat = (label, value) =>
  '<div class="row stat"><span>' + label + "</span><b>" + value + "</b></div>";

function settings() {
  cfg = { ...defaults };
  const labels = {
    main: "Main Road capacity",
    side: "School Lane capacity",
    local: "Local traffic on School Lane",
    limit: "School Lane queue limit",
  };
  $("inputs").innerHTML = "";
  for (const key of Object.keys(cfg)) {
    const label = document.createElement("label");
    label.innerHTML = labels[key] + " · <b>" + cfg[key] + "</b>";
    const range = document.createElement("input");
    range.type = "range";
    range.min = key === "local" || key === "limit" ? 0 : 1;
    range.max = 2 * cap;
    range.value = cfg[key];
    range.id = key;
    range.oninput = () => {
      cfg[key] = Number(range.value);
      label.querySelector("b").textContent = cfg[key];
      simulate();
    };
    label.appendChild(range);
    $("inputs").appendChild(label);
  }
}

// Both queues start empty. An interval contains 5 minutes of arrivals and service.
function run(p) {
  const a = [0],
    b = [0],
    inflow = [],
    mainCapacity = [],
    sideCapacity = [];
  let minutes = 0;
  for (let i = 0; i < 12; i++) {
    const demand = Math.round(
      current.prediction[i] * (scenario === 3 && i >= 3 && i < 9 ? 1.5 : 1),
    );
    const diverted = Math.round((demand * p) / 100);
    const ma = Math.floor(
      cfg.main *
        (scenario === 1 ? 0.85 : scenario === 2 && i >= 3 && i < 8 ? 0.6 : 1),
    );
    const mb = Math.floor(cfg.side * (scenario === 1 ? 0.85 : 1));
    inflow.push(demand);
    mainCapacity.push(ma);
    sideCapacity.push(mb);
    a.push(Math.max(0, a[i] + demand - diverted - ma));
    b.push(Math.max(0, b[i] + cfg.local + diverted - mb));
    minutes += (a[i] + a[i + 1] + b[i] + b[i + 1]) * 2.5;
  }
  return {
    p,
    a,
    b,
    inflow,
    mainCapacity,
    sideCapacity,
    minutes,
    pa: Math.max(...a),
    pb: Math.max(...b),
  };
}

function chart(id, series, n, limit = null, offset = 0) {
  const small = $(id).clientWidth < 520;
  const w = small ? 374 : 750,
    h = small ? 207 : id === "flowChart" ? 245 : 190;
  const max = Math.max(
    4,
    Math.ceil(
      Math.max(
        limit || 0,
        ...series.flatMap((s) => s[0].filter(Number.isFinite)),
      ) / 4,
    ) * 4,
  );
  const x = (i) => 33 + ((w - 59) * i) / n,
    y = (v) => h - 30 - ((h - 48) * v) / max;
  let svg =
    '<svg role="img" aria-label="' +
    (id === "flowChart"
      ? "Traffic forecast compared with observations"
      : "Queue lengths on both roads") +
    '" viewBox="0 0 ' +
    w +
    " " +
    h +
    '" font-size="' +
    (small ? 12 : 14) +
    '" fill="#51697b">';
  for (let i = 0; i <= 4; i++) {
    const v = (max * i) / 4;
    svg +=
      '<path stroke="#e1e9ef" d="M33 ' +
      y(v) +
      " H" +
      (w - 26) +
      '"/><text x="29" y="' +
      (y(v) + 4) +
      '" text-anchor="end">' +
      v +
      "</text>";
    svg +=
      '<text x="' +
      x((i * n) / 4) +
      '" y="' +
      (h - 6) +
      '" text-anchor="middle">' +
      clock((i * n) / 4) +
      "</text>";
  }
  if (limit !== null)
    svg +=
      '<path d="M33 ' +
      y(limit) +
      " H" +
      (w - 26) +
      '" stroke="#8096a2" stroke-width="1.7" stroke-dasharray="5 4"/>';
  for (const [values, color, name] of series) {
    let line = "",
      points = "",
      move = true;
    values.forEach((v, i) => {
      if (v == null) {
        move = true;
        return;
      }
      const xx = x(i + offset),
        yy = y(v);
      line += (move ? "M" : "L") + xx + " " + yy + " ";
      move = false;
      points +=
        '<circle cx="' +
        xx +
        '" cy="' +
        yy +
        '" r="' +
        (n <= 36 ? 3.6 : 2) +
        '" fill="' +
        color +
        '" stroke="white" stroke-width="' +
        (n <= 36 ? 1 : 0) +
        '"><title>' +
        name +
        " · " +
        clock(i + offset) +
        " · " +
        num(v) +
        "</title></circle>";
    });
    svg +=
      '<path d="' +
      line +
      '" stroke="' +
      color +
      '" stroke-width="' +
      (n > 36 ? 1.6 : 3) +
      '" fill="none" stroke-linejoin="round"/>' +
      points;
  }
  $(id).innerHTML = svg + "</svg>";
}

function simulate() {
  modes.forEach((b, i) => b.setAttribute("aria-pressed", i === scenario));
  const all = Array.from({ length: 101 }, (_, p) => run(p));
  result = all[Number($("share").value)];
  const feasible = all.filter((r) => r.pb <= cfg.limit);
  suggested = feasible.reduce(
    (s, r) => (!s || r.minutes < s.minutes ? r : s),
    null,
  );
  const r = result;
  $("pct").textContent = r.p + "%";
  $("aLabel").textContent = "Main Road · " + (100 - r.p) + "%";
  $("bLabel").textContent = "School Lane · " + r.p + "%";
  $("carA").style.opacity = r.p === 100 ? 0 : 1;
  $("carB").style.opacity = r.p === 0 && !cfg.local ? 0 : 1;
  $("carA").style.animationDuration = 1.8 + Math.min(6, r.pa / cfg.main) + "s";
  $("carB").style.animationDuration = 1.8 + Math.min(6, r.pb / cfg.side) + "s";
  $("advice").textContent = suggested
    ? "Divert " + suggested.p + "% of traffic"
    : "No feasible split";
  $("why").textContent = suggested
    ? "Lowest combined queue delay with at most " +
      cfg.limit +
      " vehicles waiting on School Lane. Saves " +
      num((all[0].minutes - suggested.minutes) / 60) +
      " vehicle-hours versus no diversion."
    : "Local traffic alone breaks the lane limit. Changing the diversion percentage cannot resolve this scenario.";
  $("apply").disabled = !suggested || r.p === suggested.p;
  $("apply").textContent = !suggested
    ? "Review assumptions"
    : r.p === suggested.p
      ? "Suggestion applied ✓"
      : "Apply suggestion →";
  $("summary").innerHTML =
    stat("Main Road peak queue", r.pa + " vehicles") +
    stat("School Lane peak queue", r.pb + " vehicles") +
    stat("Total queue delay", num(r.minutes / 60) + " veh·h") +
    stat("Delay without diversion", num(all[0].minutes / 60) + " veh·h");
  const first = r.b.findIndex((q) => q > cfg.limit),
    threshold = all.find((s) => s.pb > cfg.limit);
  $("warning").className = first > 0 ? "warn" : "";
  $("warning").textContent =
    (first > 0
      ? "School Lane exceeds the limit by " + clock(first) + ". "
      : "School Lane stays within the limit. ") +
    (threshold
      ? "The first split above the limit is " + threshold.p + "%."
      : "All splits meet the limit.");
  $("assumption").textContent =
    [
      "Dry roads use the displayed capacities.",
      "Rain reduces capacity on both roads by 15%, rounded down.",
      "Roadwork cuts Main Road capacity by 40% between +15 and +40 minutes, rounded down.",
      "An event increases arrivals by 50% between +15 and +45 minutes.",
    ][scenario] +
    " Queues start empty. Delay adds up waiting time on both roads for one hour, excluding travel and any wait after the hour.";
  chart(
    "queueChart",
    [
      [r.a, "#3156ce", "Main Road"],
      [r.b, "#c85d27", "School Lane"],
    ],
    12,
    cfg.limit,
  );
}

function showForecast() {
  const n = Number($("horizon").value),
    pred = current.prediction.slice(0, n),
    actual = current.actual.slice(0, n);
  chart(
    "flowChart",
    [
      [actual, "#008a76", "Observed"],
      [pred, "#3156ce", "Forecast"],
    ],
    n,
    null,
    1,
  );
  let total = 0,
    valid = 0;
  $("breakdown").innerHTML = pred
    .map((v, i) => {
      const a = actual[i],
        err = a == null ? null : Math.abs(a - v);
      if (err !== null) {
        total += err;
        valid++;
      }
      return (
        "<tr><td>" +
        dateAt(current.time, i + 1) +
        "</td><td>" +
        num(v) +
        "</td><td>" +
        (a ?? "—") +
        "</td><td>" +
        num(err) +
        "</td></tr>"
      );
    })
    .join("");
  $("fit").textContent = valid
    ? "Average absolute error for this window is " +
      num(total / valid) +
      " vehicles over " +
      valid +
      " measured intervals. The raw forecast excludes simulation adjustments."
    : "No future observations are available at this forecast origin.";
}

function scores() {
  const metrics = data.metrics[$("split").value],
    steps = Object.keys(metrics);
  let table =
    "<thead><tr><th>Model · MAE / RMSE</th>" +
    steps
      .map((s) => "<th>" + (s === "1440" ? "24 h" : s + " min") + "</th>")
      .join("") +
    "</tr></thead><tbody>";
  for (const model of Object.keys(metrics[15])) {
    table +=
      "<tr><td>" +
      model +
      "</td>" +
      steps
        .map((s) => {
          const m = metrics[s][model],
            best = Math.min(...Object.values(metrics[s]).map((v) => v.mae));
          return (
            '<td class="' +
            (best === m.mae ? "best" : "") +
            '">' +
            m.mae.toFixed(2) +
            " / " +
            m.rmse.toFixed(2) +
            "</td>"
          );
        })
        .join("") +
      "</tr>";
  }
  $("scores").innerHTML = table + "</tbody>";
  $("pairs").textContent =
    "Scored pairs by horizon · " +
    steps
      .map((s) => metrics[s]["Boosted trees"].n.toLocaleString())
      .join(" / ");
  $("facts").innerHTML =
    stat("First valid reading", data.start) +
    stat("Validation begins", data.validation) +
    stat("Test begins", data.test) +
    stat("Last valid reading", data.end) +
    stat(
      "Missing intervals within range",
      data.missing.toLocaleString() + " / " + data.rows.toLocaleString(),
    ) +
    stat("Training pairs", data.pairs.toLocaleString());
}
function render() {
  current = data.replays[Number($("origin").value)];
  const f = current.prediction,
    peak = Math.max(...f);
  const cards = [
    ["Last reading", current.current, "vehicles", clock(0) + " · last 5 min"],
    ["In 15 minutes", num(f[2]), "vehicles", clock(3) + " · forecast"],
    ["In 60 minutes", num(f[11]), "vehicles", clock(12) + " · forecast"],
    [
      "24-hour peak",
      num(peak),
      "vehicles",
      dateAt(current.time, f.indexOf(peak) + 1).slice(5) + " · 5 min",
    ],
  ];
  $("tiles").innerHTML = cards
    .map(
      ([title, v, unit, note]) =>
        '<div class="tile"><span>' +
        title +
        "</span><b>" +
        v +
        " <em>" +
        unit +
        "</em></b><small>" +
        note +
        "</small></div>",
    )
    .join("");
  simulate();
  showForecast();
  scores();
}
function navigate(name) {
  document
    .querySelectorAll(".page")
    .forEach((node) => (node.hidden = node.id !== name));
  document
    .querySelectorAll("nav button")
    .forEach((b) => b.classList.toggle("active", b.dataset.page === name));
  $("heading").textContent = {
    overview: "Traffic intelligence",
    forecast: "Demand forecast",
    results: "Model performance",
  }[name];
  render();
  window.scrollTo(0, 0);
}
function download() {
  const rows = [
    [
      "issued_at",
      "interval_end",
      "forecast_count",
      "observed_count",
      "scenario",
      "diversion_pct",
      "scenario_arrivals",
      "main_capacity",
      "side_capacity",
      "local_arrivals",
      "lane_limit",
      "main_queue",
      "side_queue",
    ],
  ];
  current.prediction.forEach((v, i) =>
    rows.push([
      current.time,
      dateAt(current.time, i + 1),
      v,
      current.actual[i] ?? "",
      ...(i < 12
        ? [
            modes[scenario].textContent,
            result.p,
            result.inflow[i],
            result.mainCapacity[i],
            result.sideCapacity[i],
            cfg.local,
            cfg.limit,
            result.a[i + 1],
            result.b[i + 1],
          ]
        : Array(9).fill("")),
    ]),
  );
  const link = document.createElement("a");
  link.href = URL.createObjectURL(
    new Blob([rows.map((r) => r.join(",")).join("\r\n")], { type: "text/csv" }),
  );
  link.download = "SecondJam-" + current.time.replace(/[: ]/g, "-") + ".csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 3000);
}
$("src").textContent =
  data.source + " · " + (data.custom ? "Local dataset" : "Historical replay");
$("foot").innerHTML = data.custom
  ? "Custom sensor observations · Local data snapshot · For scenario analysis only."
  : 'Data · Jon Hutchins (2006), <a href="https://doi.org/10.24432/C51P50">UCI Dodgers Loop Sensor</a> · PeMS · <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Historical 2005 observations. Simulation for planning exercises only.';
data.replays.forEach((r, i) =>
  $("origin").add(new Option(r.time + (r.actual.length ? "" : " · Latest"), i)),
);
const preferred = data.replays.findIndex((r) => r.time === "2005-09-08 16:00");
$("origin").selectedIndex =
  data.custom || preferred < 0 ? data.replays.length - 1 : preferred;
$("origin").onchange = render;
$("share").oninput = simulate;
$("apply").onclick = () => {
  if (suggested) {
    $("share").value = suggested.p;
    simulate();
  }
};
$("reset").onclick = () => {
  settings();
  scenario = 0;
  $("share").value = 35;
  simulate();
};
$("horizon").onchange = showForecast;
$("split").onchange = scores;
$("export").onclick = download;
modes.forEach(
  (b, i) =>
    (b.onclick = () => {
      scenario = i;
      simulate();
    }),
);
document
  .querySelectorAll("[data-page]")
  .forEach((b) => (b.onclick = () => navigate(b.dataset.page)));
window.addEventListener("resize", () => {
  if (!$("overview").hidden) simulate();
  if (!$("forecast").hidden) showForecast();
});
settings();
navigate("overview");
