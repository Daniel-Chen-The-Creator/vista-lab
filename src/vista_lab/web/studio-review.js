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
    saveFile,
    alertUser,
  } = Studio;
  register(
    "review",
    "Video labels",
    "Video annotation",
    "Place a reference centre on the disc, or mark the frame as hidden. Tracking stays blind to your labels.",
    '<div class="split"><div class="stack"><div class="panel">' +
      '<div class="tools"><label class="round primary">Open video<input id="reviewFile" type="file" accept="video/*,.mkv,.avi" hidden></label><button class="round" id="reviewExample">Practice clip</button><span class="push tag" id="clipLabel">No source</span></div>' +
      '<div class="stageVideo"><canvas id="markCanvas" class="scene" width="640" height="360" aria-label="Click target centre to annotate"></canvas><div class="darkMark" id="markStamp"></div></div>' +
      range("mark") +
      '<canvas class="timeline" id="markMap" width="1400" height="30" aria-label="Labelled frame coverage"></canvas><div class="caption"><span>Blue · centre &nbsp; Black · hidden &nbsp; Pale · unlabelled</span><span id="markCoord"></span></div></div>' +
      '<div class="panel"><div class="headRow"><h2>Reference frames</h2><span class="readout" id="draftInfo">No edits</span></div><div class="tools" style="margin:12px 0 0"><label class="round">Import CSV<input id="labelsIn" type="file" accept=".csv" hidden></label><button id="labelsOut" class="round">Save CSV</button><button class="round" id="useTruth">Use practice labels</button><button class="round" id="saveDraft">Save draft</button><label class="round">Compare second CSV<input type="file" accept=".csv" id="secondLabels" hidden></label></div></div></div>' +
      '<aside class="stack side"><div class="panel stack"><div class="headRow"><h2>Reference point</h2><span class="tag" id="markStatus">Unlabelled</span></div>' +
      '<div class="two"><label>X position (px)<input id="markX" type="number" step="any" min="0"></label><label>Y position (px)<input id="markY" type="number" step="any" min="0"></label></div>' +
      '<div class="two"><button id="markSet" class="round">Set centre</button><button id="markHide" class="round">Hidden · H</button><button id="markClear" class="round">Remove</button><button id="markUndo" class="round">Undo</button></div>' +
      '<label class="check"><input type="checkbox" id="autoStep">Advance after marking</label><label class="check"><input type="checkbox" id="revealRaw">Show detector centre</label>' +
      '<button class="link" id="nextGap">Next unlabelled frame</button></div>' +
      '<div class="panel stack"><div class="headRow"><h2>Review coverage</h2><span id="reviewCount" class="readout"></span></div><progress id="reviewProgress" max="1" value="0"></progress>' +
      '<label>Acceptance radius (px)<input id="targetLimit" type="number" min="0.01" max="100000" step="any" value="5"></label><button class="round primary" id="reviewScore">Score labels</button>' +
      Studio.detectorUI("r") +
      '<div class="muted">Use arrow keys to step. Frames remain in memory. Saved drafts reopen with the same video.</div></div></aside></div>' +
      '<div id="agreementResults" class="panel result" hidden><div class="headRow"><h2>Independent label review</h2><div id="agreementLinks"></div></div><p id="agreementSummary"></p><div class="tools" id="disputedFrames"></div></div><div id="reviewResults" class="panel result" hidden><div class="headRow"><h2>Label evaluation</h2><div id="reviewLinks"></div></div><p id="reviewSummary"></p><div class="scroll"><table id="reviewTable"></table></div><p>Inspect the largest raw errors</p><div class="tools" id="reviewWorst"></div></div>',
    init,
  );
  function init() {
    const canvas = $("markCanvas"),
      ctx = canvas.getContext("2d"),
      map = $("markMap");
    let clip,
      rows = new Map(),
      undo = [],
      rev = 0,
      dirty = false,
      img = null,
      loading = 0;
    const track = transport("mark", async (i) => {
      const seq = ++loading;
      img = null;
      paint();
      try {
        const next = await frame(clip.run_id, i);
        if (seq === loading) {
          img = next;
          paint();
        }
      } catch (e) {
        if (seq === loading) alertUser(e.message);
      }
    });
    function point(x, y, colour, r) {
      if (x == null) return;
      const scale = canvas.width / 640;
      ctx.beginPath();
      ctx.arc(x, y, r * scale, 0, Math.PI * 2);
      ctx.lineWidth = 3 * scale;
      ctx.strokeStyle = "#06172d";
      ctx.stroke();
      ctx.lineWidth = 1.5 * scale;
      ctx.strokeStyle = colour;
      ctx.stroke();
      ctx.fillStyle = colour;
      ctx.fillRect(x - scale * 1.5, y - scale * 1.5, scale * 3, scale * 3);
    }
    function paint() {
      if (!clip) return;
      const i = track.i,
        mark = rows.get(i),
        f = clip.frames[i];
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      if (img) ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
      if ($("revealRaw").checked) point(f.x, f.y, "#ffcc45", 16);
      if (mark?.visible) point(mark.x_px, mark.y_px, "#70ebff", 9);
      $("markStamp").textContent =
        "Frame " +
        i +
        " / " +
        (clip.frames.length - 1) +
        "    ·    " +
        fmt(f.t / 1000, 3, " s");
      $("markStatus").textContent = !mark
        ? "Unlabelled"
        : mark.visible
          ? "Visible"
          : "Hidden";
      $("markX").value = mark?.x_px ?? "";
      $("markY").value = mark?.y_px ?? "";
      $("markUndo").disabled = !undo.length;
      $("markClear").disabled = !mark;
      $("reviewProgress").max = clip.frames.length;
      $("reviewProgress").value = rows.size;
      $("reviewCount").textContent = rows.size + " / " + clip.frames.length;
      $("reviewScore").disabled = $("labelsOut").disabled = !rows.size;
      $("saveDraft").disabled = !dirty;
      $("draftInfo").textContent = dirty
        ? "Unsaved changes"
        : rev
          ? "Saved · revision " + rev
          : "No edits";
      const c = map.getContext("2d"),
        dx = map.width / clip.frames.length;
      c.clearRect(0, 0, map.width, map.height);
      for (const [k, r] of rows) {
        c.fillStyle = r.visible ? "#2586ca" : "#152534";
        c.fillRect(k * dx, 4, Math.max(dx - 1, 1), 22);
      }
      c.fillStyle = "#c65313";
      c.fillRect(i * dx, 0, Math.max(dx, 3), 30);
    }
    function sorted() {
      return Array.from(rows.values()).sort(
        (a, b) => a.frame_index - b.frame_index,
      );
    }
    function replace(list) {
      rows = new Map(list.map((r) => [r.frame_index, r]));
    }
    async function persist() {
      if (!dirty) return;
      const data = await request("review/draft", {
        run_id: clip.run_id,
        rows: sorted(),
        revision: rev,
      });
      rev = data.revision;
      dirty = false;
      paint();
    }
    function open(file) {
      return task(
        file ? "Decoding local video" : "Preparing practice clip",
        async () => {
          track.stop();
          await persist();
          const next = await request(
            file ? "review/open" : "review/example",
            { detector: Studio.detector("r") },
            file,
          );
          clip = next;
          rev = next.draft.revision;
          replace(next.draft.rows);
          undo = [];
          dirty = false;
          $("clipLabel").textContent =
            (file ? "Local video" : "Synthetic") +
            " · " +
            next.width +
            " × " +
            next.height;
          $("useTruth").hidden = !!file;
          $("agreementResults").hidden = $("reviewResults").hidden = true;
          Studio.resizeCanvas(canvas, clip.width, clip.height);
          $("markCoord").textContent = "";
          track.set(clip.frames.map((f) => f.t));
        },
      );
    }
    function edit(fn, step = false) {
      track.stop();
      undo.push({ i: track.i, rows: new Map(rows) });
      if (undo.length > 100) undo.shift();
      fn();
      dirty = true;
      $("agreementResults").hidden = $("reviewResults").hidden = true;
      paint();
      if (step && $("autoStep").checked) track.move(track.i + 1);
    }
    function set(x, y) {
      if (
        !Number.isFinite(x) ||
        !Number.isFinite(y) ||
        x < 0 ||
        y < 0 ||
        x >= clip.width ||
        y >= clip.height
      )
        return alertUser("Enter a centre inside the frame.");
      alertUser();
      edit(
        () =>
          rows.set(track.i, {
            frame_index: track.i,
            x_px: x,
            y_px: y,
            visible: 1,
          }),
        true,
      );
    }
    function coords(e) {
      const r = canvas.getBoundingClientRect();
      return [
        Math.max(
          0,
          Math.min(
            clip.width - 1,
            Math.round(((e.clientX - r.left) * clip.width) / r.width - 0.5),
          ),
        ),
        Math.max(
          0,
          Math.min(
            clip.height - 1,
            Math.round(((e.clientY - r.top) * clip.height) / r.height - 0.5),
          ),
        ),
      ];
    }
    canvas.onclick = (e) => {
      if (img && !track.playing) set(...coords(e));
      else if (clip) track.stop();
    };
    canvas.onpointermove = (e) => {
      if (clip) $("markCoord").textContent = coords(e).join(", ") + " px";
    };
    map.onclick = (e) =>
      track.move(
        Math.floor(
          ((e.clientX - map.getBoundingClientRect().left) *
            clip.frames.length) /
            map.clientWidth,
        ),
      );
    $("markSet").onclick = () =>
      set($("markX").valueAsNumber, $("markY").valueAsNumber);
    $("markHide").onclick = () =>
      edit(
        () =>
          rows.set(track.i, {
            frame_index: track.i,
            x_px: null,
            y_px: null,
            visible: 0,
          }),
        true,
      );
    $("markClear").onclick = () => edit(() => rows.delete(track.i));
    $("revealRaw").onchange = paint;
    $("markUndo").onclick = () => {
      const last = undo.pop();
      if (last) {
        rows = last.rows;
        dirty = true;
        $("agreementResults").hidden = $("reviewResults").hidden = true;
        track.move(last.i);
      }
    };
    $("nextGap").onclick = () => {
      for (let j = 1; j <= clip.frames.length; j++) {
        const k = (j + track.i) % clip.frames.length;
        if (!rows.has(k)) return track.move(k);
      }
    };
    $("reviewFile").onchange = (e) => {
      const f = e.target.files[0];
      e.target.value = "";
      if (f) open(f);
    };
    $("reviewExample").onclick = () => open();
    $("saveDraft").onclick = () => task("Saving labels", persist);
    $("useTruth").onclick = () => edit(() => replace(clip.practice));
    $("labelsOut").onclick = () =>
      saveFile(
        "labels.csv",
        [
          "frame_index,x_px,y_px,visible",
          ...sorted().map((r) =>
            [r.frame_index, r.x_px, r.y_px, r.visible].join(","),
          ),
        ].join("\n") + "\n",
      );
    $("labelsIn").onchange = (e) =>
      task("Checking labels", async () => {
        const f = e.target.files[0];
        e.target.value = "";
        if (!f) return;
        if (f.size > 2000000) throw Error("Use a label file below 2 MB.");
        const parsed = await request("review/parse", {
          run_id: clip.run_id,
          csv: await f.text(),
        });
        edit(() => replace(parsed));
      });
    $("targetLimit").onchange = () => {
      $("agreementResults").hidden = $("reviewResults").hidden = true;
    };
    $("secondLabels").onchange = (event) =>
      task("Comparing independent labels", async () => {
        const file = event.target.files[0];
        event.target.value = "";
        if (!file) return;
        track.stop();
        if (!rows.size) throw Error("Mark or import the first set of labels.");
        if (file.size > 2000000) throw Error("Use a label file below 2 MB.");
        const threshold = number("targetLimit");
        const data = await request("review/compare", {
          run_id: clip.run_id,
          rows: sorted(),
          csv: await file.text(),
          threshold,
        });
        const m = data.summary;
        $("agreementResults").hidden = false;
        $("agreementSummary").textContent =
          m.common +
          " shared frames · " +
          m.mismatches +
          " visibility disagreements · " +
          m.within +
          " of " +
          m.paired_visible +
          " visible pairs within " +
          threshold +
          " px · Median distance " +
          fmt(m.median_px, 2, " px") +
          ". Your labels are unchanged.";
        links($("agreementLinks"), data.study_id, [
          ["agreement.csv", "Agreement CSV"],
        ]);
        const queue = $("disputedFrames");
        queue.replaceChildren();
        for (const row of data.detail.disputes.slice(0, 12)) {
          const b = el(
            "button",
            "Frame " +
              row.frame_index +
              " · " +
              (row.reason === "visibility"
                ? "Visibility"
                : fmt(row.distance_px, 1, " px")),
            "round",
          );
          b.onclick = () => {
            track.move(row.frame_index);
            $("revealRaw").checked = false;
            paint();
            canvas.scrollIntoView({ block: "center" });
          };
          queue.append(b);
        }
        if (data.detail.disputes.length > 12)
          queue.append(el("span", "See the CSV for all differences.", "muted"));
        $("agreementResults").scrollIntoView({ block: "nearest" });
      });
    $("targetLimit").oninput = () => {
      $("agreementResults").hidden = $("reviewResults").hidden = true;
    };
    $("reviewScore").onclick = () =>
      task("Evaluating visible labels", async () => {
        track.stop();
        await persist();
        const threshold = number("targetLimit");
        const data = await request("review/score", {
          run_id: clip.run_id,
          rows: sorted(),
          threshold,
        });
        const m = data.summary;
        $("reviewResults").hidden = false;
        $("reviewSummary").textContent =
          m.visible +
          " visible · " +
          m.hidden +
          " hidden · " +
          m.unlabelled +
          " unlabelled · " +
          m.common +
          " shared · " +
          m.raw_misses +
          " raw misses. Missing positions fail the radius test.";
        table(
          "reviewTable",
          [
            "Method",
            "Compared",
            "Coverage",
            "RMSE (px)",
            "Paired (px)",
            "P95 (px)",
            "Within " + threshold + " px",
          ],
          m.methods.map((r) => [
            r.method,
            r.compared,
            pct(r.coverage),
            fmt(r.rmse_px),
            fmt(r.paired_rmse_px),
            fmt(r.p95_px),
            pct(r.in_tolerance),
          ]),
        );
        links($("reviewLinks"), data.study_id, [["errors.csv", "Error CSV"]]);
        $("reviewWorst").replaceChildren();
        const bad = data.detail.errors
          .filter((e) => e.visible)
          .sort(
            (a, b) =>
              (b.raw_error_px ?? Infinity) - (a.raw_error_px ?? Infinity),
          )
          .slice(0, 5);
        for (const item of bad) {
          const b = el(
            "button",
            "Frame " +
              item.frame_index +
              " · " +
              (item.raw_error_px == null
                ? "Miss"
                : fmt(item.raw_error_px, 1, " px")),
            "round",
          );
          b.onclick = () => {
            $("revealRaw").checked = true;
            track.move(item.frame_index);
            canvas.scrollIntoView({ block: "center" });
          };
          $("reviewWorst").append(b);
        }
        $("reviewResults").scrollIntoView({ block: "nearest" });
      });
    window.addEventListener("keydown", (e) => {
      if (
        !clip ||
        Studio.active !== "view-review" ||
        Studio.busy ||
        $("archive").open ||
        ["INPUT", "SELECT"].includes(e.target.tagName)
      )
        return;
      if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
        track.move(track.i + (e.key === "ArrowRight" ? 1 : -1));
        e.preventDefault();
      }
      if (!e.metaKey && !e.ctrlKey && e.key.toLowerCase() === "h")
        $("markHide").click();
    });
    window.addEventListener("beforeunload", (e) => {
      if (dirty) {
        e.preventDefault();
        e.returnValue = "";
      }
    });
    open();
    return { hide: track.stop };
  }
})();
