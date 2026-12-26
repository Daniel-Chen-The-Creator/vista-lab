/* Replay is immutable. Seeking moves a pointer over saved samples, never a filter. */
let run,
  position = 0,
  playing = false,
  active = "track",
  clockStart = 0,
  frameRequest;
let cameraToken = null,
  cache = new Map(),
  chartData = {},
  hiddenSpans = [],
  handData,
  firstIntent,
  handRequest = 0;
const local = !embedded;
const sourceName = (m) =>
  m.source === "camera"
    ? "Camera"
    : m.source === "video"
      ? "Local video"
      : m.scene === "demo"
        ? "Occlusion and turn"
        : titleCase(m.scene);
const byTime = (frames, t) => {
  let lo = 0,
    hi = frames.length - 1;
  while (lo < hi) {
    const mid = (lo + hi + 1) >> 1;
    if (frames[mid].t <= t) lo = mid;
    else hi = mid - 1;
  }
  return lo;
};
const options = (el, rows, value) => {
  el.replaceChildren(...rows.map(([v, label]) => new Option(label, v)));
  if (value !== undefined) el.value = value;
};
function notify(text = "") {
  $("notice").hidden = !text;
  $("notice").textContent = text;
}
function busy(text = "") {
  $("operation").textContent = text;
  $("busy").hidden = !text;
}
async function api(path, options = {}) {
  const response = await fetch("/api/" + path, {
    ...options,
    cache: "no-store",
    headers: { "X-Vista-Lab": "workbench", ...options.headers },
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || "Request failed");
  return result;
}
function post(path, obj) {
  return api(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(obj),
  });
}
function describe(meta) {
  const tag = meta.seed === null ? "" : "  ·  Seed " + meta.seed;
  const suffix = meta.status === "complete" ? "" : "  ·  " + meta.status;
  return sourceName(meta) + tag + " · " + meta.run_id.slice(0, 6) + suffix;
}
function paintNumbers(id, value) {
  const u = document.createElement("small");
  u.textContent = "px";
  $(id).replaceChildren(document.createTextNode(fmt(value)), u);
}
function makeCurves() {
  chartData = {};
  for (const k of ["error", "x", "y", "ms"])
    chartData[k] = trackingSeries(run, k);
  hiddenSpans = [];
  let start = null;
  for (const f of run.frames) {
    if (f.visible === false && start === null) start = f.t;
    if (start !== null && f.visible !== false) {
      hiddenSpans.push([start, f.t]);
      start = null;
    }
  }
  if (start !== null) hiddenSpans.push([start, run.frames.at(-1).t]);
}
function loadImage(i) {
  const f = run.frames[i];
  if (!f?.image) return null;
  if (!cache.has(f)) {
    const image = new Image();
    image.onload = () => {
      if (run?.frames[position] === f)
        drawStage(run, position, $("algo").value, image);
    };
    image.src = f.image;
    cache.set(f, image);
    if (cache.size > 55) cache.delete(cache.keys().next().value);
  }
  return cache.get(f);
}
function showZone(frame) {
  const action = frame.events.find((e) => e.zone_state);
  const badge = $("zoneState");
  badge.hidden = !action || !$("zoneLayer").checked;
  if (badge.hidden) return;
  const state = action.zone_state;
  const states = {
    outside: "Outside",
    entering: "Entry " + action.stable_count + "/" + action.zone.stable_frames,
    boundary: "Boundary",
    cooldown: "Cooldown",
    intent: "Mock intent",
    latched: "Await exit",
    blocked: "Blocked",
  };
  badge.textContent = "Zone · " + states[state];
  badge.dataset.state = state;
  badge.title =
    "Kalman · " +
    titleCase(action.reason) +
    (firstIntent ? " · Jump to intent" : " · No intent in run");
  badge.setAttribute("aria-label", badge.title);
}
function draw() {
  if (!run || !run.frames.length) return;
  const fs = run.frames,
    f = fs[position],
    algo = $("algo").value,
    e = f.alg[algo];
  const end = fs.at(-1).t;
  for (let j = position + 1; j <= position + 4; j++) loadImage(j);
  drawStage(run, position, algo, loadImage(position));
  showZone(f);
  $("frameIndex").textContent = cameraToken
    ? "LIVE " + f.idx
    : String(f.idx).padStart(3, "0") +
      " / " +
      String(fs.at(-1).idx).padStart(3, "0");
  $("sourceTime").textContent = fmt(f.t / 1000, 3, " s");
  $("duration").textContent =
    fmt(f.t / 1000, 2) + " / " + fmt(end / 1000, 2, " s");
  $("seek").value = position;
  $("status").textContent = titleCase(e.state);
  $("status").dataset.state = e.state;
  paintNumbers("posX", e.x);
  paintNumbers("posY", e.y);
  $("speed").textContent = Number.isFinite(e.vx)
    ? fmt(Math.hypot(e.vx, e.vy), 1, " px/s")
    : "N/A";
  $("err").textContent = fmt(e.error, 2, " px");
  $("quality").textContent = fmt(f.quality, 3);
  $("fps").textContent = fmt(f.dt > 0 ? 1000 / f.dt : run.meta.fps, 1, " fps");
  $("elapsed").textContent = fmt(e.ms, 2, " ms");
  $("metricRow").hidden = !e.plane;
  if (e.plane) $("metric").textContent = e.plane.map((v) => fmt(v)).join(", ");
  $("timing").textContent = f.issue
    ? "Clock fallback · " + titleCase(f.issue)
    : titleCase(f.clock) + " clock  /  Δt " + fmt(f.dt, 2, " ms");
  drawChart("curve", chartData[$("traceType").value], f.t, hiddenSpans);
}
function updatePlay() {
  $("play").setAttribute("aria-label", playing ? "Pause" : "Play");
  icon($("play").firstElementChild, playing ? "pause" : "play");
}
function pause() {
  playing = false;
  cancelAnimationFrame(frameRequest);
  updatePlay();
}
function seek(i) {
  if (!run || cameraToken) return;
  pause();
  position = Math.max(0, Math.min(run.frames.length - 1, i));
  draw();
}
function tick(time) {
  if (!playing) return;
  const t = Math.max(0, (time - clockStart) * Number($("rate").value));
  const i = byTime(run.frames, t);
  if (i !== position) {
    position = i;
    draw();
  }
  if (position >= run.frames.length - 1) {
    pause();
    return;
  }
  frameRequest = requestAnimationFrame(tick);
}
function play() {
  if (!run || cameraToken) return;
  if (playing) {
    pause();
    return;
  }
  if (position >= run.frames.length - 1) position = 0;
  clockStart =
    performance.now() - run.frames[position].t / Number($("rate").value);
  playing = true;
  updatePlay();
  draw();
  frameRequest = requestAnimationFrame(tick);
}
function setRun(data, autoplay = false) {
  pause();
  stopHand();
  cache.clear();
  if (!data.frames.length) {
    if (run) $("runs").value = run.meta.run_id;
    notify("No complete frames in this experiment. Choose another run.");
    return;
  }
  data.names = Object.fromEntries(
    ["raw", "hold", "ema", "kalman"]
      .filter((a) => data.names[a])
      .map((a) => [a, data.names[a]]),
  );
  run = data;
  firstIntent = data.frames.find((f) =>
    f.events.some((e) => e.kind === "mock_intent"),
  );
  position = 0;
  options(
    $("algo"),
    Object.entries(data.names),
    data.names.kalman ? "kalman" : Object.keys(data.names).at(-1),
  );
  $("seek").max = data.frames.length - 1;
  $("source").textContent = data.meta.source.toUpperCase();
  $("metadata").textContent =
    data.meta.width +
    " × " +
    data.meta.height +
    " px  /  " +
    (cameraToken ? "Memory only" : data.meta.run_id.slice(0, 12)) +
    "  /  " +
    (data.meta.calibration_id ? "Calibrated plane" : "Image plane");
  const forecasts = data.frames.some((f) =>
    Object.values(f.alg).some((a) => Object.keys(a.future).length),
  );
  $("horizon").disabled = $("forecastLayer").disabled = !forecasts;
  $("zoneLayer").disabled = !data.zone;
  const hasLabels = data.frames.some((f) => !!f.ref);
  $("traceType").options[0].disabled = !hasLabels;
  $("traceType").value = hasLabels ? "error" : "x";
  makeCurves();
  legend("legend", chartData.x);
  legend("key", chartData.x);
  $("pdf").disabled = $("export").disabled = !!cameraToken;
  if (data.meta.status !== "complete" && !cameraToken)
    notify("Partial experiment. Only the saved frames are shown.");
  if (!cameraToken) $("runs").value = data.meta.run_id;
  openView("track");
  draw();
  if (autoplay) play();
}
async function reload(id, autoplay = false) {
  pause();
  notify();
  busy("Loading experiment…");
  try {
    const runs = await api("runs");
    options(
      $("runs"),
      runs.map((m) => [m.run_id, describe(m)]),
    );
    const selected =
      id ||
      runs.find((m) => m.scene === "demo" && m.status === "complete")?.run_id ||
      runs.find((m) => m.frame_count)?.run_id;
    if (selected) setRun(await api("run/" + selected), autoplay);
    else notify("No frames available. Start a new run.");
  } catch (error) {
    notify(error.message);
  } finally {
    busy();
  }
}
function renderCompare() {
  const v = run.metrics,
    keys = Object.keys(run.names);
  $("sampleCount").textContent = run.frames.length + " frames";
  $("support").textContent =
    "Paired RMSE uses " +
    (v.raw?.common_rmse_px.n || 0) +
    " frames shared across all estimators. Coverage uses every input frame.";
  const rows = keys.map((a) => {
    const s = v[a];
    return [
      run.names[a],
      fmt(s?.rmse_px.value, 3),
      s?.rmse_px.n ?? 0,
      fmt(s?.common_rmse_px.value, 3),
      fmt(s?.coverage.value * 100, 1, "%"),
      s?.visible_miss_rate.value == null
        ? "N/A"
        : fmt(s.visible_miss_rate.value * 100, 1, "%"),
      fmt(s?.median_ms.value, 3),
      fmt(s?.p95_ms.value, 3),
    ];
  });
  table(
    "scores",
    [
      "Method",
      "RMSE (px)",
      "n",
      "Paired (px)",
      "Coverage",
      "Miss rate",
      "Median (ms)",
      "P95 (ms)",
    ],
    rows,
  );
  drawChart("errors", chartData.error, run.frames[position].t, hiddenSpans);
  const forecasts = keys.flatMap((a) =>
    [100, 250, 500]
      .filter((h) => v[a]?.["cv_" + h + "_rmse_px"])
      .map((h) => {
        const metric = v[a]["cv_" + h + "_rmse_px"];
        return [
          run.names[a],
          h,
          fmt(v[a]["hold_" + h + "_rmse_px"].value, 3),
          fmt(metric.value, 3),
          metric.n,
        ];
      }),
  );
  $("predictions").hidden = !forecasts.length;
  table(
    "futureTable",
    ["Method", "Horizon (ms)", "Hold (px)", "Velocity (px)", "Matched n"],
    forecasts,
  );
  const a = $("algo").value,
    worst = run.failures[a] || [];
  $("failureIntro").textContent = worst.length
    ? "Largest " +
      run.names[a] +
      " errors, at least 350 ms apart. Select one to inspect the recording."
    : "Reference centres unavailable. Accuracy cannot be estimated.";
  $("failures").replaceChildren();
  for (const [i, error] of worst)
    jumpButton("failures", i, "Frame " + i + "   ·   " + fmt(error, 2, " px"));
  for (const w of run.recoveries)
    jumpButton(
      "failures",
      w.start,
      "Recovery   ·   " +
        (w.delay_ms === null ? "Not observed" : fmt(w.delay_ms, 1, " ms")),
    );
  if (local)
    api("groups")
      .then((rows) =>
        table(
          "groups",
          ["Scene", "Method", "Runs", "With labels", "Mean RMSE (px)"],
          rows
            .filter((r) => r.name === "common_rmse_px")
            .map((r) => [
              titleCase(r.scene),
              run.names[r.algorithm] || r.algorithm,
              r.runs,
              r.valid_runs,
              fmt(r.mean_value, 3),
            ]),
        ),
      )
      .catch((e) => notify(e.message));
}
function jumpButton(id, i, label) {
  const button = document.createElement("button");
  button.textContent = label;
  button.onclick = () => {
    openView("track");
    seek(i);
    window.scrollTo(0, 0);
  };
  $(id).append(button);
}
function openView(id) {
  if (!run || (cameraToken && id !== "track")) return;
  pause();
  stopHand();
  active = id;
  document.querySelectorAll("nav button").forEach((b) => {
    b.setAttribute("aria-pressed", String(b.dataset.view === id));
    $(b.dataset.view).hidden = b.dataset.view !== id;
  });
  if (id === "track") draw();
  if (id === "compare") renderCompare();
  if (id === "hand") prepareHand().catch((e) => notify(e.message));
}
function download(pdf = false) {
  if (!run || cameraToken) return;
  const anchor = document.createElement("a");
  if (local) {
    anchor.href = "/api/download/" + run.meta.run_id + (pdf ? ".pdf" : ".zip");
    anchor.download =
      "vista-" + run.meta.run_id.slice(0, 8) + (pdf ? ".pdf" : ".zip");
  } else {
    const csv = [
      "frame_index,t_ms,algorithm,state,x_px,y_px,vx_px_s,vy_px_s,error_px",
    ];
    for (const f of run.frames)
      for (const [k, e] of Object.entries(f.alg))
        csv.push(
          [f.idx, f.t, k, e.state, e.x, e.y, e.vx, e.vy, e.error].join(","),
        );
    anchor.href = URL.createObjectURL(
      new Blob([csv.join("\n")], { type: "text/csv" }),
    );
    anchor.download = "tracks.csv";
  }
  anchor.click();
  if (!local) setTimeout(() => URL.revokeObjectURL(anchor.href), 5000);
}
function setOptions() {
  const kind = $("kind").value;
  for (const s of ["synthetic", "camera", "video"])
    $(s + "Options").hidden = s !== kind;
  $("seed").disabled = kind !== "synthetic";
  const zone = kind === "synthetic" && $("scene").value === "demo";
  $("zoneOptions").hidden = !zone;
  $("zoneOptions")
    .querySelectorAll("input")
    .forEach((el) => (el.disabled = !zone));
  $("cameraIndex").disabled = kind !== "camera";
  $("start").textContent =
    kind === "camera" ? "Start camera" : "Run experiment";
  $("formError").hidden = true;
}
function setCamera(enabled) {
  for (const id of [
    "runs",
    "restart",
    "prev",
    "play",
    "next",
    "seek",
    "rate",
    "compareTab",
    "handTab",
    "pdf",
    "export",
  ])
    $(id).disabled = enabled;
  $("newCaption").textContent = enabled ? "Stop camera" : "New run";
  $("researchTab").hidden = enabled;
  $("resetTrack").hidden = !enabled;
  $("pdf").hidden = $("export").hidden = enabled;
  icon($("new").firstElementChild, enabled ? "close" : "add");
  $("connection").textContent = enabled ? "Camera · live" : "Local session";
  $("runLabel").textContent = enabled ? "LIVE · UNSAVED" : "EXPERIMENT";
  $("runs").hidden = enabled;
}
async function stream(token, initial) {
  if (token !== cameraToken) return;
  try {
    const d = initial || (await post("camera/frame", { token }));
    if (token !== cameraToken) return;
    if (!initial) {
      if (d.frame.generation !== run.frames.at(-1)?.generation) {
        cache.clear();
        run.frames = [];
      }
      run.frames.push(d.frame);
      if (run.frames.length > 90) run.frames.shift();
      position = run.frames.length - 1;
      makeCurves();
      draw();
    }
    requestAnimationFrame(() => stream(token));
  } catch (error) {
    await stopCamera();
    notify(error.message);
  }
}
async function stopCamera() {
  const token = cameraToken;
  cameraToken = null;
  if (!token) return;
  try {
    await post("camera/stop", { token });
  } finally {
    setCamera(false);
    await reload($("runs").value || undefined);
  }
}
async function submit(e) {
  e.preventDefault();
  $("formError").hidden = true;
  const kind = $("kind").value,
    fields = [
      "hue_low",
      "hue_high",
      "saturation_min",
      "value_min",
      "min_area_px2",
      "max_speed_px_s",
    ];
  const detector = Object.fromEntries(
    fields.map((n) => [n, Number($(n).value)]),
  );
  detector.association = $("association").value;
  const zone = $("zoneOptions").hidden
    ? null
    : Object.fromEntries(
        [...$("zoneOptions").querySelectorAll("input")].map((el) => [
          el.id.slice(5),
          Number(el.value),
        ]),
      );
  $("start").disabled = true;
  $("start").textContent = "Processing…";
  try {
    if (kind === "camera") {
      const data = await post("camera/start", {
        index: Number($("cameraIndex").value),
        detector,
      });
      cameraToken = data.token;
      setCamera(true);
      setRun(data);
      $("setup").close();
      stream(cameraToken);
      return;
    }
    let result;
    if (kind === "synthetic")
      result = await post("demo", {
        scene: $("scene").value,
        seed: Number($("seed").value),
        zone,
        detector,
      });
    else {
      const file = $("file").files[0],
        labels = $("labels").files[0];
      if (!file)
        throw new Error(
          "Select a local video first, or choose Synthetic sequence.",
        );
      if (file.size > 128 * 1024 * 1024)
        throw new Error("Use the CLI for videos over 128 MiB.");
      result = await api("video", {
        method: "POST",
        headers: {
          "X-Detector": JSON.stringify(detector),
          "X-Video-Bytes": String(file.size),
        },
        body: new Blob(labels ? [file, labels] : [file]),
      });
    }
    $("setup").close();
    $("file").value = "";
    $("labels").value = "";
    await reload(result.run_id, true);
  } catch (error) {
    $("formError").textContent = error.message;
    $("formError").hidden = false;
  } finally {
    $("start").disabled = false;
    $("start").textContent =
      kind === "camera" ? "Start camera" : "Run experiment";
  }
}
let handIndex = 0,
  handFrame,
  handPlaying = false,
  handStart = 0;
function stopHand() {
  handPlaying = false;
  cancelAnimationFrame(handFrame);
  icon($("handPlay").firstElementChild, "play");
  $("handPlay").setAttribute("aria-label", "Play hand replay");
}
function currentCycle() {
  return handData.cycles[$("cycle").value];
}
async function prepareHand(selected) {
  const previous = selected || $("batch").value;
  const batches = local ? await api("hand/batches") : embedded.handBatches;
  if (!batches?.length) {
    notify("No simulation data are available.");
    return;
  }
  options(
    $("batch"),
    batches.map((b) => [b.id, b.label]),
  );
  if (batches.some((b) => b.id === previous)) $("batch").value = previous;
  await getBatch();
}
async function getBatch() {
  stopHand();
  const request = ++handRequest;
  const data = local
    ? await api("hand/batch/" + $("batch").value)
    : embedded.hand;
  if (request !== handRequest) return;
  handData = data;
  $("handSource").textContent =
    handData.label +
    " · Relative time starts at the first sample of each mode and cycle.";
  options(
    $("cycle"),
    (handData.cycle_ids || Object.keys(handData.cycles)).map((k) => [
      k,
      "Cycle " + k,
    ]),
  );
  options(
    $("finger"),
    handData.fingers.map((n) => [n, titleCase(n)]),
    "index",
  );
  legend("handKey", [
    { key: "M0", name: "M0 · Fixed" },
    { key: "M1", name: "M1 · Contact stop" },
  ]);
  await setHandCycle();
  showCues();
}
function showCues() {
  const cues = run.frames.filter((f) =>
    f.events.some((e) => e.kind === "mock_intent"),
  );
  $("cues").hidden = !run.zone;
  $("cueText").textContent =
    cues.length +
    (cues.length === 1 ? " simulated intent" : " simulated intents") +
    " on the visual clock. The hand recording has a separate timeline. Select an event to return to the video.";
  $("cueList").replaceChildren();
  const first = run.frames.find((f) =>
    f.events.some((e) => e.zone_state === "entering"),
  );
  if (first)
    jumpButton("cueList", first.idx, "Entry · " + fmt(first.t, 0, " ms"));
  cues.forEach((f) =>
    jumpButton("cueList", f.idx, "View intent · " + fmt(f.t, 0, " ms")),
  );
  const exit = run.frames.find((f) =>
    f.events.some((e) => e.reason === "observed_exit"),
  );
  if (exit) jumpButton("cueList", exit.idx, "Exit · " + fmt(exit.t, 0, " ms"));
}
async function importHand() {
  const file = $("handFile").files[0];
  if (!file) return;
  stopHand();
  busy("Validating simulation data…");
  try {
    if (file.size > 64 * 1024 * 1024)
      throw new Error("Choose a ZIP file up to 64 MiB, or use hand-import.");
    const info = await api("hand/import", {
      method: "POST",
      headers: { "Content-Type": "application/zip" },
      body: file,
    });
    await prepareHand(info.batch_id);
    notify(
      (info.imported ? "Imported " : "Already present · ") +
        info.summary_rows +
        " summaries and " +
        info.trace_rows.toLocaleString("en") +
        " samples.",
    );
  } catch (e) {
    notify(e.message);
  } finally {
    $("handFile").value = "";
    busy();
  }
}
async function setHandCycle() {
  stopHand();
  const request = ++handRequest;
  if (!currentCycle()) {
    const batch = $("batch").value,
      cycle = $("cycle").value;
    $("handPlay").disabled = $("handSeek").disabled = true;
    try {
      const data = await api("hand/batch/" + batch + "/" + cycle);
      if (request !== handRequest) return;
      handData = data;
    } catch (e) {
      if (request === handRequest) {
        $("cycle").value = Object.keys(handData.cycles)[0];
        notify(e.message);
      }
      return;
    } finally {
      if (request === handRequest)
        $("handPlay").disabled = $("handSeek").disabled = false;
    }
  }
  $("handPlay").disabled = $("handSeek").disabled = false;
  const origins = currentCycle().origins;
  $("handOrigins").textContent =
    ["M0", "M1"]
      .map((m) => m + " start " + fmt(origins[m], 0, " ms"))
      .join("   ·   ") +
    " on each mode clock. Underlined times jump to the nearest confirmation sample.";
  handIndex = 0;
  $("handSeek").max = currentCycle().times.length - 1;
  drawHand();
}
function drawHand() {
  if (!handData || !currentCycle()) return;
  const cycle = currentCycle(),
    name = $("finger").value,
    at = cycle.times[handIndex];
  $("handSeek").value = handIndex;
  $("handTime").textContent = fmt(at, 0, " ms");
  for (const [id, index] of [
    ["commands", 1],
    ["adc", 2],
  ]) {
    drawChart(
      id,
      ["M0", "M1"].map((key) => ({
        key,
        points: (cycle.traces[key]?.[name] || []).map((row) => [
          row[0],
          row[index],
        ]),
      })),
      at,
    );
  }
  const rows = handData.fingers.map((finger) => {
    const row = [titleCase(finger)];
    for (const mode of ["M0", "M1"]) {
      const point = cycle.traces[mode]?.[finger]?.find((r) => r[0] === at);
      row.push(
        point?.[1] ?? "—",
        point?.[2] ?? "—",
        cycle.contacts[mode]?.[finger] ?? "—",
      );
    }
    return row;
  });
  table(
    "digits",
    [
      "Finger",
      "M0 ‰",
      "M0 ADC",
      "M0 contact (ms)",
      "M1 ‰",
      "M1 ADC",
      "M1 contact (ms)",
    ],
    rows,
  );
  $("digits")
    .querySelectorAll("tbody tr")
    .forEach((row, idx) => {
      const time = cycle.contacts.M1?.[handData.fingers[idx]];
      if (!Number.isFinite(time)) return;
      const button = document.createElement("button");
      button.textContent = String(time);
      button.title = "Jump to " + handData.fingers[idx] + " contact";
      button.onclick = () => {
        stopHand();
        handIndex = cycle.times.reduce(
          (best, t, i) =>
            Math.abs(time - t) < Math.abs(time - cycle.times[best]) ? i : best,
          0,
        );
        drawHand();
      };
      row.lastElementChild.replaceChildren(button);
    });
}
function tickHand(time) {
  if (!handPlaying) return;
  const times = currentCycle().times;
  while (
    handIndex < times.length - 1 &&
    times[handIndex + 1] <= time - handStart
  )
    handIndex++;
  drawHand();
  if (handIndex >= times.length - 1) stopHand();
  else handFrame = requestAnimationFrame(tickHand);
}
function playHand() {
  if (handPlaying) {
    stopHand();
    return;
  }
  if (!handData || !currentCycle()) return;
  const times = currentCycle().times;
  if (handIndex === times.length - 1) handIndex = 0;
  handPlaying = true;
  handStart = performance.now() - times[handIndex];
  icon($("handPlay").firstElementChild, "pause");
  $("handPlay").setAttribute("aria-label", "Pause hand replay");
  handFrame = requestAnimationFrame(tickHand);
}
function bind() {
  document
    .querySelectorAll("[data-i]")
    .forEach((node) => icon(node, node.dataset.i));
  document
    .querySelectorAll("nav button")
    .forEach((b) => (b.onclick = () => openView(b.dataset.view)));
  $("new").onclick = () => {
    if (cameraToken) {
      stopCamera();
      return;
    }
    pause();
    stopHand();
    setOptions();
    $("setup").showModal();
  };
  $("resetTrack").onclick = async () => {
    if (!cameraToken) return;
    try {
      await post("camera/reset", { token: cameraToken });
      notify("Tracking history reset. The source clock continues.");
    } catch (e) {
      notify(e.message);
    }
  };
  $("close").onclick = () => $("setup").close();
  $("kind").onchange = setOptions;
  $("scene").onchange = setOptions;
  $("zoneState").onclick = () => {
    if (firstIntent) seek(firstIntent.idx);
    else openView("hand");
  };
  $("defaults").onclick = () => {
    $("form").reset();
    setOptions();
  };
  $("form").onsubmit = submit;
  $("runs").onchange = () => reload($("runs").value);
  $("pdf").onclick = () => download(true);
  $("export").onclick = () => download(false);
  $("restart").onclick = () => {
    seek(0);
    play();
  };
  $("prev").onclick = () => seek(position - 1);
  $("next").onclick = () => seek(position + 1);
  $("play").onclick = play;
  $("seek").oninput = () => seek(Number($("seek").value));
  $("rate").onchange = () => {
    if (playing) {
      pause();
      play();
    }
  };
  for (const k of [
    "traceType",
    "horizon",
    "algo",
    "rawLayer",
    "pathLayer",
    "forecastLayer",
    "zoneLayer",
  ])
    $(k).onchange = () => draw();
  $("expand").onclick = async () => {
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await $("stage").requestFullscreen();
    } catch {
      notify("Fullscreen is unavailable in this browser.");
    }
  };
  $("importHand").onclick = () => $("handFile").click();
  $("handFile").onchange = importHand;
  $("handPlay").onclick = playHand;
  $("handSeek").oninput = () => {
    stopHand();
    handIndex = Number($("handSeek").value);
    drawHand();
  };
  $("cycle").onchange = setHandCycle;
  $("finger").onchange = drawHand;
  $("batch").onchange = () => getBatch().catch((e) => notify(e.message));
  for (const id of ["curve", "errors"])
    bindChart(id, (t) => {
      if (!run || cameraToken) return;
      const i = byTime(run.frames, t);
      if (id === "errors") openView("track");
      seek(i);
    });
  for (const id of ["commands", "adc"])
    bindChart(id, (t) => {
      stopHand();
      if (!handData || !currentCycle()) return;
      handIndex = byTime(
        currentCycle().times.map((time) => ({ t: time })),
        t,
      );
      drawHand();
    });
  window.addEventListener("keydown", (e) => {
    if (
      $("setup").open ||
      active !== "track" ||
      !run ||
      cameraToken ||
      ["SELECT", "INPUT", "BUTTON"].includes(e.target.tagName)
    )
      return;
    if (!["Space", "ArrowLeft", "ArrowRight"].includes(e.code)) return;
    e.preventDefault();
    if (e.code === "Space") play();
    else seek(position + (e.code === "ArrowRight" ? 1 : -1));
  });
  window.addEventListener("resize", () => {
    if (!run) return;
    if (active === "hand") drawHand();
    else if (active === "track") draw();
    else renderCompare();
  });
  window.addEventListener("pagehide", () => {
    if (cameraToken)
      fetch("/api/camera/stop", {
        method: "POST",
        headers: { "X-Vista-Lab": "workbench" },
        body: JSON.stringify({ token: cameraToken }),
        keepalive: true,
      });
  });
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) {
      pause();
      stopHand();
      if (cameraToken) stopCamera();
    }
  });
}
bind();
if (embedded) {
  document.querySelectorAll(".local").forEach((n) => (n.hidden = true));
  $("connection").textContent = "Offline replay";
  $("trackingTab").textContent = "Replay";
  $("export").lastElementChild.textContent = "CSV";
  $("export").title = "Download trajectory CSV";
  options($("runs"), [[embedded.meta.run_id, describe(embedded.meta)]]);
  $("runs").disabled = true;
  $("handTab").hidden = !embedded.hand;
  setRun(embedded, true);
} else {
  const requestedRun = new URLSearchParams(location.search).get("run");
  reload(/^[a-f0-9]{32}$/.test(requestedRun) ? requestedRun : undefined, true);
}
