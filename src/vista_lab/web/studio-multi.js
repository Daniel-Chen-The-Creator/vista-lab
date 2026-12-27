(() => {
  const {
    $,
    el,
    fmt,
    pct,
    select,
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
    alertUser,
  } = Studio;
  register(
    "multi",
    "Multi-target",
    "Multi-target tracking",
    "Follow several markers of the same colour. Inspect their identities before and after an overlap.",
    `<div class="split">
 <div class="stack">
  <div class="panel">
   <div class="tools">
    <label class="round primary">Open video<input type="file" accept="video/*,.avi,.mkv" id="multiFile" hidden></label>
    <button id="multiExample" class="round">Crossing example</button>
    <span id="multiSource" class="push tag">Preparing</span>
   </div>
   <div class="stageVideo"><canvas class="scene" width="640" height="360" id="multiCanvas" aria-label="Track identities and trailing positions"></canvas><div id="multiStamp" class="darkMark"></div></div>
   ${range("mot")}
   <div class="caption"><span>Solid ring · observation &nbsp; Dashed ring · prediction</span><span id="multiVisible"></span></div>
  </div>
  <div class="panel">
    <div class="headRow"><h2>Track history</h2><span class="readout" id="multiHint"></span></div>
    <div id="multiRows" class="trackRows"></div>
    <div class="caption"><span>Select a row to inspect one ID or jump to a frame.</span><span>Blue · measured &nbsp; Grey · predicted</span></div>
  </div>
 </div>
 <aside class="stack side">
  <div class="panel stack">
   <h2>Inspect a track</h2>
   <label>Identity<select id="multiFocus"></select></label>
   <div class="two">
    <label>Trail (frames)<input type="number" id="multiTail" value="22" min="0" max="500"></label>
    <label class="check"><input type="checkbox" id="multiCoast" checked>Predictions</label>
   </div>
   <div id="multiKpis" class="kpis"></div>
   <button id="multiJump" class="round">Next interruption</button>
  </div>
  <div class="panel stack">
    <h2>Tracking settings</h2>
    <div class="two">
     <label>Max gap (ms)<input type="number" id="multiGap" min="0" max="5000" value="400"></label>
     <label>Max active IDs<input type="number" id="multiMax" min="1" max="32" value="12"></label>
    </div>
    ${Studio.detectorUI("m")}
    <details id="multiReference"><summary>Scoring with labels</summary>
     <div class="stack"><label>Match radius (px)<input type="number" id="multiRadius" min=".1" max="10000" step="any" value="10"></label>
     <label>Complete target CSV for local video<input id="multiCSV" type="file" accept=".csv"></label>
     <button id="multiClear" class="link">Clear CSV</button>
     <div class="muted">Use frame_index, target_id, x_px, y_px, visible. Label every target in each reviewed frame. Use positive integer IDs. Add occluded (0 or 1) for partial overlaps.</div></div>
    </details>
    <button class="round primary" id="multiRerun">Run again</button>
   </div>
 </aside>
</div>
<div class="panel result" id="multiResults" hidden>
 <div class="headRow"><h2>Identity evaluation</h2><div id="multiLinks"></div></div>
 <p id="multiSummary"></p>
 <div id="multiScoreWrap" class="scroll"><table id="multiScores"></table></div>
 <p id="multiNote"></p>
</div>`,
    init,
  );
  function init() {
    const canvas = $("multiCanvas"),
      ctx = canvas.getContext("2d");
    const colors = [
      "#76ebff",
      "#ffdb6d",
      "#caaaff",
      "#7ff3ad",
      "#ff90b5",
      "#e2f5ff",
    ];
    const colour = (id) => colors[(id - 1) % colors.length];
    let data,
      source,
      rows,
      series,
      maps,
      seq = 0;
    const track = transport("mot", draw);
    function selected(id) {
      return !$("multiFocus").value || id === Number($("multiFocus").value);
    }
    async function draw(i) {
      if (!data) return;
      const token = ++seq;
      const t = data.detail.frames[i];
      const current = rows[i];
      $("multiStamp").textContent =
        "Frame " +
        i +
        " / " +
        (rows.length - 1) +
        "    ·    " +
        fmt(t.time_ms / 1000, 3, " s");
      $("multiVisible").textContent =
        t.measured + " observed · " + (t.active - t.measured) + " predicted";
      for (const [id, bar] of maps) {
        const c = bar.getContext("2d"),
          q = bar.width / rows.length;
        c.clearRect(0, 0, bar.width, bar.height);
        for (const r of series.get(id)) {
          c.fillStyle = r.state === "coast" ? "#aebccd" : "#2482d5";
          c.fillRect(r.frame_index * q, 7, Math.max(q, 1), 25);
        }
        c.fillStyle = "#101921";
        c.fillRect(q * (i + 0.5) - 2, 0, 4, bar.height);
        bar.parentNode.classList.toggle("dimmed", !selected(id));
      }
      try {
        const img = await frame(data.preview, i);
        if (token !== seq) return;
        const scale = canvas.width / 640;
        ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
        for (const r of current) {
          const id = r.track_id,
            ghost = r.state === "coast",
            c = colour(id);
          if (!selected(id) || (ghost && !$("multiCoast").checked)) continue;
          const n = Math.min(
            500,
            Math.max(0, Math.floor(Number($("multiTail").value))),
          );
          ctx.save();
          ctx.strokeStyle = c;
          ctx.lineWidth = 2.2 * scale;
          for (let j = Math.max(1, i - n + 1); j <= i; j++) {
            const u = rows[j - 1].find((t) => t.track_id === id),
              v = rows[j].find((t) => t.track_id === id);
            if (!u || !v) continue;
            const gap = u.state === "coast" || v.state === "coast";
            if (gap && !$("multiCoast").checked) continue;
            ctx.globalAlpha = 0.3 + 0.7 * (1 - (i - j) / Math.max(n, 1));
            ctx.setLineDash(gap ? [1 * scale, 3 * scale] : []);
            ctx.beginPath();
            ctx.moveTo(u.x_px, u.y_px);
            ctx.lineTo(v.x_px, v.y_px);
            ctx.stroke();
          }
          ctx.globalAlpha = 1;
          ctx.setLineDash(ghost ? [5 * scale, 3 * scale] : []);
          ctx.beginPath();
          ctx.arc(r.x_px, r.y_px, r.radius_px + 4 * scale, 0, Math.PI * 2);
          ctx.stroke();
          const tag = "#" + id;
          ctx.font = "bold " + 12 * scale + "px system-ui";
          const w = ctx.measureText(tag).width + 12 * scale;
          const x = Math.max(0, Math.min(r.x_px - w / 2, canvas.width - w));
          const y = Math.max(
            0,
            Math.min(
              canvas.height - 19 * scale,
              r.y_px +
                (id % 2 ? -r.radius_px - 26 * scale : r.radius_px + 8 * scale),
            ),
          );
          ctx.fillStyle = c;
          ctx.fillRect(x, y, w, 18 * scale);
          ctx.fillStyle = "#09131e";
          ctx.fillText(tag, x + 6 * scale, y + 13 * scale);
          ctx.restore();
        }
      } catch (e) {
        if (token === seq) alertUser(e.message);
      }
    }
    function drawTracks() {
      const list = $("multiRows");
      list.replaceChildren();
      maps = new Map();
      const ids = data.detail.identities;
      const displayed =
        ids.length < 81
          ? ids
          : ids.filter((t) => selected(t.track_id)).slice(0, 80);
      $("multiHint").textContent =
        displayed.length + " of " + ids.length + " IDs";
      for (const r of displayed) {
        const id = r.track_id;
        const row = el("div", undefined, "trackRow"),
          btn = el("button", "#" + id, "link"),
          bar = el("canvas");
        const focus = () => {
          $("multiFocus").value = id;
          drawTracks();
        };
        btn.onclick = () => {
          focus();
          track.move(r.first);
        };
        bar.width = 1450;
        bar.height = 40;
        bar.setAttribute("aria-label", "Track " + id + " time bar");
        bar.onclick = (e) => {
          const rect = bar.getBoundingClientRect(),
            f = Math.floor(
              ((e.clientX - rect.left) * rows.length) / rect.width,
            );
          focus();
          track.move(f);
        };
        row.append(btn, bar, el("span", r.measured + " obs.", "muted"));
        list.append(row);
        maps.set(id, bar);
      }
    }
    function load(file) {
      return task("Matching target identities", async () => {
        track.stop();
        const obj = {
          detector: Studio.detector("m"),
          options: {
            coast_ms: number("multiGap"),
            max_tracks: number("multiMax"),
            score_radius_px: number("multiRadius"),
          },
        };
        const labels = $("multiCSV").files[0];
        if (file && labels?.size > 4000000)
          throw Error("Choose a reference CSV up to 4 MB.");
        const files = file ? (labels ? [file, labels] : [file]) : undefined;
        data = await request(file ? "multi/open" : "multi/example", obj, files);
        source = file;
        const m = data.summary,
          c = data.configuration;
        $("multiSource").textContent =
          c.source + " · " + c.width + " × " + c.height;
        Studio.resizeCanvas(canvas, c.width, c.height);
        rows = data.detail.frames.map(() => []);
        series = new Map();
        for (const r of data.detail.tracks) {
          rows[r.frame_index].push(r);
          if (!series.has(r.track_id)) series.set(r.track_id, []);
          series.get(r.track_id).push(r);
        }
        select("multiFocus", [
          ["", "All identities"],
          ...data.detail.identities.map((r) => [
            r.track_id,
            "Track " + r.track_id + " · " + r.measured + " observations",
          ]),
        ]);
        drawTracks();
        kpis("multiKpis", [
          ["Identities", m.track_count],
          ["Peak active", m.peak],
          ["Recoveries", m.recoveries],
          ["IDF1", pct(m.scores[0]?.idf1)],
        ]);
        $("multiJump").disabled = !m.coasts;
        $("multiResults").hidden = false;
        $("multiScoreWrap").hidden = !m.scores.length;
        const s = m.scores[0];
        $("multiSummary").textContent =
          m.measured +
          " observations · " +
          m.coasts +
          " predicted positions · " +
          m.ambiguous +
          " ambiguous components · " +
          m.rejected +
          " dropped at capacity. " +
          (s
            ? s.labelled_frames +
              " labelled frames at a " +
              c.score_radius_px +
              " px match radius."
            : "No independent labels were supplied. Supply a CSV and run again to score identities.");
        table(
          "multiScores",
          [
            "Condition",
            "Matches",
            "Misses",
            "Extra",
            "ID switches",
            "Precision",
            "Recall",
            "IDF1",
            "MOTA",
            "RMSE (px)",
          ],
          m.scores.map((v) => [
            v.method,
            v.matches,
            v.misses,
            v.false_positives,
            v.switches,
            pct(v.precision),
            pct(v.recall),
            pct(v.idf1),
            pct(v.mota),
            fmt(v.rmse_px),
          ]),
        );
        $("multiNote").textContent =
          m.scores.length === 3
            ? "At frame 64 two markers coincide. Reversal changes only their reference identities after that frame. The images are identical, yet the correct answer changes."
            : "Predicted positions are excluded from measured counts and evaluation.";
        if (s?.episodes)
          $("multiNote").textContent =
            "Motion retained " +
            s.retained +
            " identities over " +
            s.episodes +
            " annotated interruptions. " +
            s.changed +
            " changed identity, " +
            s.missed_boundary +
            " lacked a measured boundary and " +
            s.unlabelled_boundary +
            " lacked an adjacent reference frame.";
        links($("multiLinks"), data.study_id, [
          ...(s?.episodes ? [["interruptions.csv", "Interruptions CSV"]] : []),
          ["tracks.csv", "Tracks CSV"],
          ...(s ? [["labels.csv", "Labels CSV"]] : []),
        ]);
        track.set(data.detail.frames.map((r) => r.time_ms));
        if (!file) track.move(54);
      });
    }
    $("multiFile").onchange = (e) => {
      const f = e.target.files[0];
      e.target.value = "";
      if (f) load(f);
    };
    $("multiRerun").onclick = () => load(source);
    $("multiExample").onclick = () => load();
    $("multiClear").onclick = () => {
      $("multiCSV").value = "";
    };
    $("multiFocus").onchange = () => {
      if (data) {
        drawTracks();
        track.move(track.i);
      }
    };
    $("multiTail").onchange = $("multiCoast").onchange = () =>
      track.move(track.i);
    $("multiJump").onclick = () => {
      for (let j = 1; j <= rows.length; j++) {
        const k = (j + track.i) % rows.length;
        if (
          rows[k].some(
            (t) =>
              selected(t.track_id) &&
              t.state === "coast" &&
              !rows[k - 1]?.some(
                (b) => b.track_id === t.track_id && b.state === "coast",
              ),
          )
        )
          return track.move(k);
      }
    };
    load();
    return { hide: track.stop };
  }
})();
