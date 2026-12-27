"use strict";
const Studio = (() => {
  const $ = (id) => document.getElementById(id);
  const el = (tag, text, cls) => {
    const n = document.createElement(tag);
    if (text !== undefined) n.textContent = text;
    if (cls) n.className = cls;
    return n;
  };
  const fmt = (n, p = 2, s = "") =>
    Number.isFinite(n) ? n.toFixed(p) + s : "N/A";
  const pct = (n) => fmt(n == null ? null : n * 100, 1, "%");
  const modes = new Map();
  let current = null,
    worker = false;
  function alertUser(message) {
    $("alert").textContent = message || "";
    $("alert").hidden = !message;
    if (message) $("alert").scrollIntoView({ block: "nearest" });
  }
  async function task(label, fn) {
    if (worker) return;
    worker = true;
    $("operation").textContent = label;
    $("busy").hidden = false;
    alertUser();
    try {
      return await fn();
    } catch (e) {
      alertUser(e.message || String(e));
    } finally {
      $("busy").hidden = true;
      worker = false;
    }
  }
  async function request(path, obj, file) {
    const headers = { "X-Vista-Lab": "workbench" };
    const options = { headers };
    if (obj !== undefined) {
      options.method = "POST";
      headers["Content-Type"] = file
        ? "application/octet-stream"
        : "application/json";
      if (file) {
        const items = Array.isArray(file) ? file : [file];
        if (
          !items.length ||
          items.some((f) => !f?.size || f.size > 128 * 1024 * 1024)
        )
          throw Error("Choose nonempty files up to 128 MiB each.");
        headers["X-Settings"] = JSON.stringify(obj);
        headers["X-Parts"] = JSON.stringify(items.map((f) => f.size));
        options.body = new Blob(items);
      } else options.body = JSON.stringify(obj);
    }
    const r = await fetch("/api/studio/" + path, options);
    const data = await r.json();
    if (!r.ok) throw Error(data.error || "Unable to run the study.");
    return data;
  }
  function select(id, pairs, selected) {
    $(id).replaceChildren(...pairs.map(([v, label]) => new Option(label, v)));
    if (selected !== undefined) $(id).value = selected;
  }
  function number(id) {
    const input = $(id);
    const v = input.valueAsNumber;
    if (!Number.isFinite(v) || !input.checkValidity())
      throw Error(
        "Check " +
          (input.labels[0]?.textContent.trim() || "the numeric field") +
          ".",
      );
    return v;
  }
  function detectorUI(p) {
    return (
      '<details><summary>Colour and shape</summary><div class="two">' +
      '<label>Profile<select id="' +
      p +
      'Shape"><option value="disc">Round disc</option><option value="blur">Motion blur</option><option value="elongated">Elongated object</option></select></label>' +
      [
        ["Area floor (px²)", "Area", 165, 1, 10000000],
        ["Hue low", "Low", 4, 0, 179],
        ["Hue high", "High", 26, 0, 179],
        ["Saturation min", "Sat", 125, 0, 255],
        ["Value min", "Val", 75, 0, 255],
        ["Min circularity (%)", "Circ", 70, 1, 100],
        ["Speed gate (px/s)", "Speed", 800, 1, 100000],
      ]
        .map(
          ([name, key, v, min, max]) =>
            "<label>" +
            name +
            '<input id="' +
            p +
            key +
            '" type="number" min="' +
            min +
            '" max="' +
            max +
            '" value="' +
            v +
            '"></label>',
        )
        .join("") +
      '</div><p class="muted">OpenCV hue wraps at 179. Choose a profile before loading a file. Reopen the file to apply changes.</p></details>'
    );
  }
  function detector(p) {
    return {
      shape: $(p + "Shape").value,
      min_area_px2: number(p + "Area"),
      hue_low: number(p + "Low"),
      hue_high: number(p + "High"),
      saturation_min: number(p + "Sat"),
      value_min: number(p + "Val"),
      min_circularity: number(p + "Circ") / 100,
      max_speed_px_s: number(p + "Speed"),
    };
  }
  function saveFile(name, content, type = "text/csv") {
    const a = el("a");
    a.href = URL.createObjectURL(new Blob([content], { type }));
    a.download = name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  }
  function links(target, key, more = []) {
    target.replaceChildren();
    target.className = "bundle";
    for (const [file, name] of [
      ...more,
      ["report.pdf", "PDF"],
      ["bundle.zip", "Export ZIP"],
    ]) {
      const l = el(
        "a",
        name,
        "round" + (file.endsWith("zip") ? " primary" : ""),
      );
      l.href = "/api/studio/study/" + key + "/" + file;
      l.download = "";
      target.append(l);
    }
  }
  function table(id, headers, rows) {
    const t = $(id);
    t.replaceChildren();
    const h = t.createTHead().insertRow();
    for (const header of headers) h.append(el("th", header));
    const body = t.createTBody();
    for (const row of rows) {
      const tr = body.insertRow();
      for (const item of row) {
        const cell = tr.insertCell();
        if (item instanceof Node) cell.append(item);
        else cell.textContent = item ?? "N/A";
      }
    }
  }
  function kpis(id, items) {
    $(id).replaceChildren(
      ...items.map(([name, value]) => {
        const d = el("div");
        d.append(el("span", name), el("strong", value));
        return d;
      }),
    );
  }
  function loadImage(src) {
    return new Promise((resolve, reject) => {
      const img = new Image();
      img.onload = () => resolve(img);
      img.onerror = () =>
        reject(
          Error(
            "The preview expired. Reopen the source to recover the frames.",
          ),
        );
      img.src = src;
    });
  }
  function frame(key, i) {
    return loadImage("/api/studio/frame/" + key + "/" + i);
  }
  function range(p) {
    return (
      '<div class="scrub"><button id="' +
      p +
      'Prev" aria-label="Previous frame">‹</button><button id="' +
      p +
      'Play" class="primary" aria-label="Play or pause">▷</button><button id="' +
      p +
      'Next" aria-label="Next frame">›</button><input type="range" id="' +
      p +
      'Seek" aria-label="Frame timeline" min="0" max="0" value="0"><input id="' +
      p +
      'Index" type="number" min="0" max="0" aria-label="Frame index" value="0"></div>'
    );
  }
  function transport(p, draw) {
    let times = [],
      i = 0,
      timer;
    const slider = $(p + "Seek"),
      index = $(p + "Index"),
      play = $(p + "Play");
    function stop() {
      clearTimeout(timer);
      timer = null;
      play.textContent = "▷";
    }
    function render() {
      slider.value = index.value = i;
      draw(i);
    }
    function move(v) {
      stop();
      if (!times.length || !Number.isFinite(v)) return;
      i = Math.max(0, Math.min(times.length - 1, Math.round(v)));
      render();
    }
    function tick() {
      if (i + 1 >= times.length) {
        stop();
        return;
      }
      timer = setTimeout(
        () => {
          i++;
          render();
          tick();
        },
        Math.max(12, times[i + 1] - times[i]),
      );
    }
    play.onclick = () => {
      if (timer) return stop();
      if (i + 1 >= times.length) move(0);
      play.textContent = "Ⅱ";
      tick();
    };
    slider.oninput = () => move(+slider.value);
    index.onchange = () => move(+index.value);
    $(p + "Prev").onclick = () => move(i - 1);
    $(p + "Next").onclick = () => move(i + 1);
    return {
      set(t) {
        times = t;
        slider.max = index.max = times.length - 1;
        move(0);
      },
      move,
      stop,
      get i() {
        return i;
      },
      get playing() {
        return !!timer;
      },
    };
  }
  function resizeCanvas(canvas, w, h) {
    canvas.width = w;
    canvas.height = h;
    canvas.style.maxWidth =
      "min(100%, " + (w / h) * 55 + "svh, " + (w / h) * 525 + "px)";
  }
  // Draw numeric series on a common sample axis and retain gaps for absent readings.
  function chart(
    canvas,
    data,
    { index, anchor, move, label = "Frame", unit = "", origin = 0 } = {},
  ) {
    const cols = data[0]?.values.length ?? 0;
    if (!cols || !canvas.clientWidth) return;
    const ctx = canvas.getContext("2d");
    const W = canvas.clientWidth,
      H = canvas.clientHeight,
      ratio = Math.min(3, window.devicePixelRatio || 1);
    if (
      canvas.width !== Math.round(W * ratio) ||
      canvas.height !== Math.round(H * ratio)
    ) {
      canvas.width = Math.round(W * ratio);
      canvas.height = Math.round(H * ratio);
    }
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.clearRect(0, 0, W, H);
    let lo = Infinity,
      hi = -Infinity;
    for (const line of data)
      for (const v of line.values)
        if (Number.isFinite(v)) {
          lo = Math.min(lo, v);
          hi = Math.max(hi, v);
        }
    if (!Number.isFinite(lo)) {
      ctx.fillStyle = "#5c7086";
      ctx.textAlign = "center";
      ctx.font = "13px system-ui";
      ctx.fillText("No matching samples", W / 2, H / 2);
      return;
    }
    if (origin != null) {
      lo = Math.min(lo, origin);
      hi = Math.max(hi, origin);
    }
    if (hi === lo) {
      lo -= 1;
      hi += 1;
    }
    const left = 52,
      right = W - 18,
      top = 17,
      bottom = H - 27;
    const x = (j) => left + ((right - left) * j) / Math.max(1, cols - 1);
    const y = (v) => top + ((hi - v) / (hi - lo)) * (bottom - top);
    const rule = (a, b, c, d, colour, width = 1) => {
      ctx.beginPath();
      ctx.strokeStyle = colour;
      ctx.lineWidth = width;
      ctx.moveTo(a, b);
      ctx.lineTo(c, d);
      ctx.stroke();
    };
    ctx.font = "11px system-ui";
    ctx.textAlign = "right";
    ctx.fillStyle = "#57677c";
    for (let k = 0; k < 3; k++) {
      const v = lo + ((hi - lo) * k) / 2;
      rule(left, y(v), right, y(v), "#dbe4ee");
      ctx.fillText(Number(v.toPrecision(4)) + unit, left - 7, y(v) + 4, 45);
    }
    ctx.textAlign = "center";
    const count = W < 500 ? 2 : 4;
    for (let j = 0; j <= count; j++) {
      const k = Math.round((j * (cols - 1)) / count);
      if (k === 0 && j > 0) continue;
      ctx.textAlign = j === 0 ? "left" : j === count ? "right" : "center";
      ctx.fillText((j === 0 ? label + " " : "") + k, x(k), H - 6);
    }
    if (anchor != null) {
      ctx.setLineDash([3, 4]);
      rule(x(anchor), top, x(anchor), bottom, "#73859a", 1.25);
      ctx.setLineDash([]);
    }
    for (const line of data) {
      let prev = null;
      ctx.beginPath();
      ctx.strokeStyle = line.color;
      ctx.lineWidth = 1.9;
      ctx.setLineDash(line.dash || []);
      line.values.forEach((v, j) => {
        if (!Number.isFinite(v)) {
          prev = null;
          return;
        }
        if (prev == null) {
          ctx.moveTo(x(j), y(v));
          if (!Number.isFinite(line.values[j + 1])) {
            ctx.fillStyle = line.color;
            ctx.fillRect(x(j) - 1.4, y(v) - 1.4, 2.8, 2.8);
          }
        } else ctx.lineTo(x(j), y(v));
        prev = v;
      });
      ctx.stroke();
      ctx.setLineDash([]);
    }
    if (index != null) {
      rule(x(index), top - 4, x(index), bottom + 4, "#263447", 1.25);
      for (const line of data) {
        const v = line.values[index];
        if (!Number.isFinite(v)) continue;
        ctx.beginPath();
        ctx.fillStyle = line.color;
        ctx.arc(x(index), y(v), 4, 0, Math.PI * 2);
        ctx.fill();
        ctx.strokeStyle = "white";
        ctx.lineWidth = 1.5;
        ctx.stroke();
      }
    }
    if (move)
      canvas.onclick = (e) =>
        move(
          Math.max(
            0,
            Math.min(
              cols - 1,
              Math.round(
                ((e.clientX - canvas.getBoundingClientRect().left - left) /
                  (right - left)) *
                  (cols - 1),
              ),
            ),
          ),
        );
  }
  function register(key, name, title, desc, html, init) {
    const tab = el("button", name);
    tab.id = key + "Tab";
    tab.onclick = () => {
      location.hash = key;
    };
    tab.setAttribute("aria-pressed", "false");
    $("modes").append(tab);
    const view = el("section");
    view.hidden = true;
    view.id = "view-" + key;
    view.innerHTML = html;
    $("views").append(view);
    modes.set(key, { tab, view, title, desc, name, init });
  }
  async function route() {
    const next =
      modes.get(location.hash.slice(1)) || modes.values().next().value;
    if (!next || next === current) return;
    current?.control?.hide?.();
    current = next;
    alertUser();
    for (const mode of modes.values()) {
      mode.view.hidden = mode !== next;
      mode.tab.setAttribute("aria-pressed", String(mode === next));
    }
    $("modeTitle").textContent = next.title;
    $("desc").textContent = next.desc;
    document.title = next.title + " · VISTA Lab";
    if (!next.control) next.control = next.init();
    next.control?.show?.();
  }
  $("historyOpen").onclick = () =>
    task("Reading saved studies", async () => {
      const rows = await request("history");
      $("fileList").replaceChildren();
      if (!rows.length)
        $("fileList").append(
          el("p", "No results yet. Run a study to save it here."),
        );
      for (const r of rows) {
        const wrap = el("div", undefined, "historyEntry"),
          details = el("div"),
          files = el("div");
        details.append(
          el("strong", modes.get(r.mode)?.name || r.mode),
          el(
            "small",
            new Date(r.created_utc).toLocaleString() +
              " · " +
              r.study_id.slice(0, 8),
          ),
        );
        links(files, r.study_id);
        wrap.append(details, files);
        $("fileList").append(wrap);
      }
      $("archive").showModal();
    });
  $("historyClose").onclick = () => $("archive").close();
  window.addEventListener("hashchange", route);
  window.addEventListener("DOMContentLoaded", route);
  return {
    $,
    el,
    fmt,
    pct,
    number,
    select,
    detectorUI,
    detector,
    register,
    resizeCanvas,
    chart,
    request,
    task,
    links,
    kpis,
    table,
    range,
    transport,
    loadImage,
    frame,
    saveFile,
    alertUser,
    get active() {
      return current?.view.id;
    },
    get busy() {
      return worker;
    },
  };
})();
