const $ = (id) => document.getElementById(id);
let manual = false,
  roads = [],
  seq = 0;
const text = (key, value) => ($(key).textContent = value);
function message(msg, bad = false) {
  text("message", msg);
  $("message").className = bad ? "bad" : "";
}
function latest() {
  const end = Math.floor(Date.now() / 300000) * 300000 + 330 * 60000;
  $("ts").value = new Date(end).toISOString().slice(0, 16);
}
function mode(single) {
  manual = single;
  $("csvForm").hidden = manual;
  $("oneForm").hidden = !manual;
  $("file").required = !manual;
  $("csv").setAttribute("aria-pressed", !manual);
  $("one").setAttribute("aria-pressed", manual);
  for (const k of ["ts", "count", "speed"]) $(k).disabled = !manual;
  $("ts").required = $("count").required = manual;
  text("send", manual ? "Save & check status →" : "Upload & check status →");
  if (manual) latest();
  message("");
}
$("one").onclick = () => mode(true);
$("csv").onclick = () => mode(false);
$("latest").onclick = latest;
$("file").onchange = () =>
  text("filename", $("file").files[0]?.name || "Choose or drop a CSV");
$("road").oninput = () => {
  const r = roads.find((r) => r.name === $("road").value.trim());
  $("free").value = r?.free ?? "";
  $("cap").value = r?.capacity ?? "";
};
async function request(url, init = {}) {
  const res = await fetch(url, {
    cache: "no-store",
    signal: AbortSignal.timeout(20000),
    ...init,
  });
  const data = await res.json();
  if (!res.ok)
    throw Error(
      typeof data.detail === "string"
        ? data.detail
        : data.detail?.[0]?.msg || "Check your input.",
    );
  return data;
}
function chart(items) {
  const max = Math.max(1, ...items.map((r) => r.count ?? 0));
  let svg =
    '<svg viewBox="0 0 600 165" role="img" aria-label="Vehicle counts for the last 12 five-minute intervals" font-size="14" fill="#4f687a">';
  for (const [i, r] of items.entries()) {
    const x = 25 + i * 50,
      h = (95 * r.count) / max;
    if (r.count != null)
      svg +=
        '<rect x="' +
        (x - 15) +
        '" y="' +
        (125 - h) +
        '" width="30" height="' +
        Math.max(1, h) +
        '" rx="4" fill="' +
        (i === 11 ? "#007664" : "#7295da") +
        '"/>';
    svg +=
      '<text x="' +
      x +
      '" y="' +
      (115 - h) +
      '" text-anchor="middle">' +
      (r.count ?? "–") +
      "</text>";
    if (i % 3 === 0 || i === 11)
      svg +=
        '<text x="' +
        x +
        '" y="150" text-anchor="middle">' +
        r.timestamp.slice(11) +
        "</text>";
  }
  $("graph").innerHTML = svg + "</svg>";
  $("rows").replaceChildren();
  for (const r of [...items].reverse()) {
    const tr = $("rows").insertRow();
    for (const v of [r.timestamp, r.count, r.speed_kmh])
      tr.insertCell().textContent = v ?? "—";
  }
}
function paint(d) {
  $("empty").hidden = true;
  $("status").hidden = $("history").hidden = false;
  text("fresh", d.fresh ? "Recent reading" : "Historical");
  $("fresh").className = "badge " + (d.fresh ? "new" : "old");
  text("condition", (d.fresh ? "" : "Last recorded · ") + d.condition);
  $("condition").style.color =
    d.basis === "speed"
      ? d.condition === "Congested"
        ? "#a63520"
        : d.condition === "Slowing"
          ? "#9d580b"
          : "#006c5d"
      : "#1c426c";
  text(
    "explain",
    d.basis === "speed"
      ? d.percent +
          "% of your free-flow reference (" +
          d.free_flow_kmh +
          " km/h)."
      : d.basis === "volume"
        ? d.percent +
          "% of the configured five-minute capacity. Congestion is unconfirmed."
        : "Add speed and a free-flow reference to estimate congestion, or set capacity to assess volume.",
  );
  text("n", d.latest.count);
  text("v", d.latest.speed_kmh ?? "—");
  text("when", d.latest.timestamp);
  text(
    "age",
    d.fresh
      ? "Measured " + d.age_minutes + " min ago."
      : "Over 10 minutes old. Upload a newer interval for current status.",
  );
  text(
    "coverage",
    d.observed +
      " of 12 readings · vehicles per five minutes. Dashes mark gaps.",
  );
  $("export").href = "/api/live/export?road=" + encodeURIComponent(d.road);
  text("method", d.method);
  for (const minutes of [15, 30, 60])
    text("p" + minutes, d.forecast[minutes / 5 - 1].toFixed(1));
  text(
    "note",
    "Each estimate covers five minutes at the stated lead time from the last report. " +
      (d.method.startsWith("Mean")
        ? "This simple baseline repeats the recent average. Train a local model for road-specific ML forecasts."
        : "Based on your trained road model."),
  );
  chart(d.recent);
}
async function refresh(prefer) {
  const ticket = ++seq;
  try {
    const list = await request("/api/live/roads");
    if (ticket !== seq) return;
    const selected = prefer || $("pick").value;
    if (JSON.stringify(list) !== JSON.stringify(roads)) {
      roads = list;
      $("pick").replaceChildren(
        ...roads.map((r) => new Option(r.name, r.name)),
      );
      $("names").replaceChildren(
        ...roads.map((r) => new Option(r.name, r.name)),
      );
    }
    $("pick").disabled = !roads.length;
    if (roads.length) {
      if (roads.some((r) => r.name === selected)) $("pick").value = selected;
      const d = await request(
        "/api/live/status?road=" + encodeURIComponent($("pick").value),
      );
      if (ticket !== seq) return;
      paint(d);
    }
    text("conn", "Connected · checks every 5 s");
    $("conn").className = "refresh";
  } catch (e) {
    if (ticket !== seq) return;
    text("conn", "Status unavailable · retrying");
    $("conn").className = "refresh off";
    text("fresh", "Offline");
    $("fresh").className = "badge old";
    $("status").hidden = $("history").hidden = true;
    $("empty").hidden = false;
  }
}
$("pick").onchange = () => refresh();
$("upload").onsubmit = async (e) => {
  e.preventDefault();
  const road = $("road").value.trim();
  const obj = { road };
  if ($("free").value) obj.free_flow_kmh = Number($("free").value);
  if ($("cap").value) obj.capacity = Number($("cap").value);
  $("send").disabled = true;
  message("Checking readings…");
  try {
    let result;
    if (manual) {
      obj.timestamp = $("ts").value;
      obj.count = Number($("count").value);
      if ($("speed").value) obj.speed_kmh = Number($("speed").value);
      result = await request("/api/live/reading", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(obj),
      });
    } else {
      result = await request("/api/live/upload?" + new URLSearchParams(obj), {
        method: "POST",
        headers: { "Content-Type": "text/csv" },
        body: $("file").files[0],
      });
    }
    message(
      result.road +
        " · " +
        result.inserted +
        " new, " +
        result.replaced +
        " replaced. " +
        result.total +
        " stored.",
    );
    await refresh(result.road);
    if (innerWidth <= 750)
      document.querySelector(".top").scrollIntoView({ behavior: "smooth" });
  } catch (err) {
    message(err.message, true);
  } finally {
    $("send").disabled = false;
  }
};
mode(false);
refresh();
setInterval(() => refresh(), 5000);
