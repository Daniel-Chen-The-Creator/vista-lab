"use strict";
const $ = (id) => document.getElementById(id);
const drawColours = {
  raw: ["#cf6e17", [2, 3]],
  hold: ["#2778b6", []],
  ema: ["#7e5fb8", [6, 4]],
  kalman: ["#0875bb", []],
  M0: ["#535961", [6, 3]],
  M1: ["#1475b9", []],
};
const fmt = (n, d = 1, unit = "") =>
  Number.isFinite(n) ? n.toFixed(d) + unit : "N/A";
const titleCase = (str) =>
  str.replaceAll("_", " ").replace(/(^| )\w/g, (c) => c.toUpperCase());
const paths = {
  add: "M12 5v14M5 12h14",
  close: "M5 5l14 14M19 5L5 19",
  down: "M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5",
  paper: "M6 3h8l4 4v14H6zM14 3v5h4M9 12h6M9 16h4",
  play: "M7 4v16l12-8z",
  pause: "M7 5h3v14H7zM14 5h3v14h-3z",
  prev: "M18 5v14L8 12zM5 5v14",
  next: "M6 5v14l10-7zM19 5v14",
  replay: "M3 5v6h6M3 11a9 9 0 1 1 2 7",
  expand: "M4 10V4h6M14 4h6v6M20 14v6h-6M10 20H4v-6",
};
function icon(el, key) {
  const filled = ["prev", "next", "play", "pause"].includes(key);
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS(svg.namespaceURI, "path");
  path.setAttribute("d", paths[key]);
  for (const [n, v] of Object.entries({
    fill: filled ? "currentColor" : "none",
    stroke: "currentColor",
    "stroke-width": 1.8,
    "stroke-linecap": "round",
    "stroke-linejoin": "round",
  }))
    path.setAttribute(n, v);
  svg.append(path);
  el.replaceChildren(svg);
}
function table(id, columns, rows) {
  const tr = (row, tag) => {
    const el = document.createElement("tr");
    for (const text of row) {
      const cell = document.createElement(tag);
      cell.textContent = text;
      el.append(cell);
    }
    return el;
  };
  const thead = document.createElement("thead");
  thead.append(tr(columns, "th"));
  const tbody = document.createElement("tbody");
  rows.forEach((r) => tbody.append(tr(r, "td")));
  $(id).replaceChildren(thead, tbody);
}
function legend(id, series) {
  const node = $(id);
  node.replaceChildren();
  for (const s of series) {
    const el = document.createElement("span"),
      line = document.createElement("i");
    line.style.color = drawColours[s.key][0];
    if (drawColours[s.key][1].length)
      line.style.borderTopStyle = s.key === "raw" ? "dotted" : "dashed";
    el.append(line, document.createTextNode(s.name));
    node.append(el);
  }
}
function drawChart(id, series, at, spans = []) {
  const el = $(id),
    w = el.clientWidth,
    h = el.clientHeight;
  if (!w || !h) return;
  const dpr = Math.min(3, window.devicePixelRatio || 1);
  const width = Math.round(w * dpr),
    height = Math.round(h * dpr);
  if (el.width !== width || el.height !== height) {
    el.width = width;
    el.height = height;
  }
  const c = el.getContext("2d");
  c.setTransform(dpr, 0, 0, dpr, 0, 0);
  c.clearRect(0, 0, w, h);
  c.font = "11px -apple-system, Arial, sans-serif";
  let lo = Infinity,
    hi = -Infinity,
    maxTime = 0;
  for (const s of series) {
    for (const [t, v] of s.points) {
      if (Number.isFinite(v)) {
        lo = Math.min(lo, v);
        hi = Math.max(hi, v);
      }
      maxTime = Math.max(maxTime, t);
    }
  }
  if (!Number.isFinite(lo)) {
    c.fillStyle = "#657488";
    c.fillText("No labelled values available", 10, h / 2);
    return;
  }
  if (hi === lo) {
    hi += 1;
    lo -= 1;
  }
  if (lo > 0 && lo < hi * 0.3) lo = 0;
  const left = 46,
    right = w - 15,
    top = 9,
    bottom = h - 21;
  const x = (t) => left + (right - left) * (t / Math.max(maxTime, 1)),
    y = (v) => bottom - ((bottom - top) * (v - lo)) / (hi - lo);
  c.fillStyle = "#ecf5ff";
  for (const [a, b] of spans) c.fillRect(x(a), top, x(b) - x(a), bottom - top);
  c.textAlign = "right";
  c.lineWidth = 1;
  for (let i = 0; i <= 2; i++) {
    const v = lo + ((hi - lo) * i) / 2;
    c.strokeStyle = "#e0e6ec";
    c.beginPath();
    c.moveTo(left, y(v));
    c.lineTo(right, y(v));
    c.stroke();
    c.fillStyle = "#5f6f80";
    c.fillText(fmt(v, hi - lo > 50 ? 0 : 1), left - 9, y(v) + 3.5);
  }
  c.textAlign = "center";
  const ticks = Math.max(2, Math.min(8, Math.floor(w / 84)));
  for (let j = 0; j <= ticks; j++) {
    const t = (maxTime * j) / ticks;
    c.fillText(fmt(t / 1000, 1, "s"), x(t), h - 4);
  }
  for (const s of series) {
    const [colour, dash] = drawColours[s.key];
    c.lineWidth = 1.8;
    c.setLineDash(dash);
    c.strokeStyle = colour;
    c.beginPath();
    let connected = false;
    for (const [t, v] of s.points) {
      if (!Number.isFinite(v)) {
        connected = false;
        continue;
      }
      if (!connected) c.moveTo(x(t), y(v));
      else c.lineTo(x(t), y(v));
      connected = true;
    }
    c.stroke();
  }
  c.setLineDash([]);
  if (Number.isFinite(at)) {
    c.lineWidth = 1.25;
    c.strokeStyle = "#131e2d";
    c.beginPath();
    c.moveTo(x(at), top - 2);
    c.lineTo(x(at), bottom + 3);
    c.stroke();
    for (const s of series) {
      const point = s.points.find((pt) => pt[0] === at);
      if (point && Number.isFinite(point[1])) {
        c.fillStyle = drawColours[s.key][0];
        c.beginPath();
        c.arc(x(at), y(point[1]), 3.5, 0, 2 * Math.PI);
        c.fill();
        c.lineWidth = 1;
        c.strokeStyle = "white";
        c.stroke();
      }
    }
  }
  el.pick = (e) =>
    Math.max(
      0,
      Math.min(
        1,
        (e.clientX - el.getBoundingClientRect().left - left) / (right - left),
      ),
    ) * maxTime;
}
function bindChart(id, fn) {
  const el = $(id);
  const update = (e) => {
    if (el.pick) fn(el.pick(e));
  };
  el.onpointerdown = (e) => {
    el.setPointerCapture(e.pointerId);
    update(e);
  };
  el.onpointermove = (e) => {
    if (el.hasPointerCapture(e.pointerId)) update(e);
  };
}
function trackingSeries(data, kind) {
  return Object.entries(data.names).map(([key, name]) => ({
    key,
    name,
    points: data.frames.map((f) => [f.t, f.alg[key][kind]]),
  }));
}
function drawStage(data, i, algo, bg) {
  const canvas = $("frame"),
    f = data.frames[i],
    e = f.alg[algo],
    d = f.alg.raw;
  const { width: w, height: h } = data.meta;
  if (canvas.width !== w || canvas.height !== h) {
    canvas.width = w;
    canvas.height = h;
  }
  const c = canvas.getContext("2d"),
    u = Math.max(0.65, w / 640);
  c.fillStyle = "#12202e";
  c.fillRect(0, 0, w, h);
  if (bg && bg.complete && bg.naturalWidth) c.drawImage(bg, 0, 0, w, h);
  else if (!f.image) {
    c.font = 12 * u + "px Arial";
    c.fillStyle = "#a1b6c9";
    c.textAlign = "center";
    c.fillText(
      "Coordinate replay  /  Private images omitted",
      w / 2,
      h - 48 * u,
    );
  }
  c.save();
  c.lineJoin = "round";
  c.lineCap = "round";
  const zone = data.zone;
  if (zone && zone.units === "px" && $("zoneLayer").checked) {
    const gate = f.events.find((ev) => ev.zone_state);
    c.fillStyle =
      gate?.kind === "mock_intent"
        ? "#b7dfff55"
        : gate?.zone_state === "cooldown"
          ? "#92ceff24"
          : "#92ceff13";
    c.strokeStyle = "#b7dfff";
    c.lineWidth = 1.5 * u;
    c.setLineDash([7 * u, 6 * u]);
    c.fillRect(zone.x, zone.y, zone.w, zone.h);
    c.strokeRect(zone.x, zone.y, zone.w, zone.h);
    c.setLineDash([]);
    c.fillStyle = "#bfddf7";
    c.font = "bold " + 11 * u + "px Arial";
    c.textAlign = "left";
    c.fillText("VIRTUAL ZONE", zone.x, zone.y - 10 * u);
  }
  function circle(x, y, r, color, fill = false) {
    c.beginPath();
    c.arc(x, y, r * u, 0, 2 * Math.PI);
    c.lineWidth = 1.8 * u;
    if (fill) {
      c.fillStyle = color;
      c.fill();
    } else {
      c.strokeStyle = color;
      c.stroke();
    }
  }
  const recent = data.frames.slice(Math.max(0, i - 46), i + 1);
  if ($("rawLayer").checked) {
    for (const [j, a] of recent.entries()) {
      if (a.alg.raw.x === null) continue;
      c.globalAlpha = 0.18 + (0.68 * j) / recent.length;
      circle(a.alg.raw.x, a.alg.raw.y, 2.65, "#ffad60", true);
    }
    c.globalAlpha = 1;
    if (d.x !== null) {
      circle(d.x, d.y, f.radius / u + 4, "#ffb657");
      circle(d.x, d.y, 3, "#fff5df", true);
    }
  }
  if ($("pathLayer").checked) {
    c.strokeStyle = "#7ddafe";
    c.lineWidth = 2.8 * u;
    c.beginPath();
    let connected = false;
    for (const a of recent) {
      const g = a.alg[algo];
      if (g.x === null) {
        connected = false;
        continue;
      }
      if (!connected) c.moveTo(g.x, g.y);
      else c.lineTo(g.x, g.y);
      connected = true;
    }
    c.stroke();
    if (e.x !== null) {
      circle(e.x, e.y, 6, "#8de6ff");
      circle(e.x, e.y, 2, "#09253b", true);
    }
  }
  const future = e.future[$("horizon").value];
  if (future && e.x !== null && $("forecastLayer").checked) {
    const [x, y] = future;
    c.setLineDash([5 * u, 5 * u]);
    c.lineWidth = 2 * u;
    c.strokeStyle = "#e3d1ff";
    c.beginPath();
    c.moveTo(e.x, e.y);
    c.lineTo(x, y);
    c.stroke();
    c.setLineDash([]);
    circle(x, y, 7, "#e3d1ff");
    if (x > 0 && x < w && y > 0 && y < h) {
      const label = "+" + $("horizon").value + " ms";
      const labelX = Math.min(w - 36 * u, Math.max(x, 36 * u));
      const top = Math.min(y - 18 * u, e.y - (f.radius || 18 * u) - 14 * u);
      const lower = Math.max(y + 29 * u, e.y + (f.radius || 18 * u) + 24 * u);
      let labelY = top;
      if (
        top < 44 * u ||
        (zone &&
          $("zoneLayer").checked &&
          Math.abs(top - zone.y) < 25 * u &&
          labelX > zone.x - 35 * u &&
          labelX < zone.x + 120 * u)
      ) {
        labelY = lower < h - 38 * u ? lower : Math.max(17 * u, top);
      }
      c.font = "bold " + 12 * u + "px Arial";
      c.textAlign = "center";
      c.fillStyle = "#10192be3";
      c.fillRect(labelX - 31 * u, labelY - 13 * u, 62 * u, 18 * u);
      c.fillStyle = "#eddbff";
      c.fillText(label, labelX, labelY);
    }
  }
  c.restore();
}
