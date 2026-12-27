(() => {
  const {
    $,
    el,
    fmt,
    pct,
    number,
    register,
    request,
    task,
    links,
    kpis,
    table,
    range,
    transport,
    frame,
    chart,
    alertUser,
  } = Studio;
  function input(key, label, v, min, max, step = "any") {
    return `<label>${label}<input type="number" id="dp${key}" value="${v}" min="${min}" max="${max}" step="${step}"></label>`;
  }
  const fields = [
    ["width", "Width (px)", 640, 2, 16384, 1],
    ["height", "Height (px)", 360, 2, 16384, 1],
    ["fx_px", "Focal X (px)", 600, 1, 1000000],
    ["fy_px", "Focal Y (px)", 600, 1, 1000000],
    ["cx_left_px", "Left Cx (px)", 319.5, -100000, 100000],
    ["cx_right_px", "Right Cx (px)", 319.5, -100000, 100000],
    ["cy_px", "Shared Cy (px)", 179.5, -100000, 100000],
    ["baseline_mm", "Baseline (mm)", 75, 0.001, 1000000],
  ];
  register(
    "depth",
    "Stereo 3D",
    "Stereo depth and 3D tracking",
    "Reconstruct a moving marker or a textured surface from two rectified views. Coordinates use the left camera frame.",
    `<div class="panel" id="depthSources">
 <div class="tools">
  <button class="round primary" id="dpDemo">Moving marker</button>
  <button class="round" id="dpPlanes">Textured planes</button>
  <button class="round" id="dpImport">Use local data</button>
  <span id="dpLabel" class="tag push"></span>
 </div>
 <details id="dpSetup"><summary>Calibration and matching settings</summary>
  <div class="dpSettings">
   <div class="stack">
    <h2>Input pair</h2>
    <label>Source<select id="dpKind"><option value="dense">Images · dense depth</option><option value="images">Images · marker</option><option value="videos">Videos · marker</option><option value="points">Measured centres · CSV</option></select></label>
    <label><span id="dpLeftLabel">Left image</span><input type="file" id="dpLeft" accept="image/*"></label>
    <label id="dpRightField"><span id="dpRightLabel">Right image</span><input type="file" id="dpRight" accept="image/*"></label>
    <label id="dpReferenceField" hidden>Independent Z readings (optional)<input id="dpReference" type="file" accept=".csv"><span class="muted">CSV columns are frame_index and reference_z_mm.</span></label>
    <div id="dpFileHelp" class="muted"></div>
    <label class="check"><input type="checkbox" id="dpConfirm">I have checked the input geometry, camera order and calibration.</label>
    <button id="dpStart" class="round primary">Reconstruct local data</button>
   </div>
   <div class="stack"><div class="headRow"><h2>Camera geometry</h2><label class="round">Load camera JSON<input id="dpRig" type="file" hidden accept=".json"></label></div>
    <div class="two">${fields.map((args) => input(...args)).join("")}</div>
    <div class="muted" id="dpGeometryInfo">For corrected views load rig.json. For raw views load rectification.json. Example geometry is for the practice data only.</div>
    <button id="dpClearMaps" class="link" hidden>Use rectified inputs instead</button>
   </div>
   <div class="stack"><h2>Quality checks</h2>
    <div class="two">
     ${input("Vertical", "Max row gap (px)", 1.5, 0, 250)}
     ${input("MinD", "Min corrected d (px)", 1, 0.01, 5000)}
     ${input("Noise", "Centre SD (px)", 0.5, 0, 50)}
     ${input("Skew", "Max skew (ms)", 5, 0, 1000)}
    </div>
    <details open id="dpDenseSettings"><summary>Dense matching</summary>
     <div class="two">
      <label>Grid<select id="dpScale"><option value="1">Full</option><option value="2">Half</option><option value="4">Quarter</option></select></label>
      ${input("Span", "Span (grid px)", 128, 16, 1024, 16)}
      ${input("Begin", "Start (grid px)", 0, -1024, 1024, 1)}
      ${input("Block", "Block (grid px)", 5, 3, 17, 2)}
      ${input("Lr", "Round trip (px)", 1, 0, 16)}
     </div>
    </details>
    ${Studio.detectorUI("dpDetector")}
   </div>
  </div>
 </details>
</div>
<div class="panel result stack" id="dpViewer">
 <div class="two dpStereo" id="dpPair">
  <div class="stack"><div class="headRow"><h2>Left view</h2><span id="dpLC" class="readout"></span></div>
   <div class="stageVideo"><canvas class="scene pick" width="640" height="360" id="dpA" aria-label="Left marker"></canvas></div></div>
  <div class="stack"><div class="headRow"><h2>Right view</h2><span id="dpRC" class="readout"></span></div>
   <div class="stageVideo"><canvas class="scene pick" width="640" height="360" id="dpB" aria-label="Right marker"></canvas></div></div>
 </div>
 <div id="dpTimeline">${range("st")}</div>
 <div class="caption"><span id="dpPosition"></span><span id="dpStatus" class="tag"></span></div>
 <div id="dpKpis" class="kpis"></div>
 <details id="dpMeasure">
  <summary>Measure a corresponding point</summary>
  <p>Pause the video. Click the same feature in the left and right views or enter full-resolution pixel coordinates. The guide follows the selected scanline. Save this measurement as a separate study.</p>
  <div class="dpManual">
    ${["LX", "LY", "RX", "RY"].map((k, i) => input(k, ["Left X", "Left Y", "Right X", "Right Y"][i], "", 0, 16384)).join("")}
    ${input("Known", "Known Z (mm, optional)", "", 0.001, 1e9)}
   <button class="round primary" id="dpMeasureGo">Measure</button>
   <button class="round" id="dpClear">Clear</button>
  </div>
  <div class="headRow"><p id="dpManualNote"></p><div id="dpManualLinks"></div></div>
 </details>
</div>
<div class="dpLower result">
 <div class="panel stack">
  <div class="headRow"><h2 id="dpGraphTitle">Optical depth</h2><span class="readout" id="dpChartUnit"></span></div>
  <canvas id="dpCurve" class="microchart" aria-label="Optical depth by frame"></canvas>
  <canvas id="dpMap" class="scene pick" hidden aria-label="Click the computed depth map to sample a pixel"></canvas>
  <div class="caption" id="dpLegend"></div>
  <p id="dpSummary"></p>
 </div>
 <div class="panel stack">
  <div class="headRow"><h2 id="dpPlotTitle">3D path</h2><div class="tools">
   <button id="dpReset" class="round">Orbit</button><button id="dpFront" class="round">Front</button><button id="dpTop" class="round">Top</button></div></div>
  <canvas id="dpCloud" tabindex="0" aria-label="Drag or use the arrow keys to rotate the 3D view"></canvas>
  <div class="caption"><span>Drag or use arrow keys to rotate</span><label id="dpZoomLabel">Zoom<input id="dpZoom" type="range" min=".5" max="4" value="1" step=".1"></label></div>
 </div>
</div>
<div class="panel result"><div class="headRow"><h2>Reconstruction record</h2><div id="dpLinks"></div></div>
 <p id="dpCamera"></p>
 <div class="scroll"><table id="dpTable"></table></div>
</div>`,
    init,
  );
  function init() {
    const cv = [$("dpA"), $("dpB")],
      map = $("dpMap"),
      orbit = Orbit($("dpCloud"));
    const idList = ["dpLX", "dpLY", "dpRX", "dpRY"];
    let cameraMaps = null;
    let data,
      dense,
      rig,
      rows,
      token = 0,
      images,
      probePoint,
      series;
    const track = transport("st", draw);
    function parameters() {
      const gates = {
        epipolar_px: number("dpVertical"),
        min_disparity_px: number("dpMinD"),
        centre_sd_px: number("dpNoise"),
        max_skew_ms: number("dpSkew"),
      };
      return { gates };
    }
    function matching() {
      return {
        disparities: number("dpSpan"),
        min_px: number("dpBegin"),
        block: number("dpBlock"),
        scale: +$("dpScale").value,
        lr_error_px: number("dpLr"),
      };
    }
    function localRig() {
      if (!$("dpConfirm").checked)
        throw Error(
          "Confirm that rectification and calibration match the input views.",
        );
      const geom = { rectified: true };
      for (const [key] of fields) geom[key] = number("dp" + key);
      return geom;
    }
    function pixels(e, canvas) {
      const rect = canvas.getBoundingClientRect();
      return [
        Math.min(
          canvas.width - 1,
          Math.max(
            0,
            Math.floor(((e.clientX - rect.left) * canvas.width) / rect.width),
          ),
        ),
        Math.min(
          canvas.height - 1,
          Math.max(
            0,
            Math.floor(((e.clientY - rect.top) * canvas.height) / rect.height),
          ),
        ),
      ];
    }
    function drawStereo() {
      if (!data || !images) return;
      const r = rows?.[track.i],
        manual = $("dpMeasure").open;
      for (let eye = 0; eye < 2; eye++) {
        const canvas = cv[eye],
          ctx = canvas.getContext("2d"),
          u = canvas.width / 580;
        ctx.drawImage(images[eye], 0, 0, canvas.width, canvas.height);
        const x = manual
          ? $(idList[2 * eye]).valueAsNumber
          : eye
            ? r?.right_x_px
            : r?.left_x_px;
        const y = manual
          ? $(idList[2 * eye + 1]).valueAsNumber
          : eye
            ? r?.right_y_px
            : r?.left_y_px;
        const lineY = manual ? $("dpLY").valueAsNumber : r?.left_y_px;
        if (Number.isFinite(lineY)) {
          ctx.lineWidth = 1.3 * u;
          ctx.strokeStyle = "#92d4ff";
          ctx.setLineDash([6 * u, 4 * u]);
          ctx.beginPath();
          ctx.moveTo(0, lineY);
          ctx.lineTo(canvas.width, lineY);
          ctx.stroke();
          ctx.setLineDash([]);
        }
        const point = Number.isFinite(x) && Number.isFinite(y);
        $(eye ? "dpRC" : "dpLC").textContent = point
          ? fmt(x, 1) + ", " + fmt(y, 1) + " px"
          : manual
            ? "Select point"
            : dense
              ? "Rectified"
              : "Missing";
        if (point) {
          ctx.beginPath();
          ctx.arc(x, y, 10 * u, 0, Math.PI * 2);
          ctx.moveTo(x - 15 * u, y);
          ctx.lineTo(x + 15 * u, y);
          ctx.moveTo(x, y - 15 * u);
          ctx.lineTo(x, y + 15 * u);
          ctx.lineWidth = 3 * u;
          ctx.strokeStyle = "#092138";
          ctx.stroke();
          ctx.lineWidth = 1.6 * u;
          ctx.strokeStyle = "#b8f5ff";
          ctx.stroke();
        }
      }
    }
    function readout(r) {
      kpis("dpKpis", [
        ["X (mm)", fmt(r.x_mm)],
        ["Y (mm)", fmt(r.y_mm)],
        ["Z (mm)", fmt(r.z_mm)],
        ["Disparity (px)", fmt(r.disparity_px)],
        ["Row gap (px)", fmt(r.vertical_px)],
        ["Z model SD (mm)", fmt(r.sd_z_mm)],
      ]);
    }
    function drawLine() {
      if (!data || dense) return;
      chart($("dpCurve"), series, {
        move: track.move,
        index: track.i,
        origin: null,
        label: "Sample",
      });
    }
    async function draw(i) {
      if (!data || dense) return;
      const requestId = ++token,
        r = rows[i];
      $("dpPosition").textContent =
        "Frame " +
        r.frame_index +
        (r.time_ms === null ? "" : " · " + fmt(r.time_ms / 1000, 3, " s")) +
        " · Reference Z " +
        fmt(r.reference_z_mm, 1, " mm");
      $("dpStatus").textContent = r.status.replaceAll("_", " ");
      readout(r);
      orbit.highlight(i);
      drawLine();
      clearMarks();
      images = null;
      if (!data.previews.length) return;
      try {
        const pair = await Promise.all(
          data.previews.slice(0, 2).map((key) => frame(key, i)),
        );
        if (token === requestId) {
          images = pair;
          drawStereo();
        }
      } catch (e) {
        if (token === requestId) alertUser(e.message);
      }
    }
    function clearMarks() {
      for (const field of [...idList, "dpKnown"]) $(field).value = "";
      $("dpManualNote").textContent = "";
      $("dpManualLinks").replaceChildren();
      drawStereo();
    }
    function describe() {
      const s = data.summary,
        c = data.configuration,
        g = c.gates;
      $("dpLabel").textContent =
        c.source + " · " + rig.width + " × " + rig.height;
      $("dpCamera").textContent =
        "Baseline " +
        rig.baseline_mm +
        " mm · Focal length " +
        rig.fx_px +
        " / " +
        rig.fy_px +
        " px · Principal column correction " +
        fmt(rig.cx_right_px - rig.cx_left_px, 3, " px") +
        ". Left camera coordinates increase right, down and away.";
      const extra = dense
        ? [
            ["depth.npz", "Depth NPZ"],
            ["points.csv", "XYZ CSV"],
          ]
        : [["positions.csv", "Position CSV"]];
      if (s.valid) extra.push(["cloud.ply", "PLY"]);
      extra.push(["rig.json", "Calibration"]);
      if (c.preprocessing) extra.push(["rectification.json", "Camera maps"]);
      links($("dpLinks"), data.study_id, extra);
      $("dpPair").hidden = $("dpMeasure").hidden = !data.previews.length;
      $("dpCurve").hidden = dense;
      $("dpMap").hidden = !dense;
      $("dpTimeline").hidden = dense || rows.length === 1;
      $("dpGraphTitle").textContent = dense ? "Depth map" : "Optical depth";
      $("dpPlotTitle").textContent = dense ? "3D point cloud" : "3D path";
      $("dpChartUnit").textContent = dense ? "Select a pixel" : "Millimetres";
      $("dpLegend").textContent = dense
        ? "Blue · near      Pale · far      Black · rejected"
        : "Blue · estimated depth     Dashed · reference where available";
      $("dpSummary").textContent = dense
        ? pct(s.coverage) +
          " of pixels accepted. Display from " +
          fmt(s.low_mm, 1) +
          " to " +
          fmt(s.high_mm, 1) +
          " mm. Click the map for a full-resolution reading."
        : s.valid +
          " / " +
          s.total +
          " pairs accepted · Depth RMSE " +
          fmt(s.rmse_z_mm, 2, " mm") +
          " · P95 " +
          fmt(s.p95_abs_z_mm, 2, " mm") +
          ". Max row gap " +
          g.epipolar_px +
          " px. A missing reference leaves accuracy undefined.";
      if (c.reference_count)
        $("dpSummary").textContent +=
          " Compared " +
          s.compared +
          " of " +
          c.reference_count +
          " supplied distances.";
      if (dense)
        table(
          "dpTable",
          [
            "Grid",
            "Forward matches",
            "Consistent",
            "Valid cells",
            "Point cloud",
          ],
          [
            [
              s.grid_width + " × " + s.grid_height,
              s.grid_forward,
              s.grid_consistent,
              s.grid_valid,
              s.cloud_points,
            ],
          ],
        );
      else
        table(
          "dpTable",
          ["Status", "Pairs", "Share", "Inspect"],
          Object.entries(s.statuses).map(([key, n]) => {
            const button = el("button", "First frame", "link");
            button.onclick = () => {
              track.move(rows.findIndex((row) => row.status === key));
              $("dpViewer").scrollIntoView({ block: "center" });
            };
            return [key.replaceAll("_", " "), n, pct(n / s.total), button];
          }),
        );
    }
    async function run(kind) {
      track.stop();
      const cfg = parameters();
      const local = !["example", "texture"].includes(kind);
      let files;
      if (local) {
        const geometry = localRig();
        if (cameraMaps && kind !== "points") cfg.rectification = cameraMaps;
        else cfg.rig = geometry;
        files =
          kind === "points"
            ? [$("dpLeft").files[0]]
            : [$("dpLeft").files[0], $("dpRight").files[0]];
        if (files.some((f) => !f))
          throw Error(
            kind === "points"
              ? "Choose a centre CSV."
              : "Choose both inputs from the same camera pair.",
          );
      }
      if (["images", "videos"].includes(kind)) {
        cfg.detector = Studio.detector("dpDetector");
        const reference = $("dpReference").files[0];
        if (reference) files.push(reference);
      }
      if (["texture", "dense"].includes(kind)) cfg.options = matching();
      const result = await request("depth/" + kind, cfg, files);
      token++;
      data = result;
      images = null;
      probePoint = null;
      dense = data.configuration.method === "dense";
      rows = data.detail.positions || [];
      rig = data.configuration.rig;
      $("dpSetup").open = false;
      $("dpMeasure").open = false;
      clearMarks();
      for (const canvas of cv)
        Studio.resizeCanvas(canvas, rig.width, rig.height);
      $("dpZoom").value = 1;
      orbit.scale(1);
      orbit.view(-0.93, 0.38);
      describe();
      if (dense) {
        orbit.set(data.detail.points);
        const s = data.summary;
        $("dpPosition").textContent =
          "Depth estimates in the left camera frame";
        $("dpStatus").textContent = "Dense map";
        kpis("dpKpis", [
          ["Coverage", pct(s.coverage)],
          ["Median Z", fmt(s.median_z_mm, 1, " mm")],
          ["Accepted pixels", s.valid.toLocaleString("en-US")],
          ["Sampled points", s.cloud_points.toLocaleString("en-US")],
        ]);
        const [l, r, depthImage] = await Promise.all(
          data.previews.map((key) => frame(key, 0)),
        );
        images = [l, r];
        drawStereo();
        Studio.resizeCanvas(map, rig.width, rig.height);
        map.getContext("2d").drawImage(depthImage, 0, 0, map.width, map.height);
      } else {
        orbit.set(rows, true);
        series = [{ color: "#087dc8", values: rows.map((r) => r.z_mm) }];
        if (rows.some((r) => r.reference_z_mm != null))
          series.push({
            color: "#44536a",
            values: rows.map((r) => r.reference_z_mm),
            dash: [5, 4],
          });
        track.set(rows.map((r, j) => r.time_ms ?? j * 100));
      }
    }
    $("dpDemo").onclick = () =>
      task("Triangulating the marker sequence", () => run("example"));
    $("dpPlanes").onclick = () =>
      task("Computing bidirectional disparity", () => run("texture"));
    $("dpImport").onclick = () => {
      $("dpSetup").open = true;
      $("dpSetup").scrollIntoView({ block: "center" });
    };
    function updateGeometry() {
      const coords = $("dpKind").value === "points";
      $("dpConfirm").checked = false;
      $("dpClearMaps").hidden = !cameraMaps;
      for (const [key] of fields) $("dp" + key).readOnly = !!cameraMaps;
      $("dpGeometryInfo").textContent = cameraMaps
        ? coords
          ? "CSV positions must already be rectified. Using the calibrated projection values only."
          : "Raw views selected. Lens correction and rectification run locally before measurement. All exported points use the corrected views."
        : "For corrected views load rig.json. For raw views load rectification.json. Example geometry is for the practice data only.";
    }
    $("dpClearMaps").onclick = () => {
      cameraMaps = null;
      updateGeometry();
    };
    for (const [key] of fields)
      $("dp" + key).oninput = () => {
        $("dpConfirm").checked = false;
      };
    $("dpKind").onchange = () => {
      updateGeometry();
      const kind = $("dpKind").value,
        coords = kind === "points",
        videos = kind === "videos";
      $("dpReferenceField").hidden = !(videos || kind === "images");
      $("dpReference").value = "";
      $("dpRightField").hidden = coords;
      $("dpRight").value = $("dpLeft").value = "";
      $("dpLeftLabel").textContent = coords
        ? "Correspondence CSV"
        : videos
          ? "Left video"
          : "Left image";
      $("dpRightLabel").textContent = videos ? "Right video" : "Right image";
      $("dpLeft").accept = $("dpRight").accept = coords
        ? ".csv"
        : videos
          ? "video/*,.avi,.mkv"
          : "image/png,image/jpeg,.bmp,.tif,.tiff";
      $("dpFileHelp").textContent = coords
        ? "Use frame_index, left_x_px, left_y_px, right_x_px, right_y_px. Optional columns are time_ms and reference_z_mm."
        : videos
          ? "Use externally synchronized videos with equal frame counts and matching timestamps. Track a single coloured marker."
          : "Use the original calibrated image sizes. Dense matching works on textured surfaces. Marker mode expects one coloured marker.";
    };
    $("dpKind").onchange();
    $("dpStart").onclick = () =>
      task("Checking the calibrated stereo pair", () => run($("dpKind").value));
    $("dpRig").onchange = (e) =>
      task("Reading camera geometry", async () => {
        const f = e.target.files[0];
        e.target.value = "";
        if (!f) return;
        if (f.size > 65536)
          throw Error("Use the small rectified rig JSON file.");
        const source = JSON.parse(await f.text());
        const raw = source?.format === "vista.rectification/1";
        const object = raw ? source.rig : source;
        if (
          !object ||
          object.rectified !== true ||
          fields.some(([k]) => !Number.isFinite(object[k]))
        )
          throw Error(
            "Expected rectified camera parameters in VISTA rig format.",
          );
        cameraMaps = raw ? source : null;
        for (const [key] of fields) $("dp" + key).value = object[key];
        updateGeometry();
      });
    cv.forEach((canvas, which) => {
      canvas.onclick = (e) => {
        if (!images) return;
        if (track.playing) {
          track.stop();
          return;
        }
        $("dpMeasure").open = true;
        const [x, y] = pixels(e, canvas);
        $(idList[2 * which]).value = x;
        $(idList[2 * which + 1]).value = y;
        $("dpManualNote").textContent = "";
        $("dpManualLinks").replaceChildren();
        drawStereo();
      };
    });
    $("dpMeasure").ontoggle = () => {
      if ($("dpMeasure").open) track.stop();
      drawStereo();
    };
    for (const k of [...idList, "dpKnown"])
      $(k).oninput = () => {
        $("dpManualNote").textContent = "";
        $("dpManualLinks").replaceChildren();
        drawStereo();
      };
    $("dpClear").onclick = clearMarks;
    $("dpMeasureGo").onclick = () =>
      task("Triangulating the selected correspondence", async () => {
        track.stop();
        const coords = idList.map(number);
        const out = await request("depth/manual", {
          study_id: data.study_id,
          index: dense ? 0 : track.i,
          left: coords.slice(0, 2),
          right: coords.slice(2),
          reference_z_mm: $("dpKnown").value === "" ? null : number("dpKnown"),
        });
        const r = out.detail.positions[0];
        $("dpManualNote").textContent =
          r.status === "valid"
            ? "XYZ (" +
              fmt(r.x_mm) +
              ", " +
              fmt(r.y_mm) +
              ", " +
              fmt(r.z_mm) +
              ") mm · Model SD " +
              fmt(r.sd_z_mm, 2, " mm") +
              " · Z error " +
              fmt(r.error_z_mm, 2, " mm")
            : "Pair rejected · " + r.status.replaceAll("_", " ");
        links($("dpManualLinks"), out.study_id, [
          ["positions.csv", "Point CSV"],
        ]);
        if (r.status === "valid") orbit.highlight([r.x_mm, r.y_mm, r.z_mm]);
      });
    map.onclick = (e) =>
      task("Reading the depth sample", async () => {
        const [x, y] = pixels(e, map);
        const r = await request("depth/probe", {
          study_id: data.study_id,
          x,
          y,
        });
        probePoint = r.status === "valid" ? [r.x_mm, r.y_mm, r.z_mm] : null;
        $("dpSummary").textContent =
          "Pixel (" +
          x +
          ", " +
          y +
          ") · " +
          (probePoint
            ? "XYZ (" +
              probePoint.map((v) => fmt(v, 1)).join(", ") +
              ") mm · Disparity " +
              fmt(r.disparity_px, 2, " px")
            : "No reliable match");
        orbit.highlight(probePoint);
      });
    $("dpZoom").oninput = () => orbit.scale(+$("dpZoom").value);
    $("dpReset").onclick = () => {
      orbit.view(-0.93, 0.38);
      $("dpZoom").value = 1;
      orbit.scale(1);
    };
    $("dpFront").onclick = () => orbit.view(0, 0);
    $("dpTop").onclick = () => orbit.view(0, -Math.PI / 2);
    new ResizeObserver(drawLine).observe($("dpCurve"));
    $("dpDemo").click();
    return {
      hide: track.stop,
      show: () => {
        drawLine();
        orbit.draw();
      },
    };
  }
})();
