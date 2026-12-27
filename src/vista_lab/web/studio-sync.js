(() => {
  const {
    $,
    el,
    fmt,
    number,
    register,
    request,
    task,
    links,
    kpis,
    select,
    table,
    range,
    transport,
    frame,
    chart,
    alertUser,
  } = Studio;
  const fingers = ["thumb", "index", "middle", "ring", "pinky"],
    colors = ["#0072c3", "#15856e", "#9561ce", "#be650f", "#3e526a"];
  const title = (name) => name.charAt(0).toUpperCase() + name.slice(1);
  register(
    "sync",
    "Sync replay",
    "Synchronized replay",
    "Explore a chosen time mapping between visual measurements and a recorded simulation. The clocks are independent.",
    `<div class="split syncSplit">
 <div class="stack">
  <div class="panel">
    <div class="tools">
     <button id="syncAnchorJump" class="round primary">Go to anchor</button>
     <button id="syncFirst" class="round">First match</button>
     <label class="check"><input type="checkbox" id="syncOverlay" checked>Trajectory</label>
     <span class="push tag" id="syncType"></span>
    </div>
    <div class="stageVideo"><canvas id="syncCanvas" class="scene" width="640" height="480" aria-label="Visual observations and tracking estimate"></canvas><div id="syncStamp" class="darkMark"></div></div>
    ${range("sv")}
    <div class="caption"><span>Blue · Kalman &nbsp; Yellow · raw &nbsp; Dashed · prediction</span><span id="syncStatus"></span></div>
  </div>
  <div class="panel">
    <div class="headRow"><h2>Finger traces</h2><select id="syncQuantity" aria-label="Hand measurement"><option value="command_permille">Command (‰)</option><option value="fsr_adc">Sensor (ADC)</option><option value="residual_ms">Residual (ms)</option></select></div>
    <canvas id="syncLine" class="microchart" aria-label="Five simulated traces on the video timeline"></canvas>
    <div class="caption"><span>Click to seek · dashed line marks anchor</span><span id="syncLocal"></span></div>
  </div>
 </div>
 <aside class="side stack">
  <div class="panel stack">
   <div class="headRow"><h2>Simulated hand</h2><span id="syncModeName" class="tag"></span></div>
   <div class="kpis" id="syncTime"></div>
   <div id="syncBars" class="stack"></div>
   <div class="muted">Bars show simulated command in parts per thousand. The ADC column contains uncalibrated sensor counts.</div>
  </div>
  <div class="panel stack">
   <div class="headRow"><h2>Time mapping</h2><span class="tag">Manual</span></div>
   <div class="hintBox" id="syncRule"></div>
   <button id="syncEdit" class="round">Change sources or mapping</button>
  </div>
 </aside>
</div>
<details class="panel result" id="syncSettings">
 <summary>Source and timing settings</summary>
 <div class="two syncOptions">
  <div class="stack">
   <label>Visual recording<select id="syncRun"></select></label>
   <div class="tools"><label class="round">Add video<input type="file" hidden id="syncVideo" accept="video/*,.avi,.mkv"></label>
   <button id="syncRefresh" class="round">Refresh list</button></div>
   <label>Simulation batch<select id="syncBatch"></select></label>
   <div class="two"><label>Mode<select id="syncMode"></select></label><label>Cycle<select id="syncCycle"></select></label></div>
   <div class="tools"><label class="round">Import HandSim ZIP<input type="file" hidden id="syncZip" accept=".zip"></label></div>
  </div>
  <div class="stack">
   <div class="two"><label>Video anchor (frame)<input id="syncFrame" type="number" min="0" placeholder="First intent or 0"></label>
    <label>Cycle time at anchor (ms)<input id="syncOffset" type="number" value="0" step="any" min="-100000000" max="100000000"></label></div>
   <div class="two"><label>Hand ms per video ms<input id="syncRate" type="number" value="1" step="any" min=".01" max="100"></label>
    <label>Tolerance (ms)<input id="syncTolerance" type="number" value="17" step="any" min="0" max="5000"></label></div>
   <label class="check"><input type="checkbox" id="syncPair">Derive rate from a second pair</label>
   <div id="syncSecond" class="two" hidden><label>Later video frame<input id="syncEndFrame" type="number" min="1"></label>
    <label>Later cycle time (ms)<input id="syncEndTime" type="number" step="any" min="0"></label></div>
   <label>Independent event CSV (optional)<input type="file" accept=".csv" id="syncChecks"></label>
   <div class="muted">Use frame_index, mode, cycle, finger, cycle_ms. Exclude both anchor frames. <button class="link" id="syncChecksClear">Clear events</button></div>
   <div class="tools"><button id="syncHere" class="round">Use current frame</button>
   <button id="syncReset" class="round">Reset timing</button><button class="primary round" id="syncApply">Apply mapping</button></div>
   <div class="muted">The map advances from the anchor at the selected rate. A sample is valid only inside the finger’s recorded interval and within tolerance. The nearest sample wins. Ties go to the earlier time.</div>
  </div>
 </div>
</details>
<div class="panel result" id="syncEvidence" hidden>
 <div class="headRow"><h2>Coverage and contact timing</h2><div id="syncLinks"></div></div>
 <p id="syncSummary"></p>
 <div id="syncCheckPanel" hidden><h3>Held-out clock errors</h3><p id="syncCheckSummary"></p><div class="scroll"><table id="syncCheckTable"></table></div></div>
 <div class="scroll"><table id="syncTable"></table></div>
 <p>Choose a linked frame to inspect a contact confirmation. A first hold is a distinct controller event. Neither value establishes grasp success or physical latency.</p>
</div>`,
    init,
  );
  function init() {
    const cv = $("syncCanvas"),
      ctx = cv.getContext("2d");
    let sources,
      data,
      measurements,
      seq = 0,
      series;
    const track = transport("sv", draw);
    const bars = fingers.map((name, i) => {
      const wrap = el("div"),
        top = el("div", undefined, "headRow");
      const label = el("strong", title(name), "fingerName"),
        value = el("span", "", "readout");
      const bar = el("div", undefined, "simTrack"),
        fill = el("span"),
        foot = el("div", "", "simState");
      fill.style.background = colors[i];
      bar.append(fill);
      label.style.color = colors[i];
      top.append(label, value);
      wrap.append(top, bar, foot);
      $("syncBars").append(wrap);
      return { value, fill, foot };
    });
    function drawLine() {
      if (!data) return;
      chart($("syncLine"), series, {
        index: track.i,
        anchor: data.configuration.anchor_frame,
        move: track.move,
      });
    }
    function lines() {
      if (!data) return;
      series = fingers.map((finger, j) => ({
        color: colors[j],
        values: measurements[j].map((r) => r[$("syncQuantity").value]),
      }));
      drawLine();
    }
    async function draw(i) {
      if (!data) return;
      const ticket = ++seq,
        d = data.detail,
        v = d.vision[i],
        c = data.configuration;
      $("syncStamp").textContent =
        "Frame " +
        i +
        "   ·   " +
        fmt(v.vision_ms / 1000, 3, " s") +
        (v.intent ? "    ·    Mock intent" : "");
      $("syncStatus").textContent = v.matched_fingers + " of 5 fingers matched";
      const first = measurements.find((mm) => mm[i].status === "matched")?.[i];
      $("syncLocal").textContent = first
        ? "Sample " + first.hand_original_ms + " ms · original clock"
        : "No hand sample";
      kpis("syncTime", [
        ["Video (ms)", fmt(v.vision_ms, 1)],
        ["Mapped (ms)", fmt(v.target_ms, 1)],
      ]);
      bars.forEach(({ value, fill, foot }, j) => {
        const record = measurements[j][i],
          matched = record.status === "matched";
        value.textContent = matched
          ? record.command_permille + " ‰   ·   " + record.fsr_adc + " ADC"
          : "N/A";
        fill.style.width = (record.command_permille || 0) / 10 + "%";
        foot.textContent = matched
          ? record.state +
            "  ·  " +
            record.sample_ms +
            " ms  ·  Δ " +
            fmt(record.residual_ms, 1, " ms") +
            (record.fault !== "NONE" ? "  ·  " + record.fault : "")
          : record.status === "tolerance"
            ? "Outside tolerance  ·  Δ " + fmt(record.residual_ms, 1, " ms")
            : "Outside recording";
      });
      drawLine();
      let img;
      if (data.preview)
        try {
          img = await frame(data.preview, i);
        } catch (e) {
          if (ticket === seq) {
            alertUser(e.message);
            data.preview = null;
            $("syncType").textContent = "Trajectory only";
          }
        }
      if (ticket !== seq) return;
      ctx.fillStyle = "#101e2b";
      ctx.fillRect(0, 0, cv.width, cv.height);
      if (img) ctx.drawImage(img, 0, 0, cv.width, cv.height);
      else {
        ctx.strokeStyle = "#274055";
        ctx.lineWidth = 1;
        ctx.beginPath();
        for (let j = 1; j < 10; j++) {
          ctx.moveTo((cv.width * j) / 10, 0);
          ctx.lineTo((cv.width * j) / 10, cv.height);
          ctx.moveTo(0, (cv.height * j) / 10);
          ctx.lineTo(cv.width, (cv.height * j) / 10);
        }
        ctx.stroke();
      }
      const u = cv.width / 640;
      if (c.zone?.units === "px") {
        const z = c.zone;
        ctx.strokeStyle = "#aeeeff";
        ctx.setLineDash([6 * u, 4 * u]);
        ctx.lineWidth = 2 * u;
        ctx.strokeRect(z.x, z.y, z.w, z.h);
        ctx.setLineDash([]);
      }
      if ($("syncOverlay").checked || !img) {
        ctx.strokeStyle = "#6ed8ff";
        ctx.lineWidth = 2.5 * u;
        for (let j = Math.max(1, i - 40); j <= i; j++) {
          const a = d.vision[j - 1],
            b = d.vision[j];
          if (a.x_px == null || b.x_px == null) continue;
          ctx.setLineDash(b.status === "observed" ? [] : [4 * u, 3 * u]);
          ctx.beginPath();
          ctx.moveTo(a.x_px, a.y_px);
          ctx.lineTo(b.x_px, b.y_px);
          ctx.stroke();
        }
        if (v.x_px != null) {
          ctx.beginPath();
          ctx.arc(v.x_px, v.y_px, 22 * u, 0, Math.PI * 2);
          ctx.stroke();
        }
        ctx.setLineDash([]);
        if (v.raw_x_px != null) {
          ctx.beginPath();
          ctx.fillStyle = "#ffd450";
          ctx.arc(v.raw_x_px, v.raw_y_px, 3.5 * u, 0, Math.PI * 2);
          ctx.fill();
        }
      }
    }
    function modeList() {
      const b = sources.batches.find((x) => x.id === $("syncBatch").value);
      const modes = ["M1", "M0"].filter((k) => b.cycles[k]?.length);
      select(
        "syncMode",
        modes.map((k) => [k, k]),
      );
      cycleList();
    }
    function cycleList() {
      $("syncChecks").value = "";
      const b = sources.batches.find((x) => x.id === $("syncBatch").value);
      select(
        "syncCycle",
        b.cycles[$("syncMode").value].map((i) => [i, "Cycle " + i]),
      );
    }
    function runLimits() {
      $("syncChecks").value = "";
      const id = $("syncRun").value;
      const run = sources.runs.find((r) => r.run_id === id);
      $("syncEndFrame").max = $("syncFrame").max = run.frame_count - 1;
      $("syncFrame").value = "";
      $("syncHere").disabled = id !== data?.configuration.run_id;
    }
    function populate(s, rid, bid) {
      sources = s;
      const id = rid || s.default || s.runs[0].run_id;
      select(
        "syncRun",
        s.runs.map((r) => [
          r.run_id,
          r.scene + " · " + r.frame_count + " frames · " + r.run_id.slice(0, 8),
        ]),
        id,
      );
      select(
        "syncBatch",
        s.batches.map((b) => [b.id, b.source + " · " + b.id.slice(0, 8)]),
        bid || s.fixture,
      );
      modeList();
      runLimits();
    }
    function reset() {
      $("syncChecks").value = "";
      $("syncOffset").value = 0;
      $("syncTolerance").value = 17;
      $("syncRate").value = 1;
      $("syncFrame").value = "";
      $("syncPair").checked = false;
      $("syncPair").onchange();
    }
    async function align() {
      track.stop();
      const pair = $("syncPair").checked;
      const clock = {
        anchor_frame: $("syncFrame").value === "" ? null : number("syncFrame"),
        offset_ms: number("syncOffset"),
        rate: pair ? 1 : number("syncRate"),
        tolerance_ms: number("syncTolerance"),
        second_frame: pair ? number("syncEndFrame") : null,
        second_ms: pair ? number("syncEndTime") : null,
      };
      const params = {
        run_id: $("syncRun").value,
        batch_id: $("syncBatch").value,
        mode: $("syncMode").value,
        cycle: Number($("syncCycle").value),
        clock,
      };
      const checks = $("syncChecks").files[0];
      if (checks) {
        if (checks.size > 500000)
          throw Error("Choose a timing CSV below 500 kB.");
        params.checkpoints = await checks.text();
      }
      const next = await request("sync/align", params);
      data = next;
      const d = data.detail,
        s = data.summary,
        c = data.configuration;
      measurements = fingers.map((name) =>
        d.alignment.filter((r) => r.finger === name),
      );
      Studio.resizeCanvas(cv, c.width, c.height);
      $("syncModeName").textContent = c.hand.mode + " · Cycle " + c.hand.cycle;
      $("syncType").textContent = data.preview
        ? c.source === "synthetic"
          ? "Synthetic video"
          : "Local video"
        : "Trajectory only";
      $("syncFrame").value = c.anchor_frame;
      $("syncHere").disabled = false;
      $("syncRate").value = c.rate;
      $("syncRule").textContent =
        "Frame " +
        c.anchor_frame +
        (c.anchor_is_intent ? " (intent)" : "") +
        " → " +
        fmt(c.offset_ms, 1, " ms") +
        " · Rate " +
        fmt(c.rate, 4) +
        "× · ±" +
        c.tolerance_ms +
        " ms. " +
        s.all_fingers +
        " of " +
        s.frames +
        " frames match all five fingers.";
      $("syncEvidence").hidden = false;
      $("syncSummary").textContent =
        s.matched +
        " matched · " +
        s.outside +
        " outside the recording · " +
        s.tolerance +
        " beyond tolerance · " +
        s.unused +
        " unused hand samples. Mean absolute gap " +
        fmt(s.mean_abs_ms, 2, " ms") +
        ". Simulation cycle starts at " +
        c.hand.origin_ms +
        " ms.";
      const report = d.contacts.map((item, j) => {
        const counts = d.fingers[j];
        let button = item.status;
        if (item.frame_index != null) {
          button = el("button", "Frame " + item.frame_index, "link");
          button.onclick = () => {
            track.move(item.frame_index);
            cv.scrollIntoView({ block: "center" });
          };
        }
        return [
          title(item.finger),
          counts.matched,
          counts.outside,
          counts.tolerance,
          fmt(counts.mean_abs_ms),
          item.contact_ms,
          item.first_hold_ms,
          button,
          fmt(item.frame_minus_contact_ms),
        ];
      });
      table(
        "syncTable",
        [
          "Finger",
          "Matched",
          "Outside",
          "Rejected",
          "Mean |Δ| (ms)",
          "Contact (ms)",
          "First hold (ms)",
          "Go to",
          "Offset (ms)",
        ],
        report,
      );
      $("syncCheckPanel").hidden = !s.checkpoints;
      if (s.checkpoints) {
        const m = s.checkpoints;
        $("syncCheckSummary").textContent =
          m.within +
          " of " +
          m.count +
          " held-out events within tolerance. Error is predicted minus supplied cycle time. Median and P95 use absolute errors.";
        table(
          "syncCheckTable",
          ["Finger", "Pairs", "Bias (ms)", "Median (ms)", "P95 (ms)"],
          d.checkpoint_stats.map((r) => [
            r.finger,
            r.count,
            fmt(r.bias_ms),
            fmt(r.median_abs_ms),
            fmt(r.p95_abs_ms),
          ]),
        );
      }
      links($("syncLinks"), next.study_id, [
        ...(s.checkpoints ? [["checkpoints.csv", "Timing checks"]] : []),
        ["alignment.csv", "Alignment CSV"],
        ["contacts.csv", "Contacts CSV"],
      ]);
      lines();
      track.set(d.vision.map((r) => r.vision_ms));
      track.move(c.anchor_frame);
      $("syncFirst").disabled = !s.matched;
    }
    $("syncChecksClear").onclick = () => {
      $("syncChecks").value = "";
    };
    $("syncQuantity").onchange = lines;
    $("syncOverlay").onchange = () => track.move(track.i);
    $("syncRun").onchange = runLimits;
    $("syncAnchorJump").onclick = () =>
      track.move(data.configuration.anchor_frame);
    $("syncFirst").onclick = () =>
      track.move(data.detail.vision.findIndex((r) => r.matched_fingers));
    $("syncHere").onclick = () => ($("syncFrame").value = track.i);
    $("syncBatch").onchange = modeList;
    $("syncMode").onchange = cycleList;
    $("syncCycle").onchange = () => {
      $("syncChecks").value = "";
    };
    $("syncPair").onchange = () => {
      $("syncSecond").hidden = !$("syncPair").checked;
      $("syncRate").disabled = $("syncPair").checked;
    };
    $("syncEdit").onclick = () => {
      $("syncSettings").open = true;
      $("syncSettings").scrollIntoView({ block: "center" });
    };
    $("syncReset").onclick = reset;
    $("syncApply").onclick = () =>
      task("Pairing sample times", async () => {
        await align();
        $("syncSettings").open = false;
        cv.scrollIntoView({ block: "center" });
      });
    $("syncRefresh").onclick = () =>
      task("Reading sources", async () =>
        populate(
          await request("sync/sources", {}),
          $("syncRun").value,
          $("syncBatch").value,
        ),
      );
    $("syncVideo").onchange = (e) =>
      task("Decoding recording", async () => {
        const f = e.target.files[0];
        e.target.value = "";
        if (!f) return;
        const v = await request("review/open", {}, f);
        populate(
          await request("sync/sources", {}),
          v.run_id,
          $("syncBatch").value,
        );
        reset();
      });
    $("syncZip").onchange = (e) =>
      task("Reading HandSim simulation", async () => {
        const f = e.target.files[0];
        e.target.value = "";
        if (!f) return;
        if (f.size > 64 * 1024 * 1024)
          throw Error("Choose a HandSim archive up to 64 MiB.");
        const s = await request("sync/import", {}, f);
        populate(s, $("syncRun").value, s.batch_id);
      });
    new ResizeObserver(drawLine).observe($("syncLine"));
    task("Aligning the first simulation cycle", async () => {
      populate(await request("sync/sources", {}));
      await align();
    });
    return { hide: track.stop, show: drawLine };
  }
})();
