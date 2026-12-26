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
    select,
    table,
  } = Studio;
  register(
    "tune",
    "Auto-tune",
    "Automatic parameter search",
    "Select a detector and filters on development data. Compare the locked preset with the default on separate recordings.",
    `<div class="split">
  <div class="stack">
   <div class="panel stack">
    <div class="headRow"><h2>Held-out comparison</h2><span class="tag" id="tuneSource"></span></div>
    <div id="tuneStats" class="kpis"></div>
    <div class="caption"><strong>Loss by recording (px) · lower is better</strong><div><span class="dotKey"></span>Default&nbsp;&nbsp; <span class="dotKey blue"></span>Selected</div></div>
    <div id="tuneBars"></div>
    <div class="hintBox" id="tuneReading"></div>
    <details><summary>Inspect individual recordings</summary><div class="scroll"><table id="tuneTable"></table></div></details>
    <div id="tuneLinks"></div>
   </div>
   <div class="panel stack">
    <div class="headRow"><h2>Selected preset</h2><span id="tuneChosen" class="tag"></span></div>
    <div id="tuneParams" class="scroll"><table id="tuneParamsTable"></table></div>
    <p id="tuneConfig"></p>
    <div class="tools">
     <button id="tuneDemo" class="round primary">Apply to a new demo</button>
     <label class="round">Analyze another video<input type="file" id="tuneTry" accept="video/*,.mkv,.avi" hidden></label>
     <label class="round">Load preset JSON<input type="file" id="tuneRestore" accept=".json" hidden></label>
    </div>
    <div id="tuneRun" class="hintBox" hidden></div>
   </div>
  </div>
  <aside class="side stack">
   <div class="panel stack">
    <h2>Search settings</h2>
    <label>Input recordings<select id="tuneInput"><option value="example">Synthetic benchmark</option><option value="open">Two local videos</option></select></label>
    <div id="tuneSynthetic" class="stack">
     <label>Starting seed<input id="tuneSeed" type="number" value="4100" min="0" max="4294966796"></label>
     <div class="muted">5 development clips · 15 test clips. The clips cover a turn, a change in brightness, a distractor, a short occlusion and a small stationary target.</div>
    </div>
    <div id="tuneLocal" class="stack" hidden>
     <label>Development video<input type="file" id="tuneDev" accept="video/*,.avi,.mkv"></label>
     <label>Development labels<input type="file" id="tuneDevCSV" accept=".csv"></label>
     <label>Held-out video<input type="file" id="tuneTest" accept="video/*,.avi,.mkv"></label>
     <label>Held-out labels<input type="file" id="tuneTestCSV" accept=".csv"></label>
     <div class="muted">Use independent sessions with at least five visible labels each. Export the two CSVs from <a href="#review">Video labels</a>. Use a fresh evaluation set after any manual adjustment.</div>
    </div>
    <div class="two">
     <label>Error cap (px)<input id="tuneCap" type="number" value="25" step="any" min="1" max="10000"></label>
     <label>Kalman share (%)<input id="tuneWeight" type="number" value="75" step="any" min="0" max="100"></label>
    </div>
    <button id="tuneStart" class="round primary">Run parameter search</button>
   </div>
   <div class="panel stack">
    <h2>Selection rule</h2>
    <div class="muted">Each visible position contributes capped distance. Missing positions incur the full cap. Raw measurements carry 20% of the weight. EMA and Kalman share 80%.</div>
    <div class="muted">A false detection on a hidden target adds up to a quarter of the cap per clip. Each recording contributes equally. Ties follow the fixed grid order.</div>
    <div class="muted">Only the default and the selected preset are tested. The application keeps the original defaults unchanged.</div>
   </div>
  </aside>
 </div>
 <div class="panel result" id="tuneRankPanel">
  <div class="headRow"><h2>Development ranking</h2><select id="tuneGroup" aria-label="Filter by detector profile"></select></div>
  <p id="tuneRankNote"></p>
  <div class="scroll" id="rankScroll"><table id="tuneRank"></table></div>
 </div>`,
    init,
  );
  function init() {
    let study, active;
    function drawRanking() {
      const profile = $("tuneGroup").value;
      const items = study.detail.ranking.filter(
        (r) => !profile || r.profile === profile,
      );
      table(
        "tuneRank",
        [
          "Rank",
          "Profile",
          "EMA (ms)",
          "Noise (px)",
          "Accel. SD (px/s²)",
          "Raw coverage",
          "Loss (px)",
        ],
        items.map((r) => [
          r.rank,
          r.profile,
          r.ema_tau_ms,
          r.measurement_sd_px,
          r.acceleration_sd_px_s2,
          pct(r.raw_coverage),
          fmt(r.loss_px, 4),
        ]),
      );
      $("tuneRankNote").textContent =
        items.length +
        " of " +
        study.summary.candidates +
        " candidates · " +
        study.summary.dev_count +
        " development recordings. Held-out results never determine the rank.";
      $("rankScroll").scrollTop = 0;
    }
    function configure(preset, description) {
      active = preset;
      const d = preset.detector,
        f = preset.filter;
      $("tuneChosen").textContent = description;
      $("tuneRun").hidden = true;
      table(
        "tuneParamsTable",
        [
          "Shape",
          "Hue",
          "S min",
          "V min",
          "Area (px²)",
          "EMA (ms)",
          "Noise (px)",
          "Accel. SD (px/s²)",
        ],
        [
          [
            d.shape,
            d.hue_low + "–" + d.hue_high,
            d.saturation_min,
            d.value_min,
            d.min_area_px2,
            f.ema_tau_ms,
            f.measurement_sd_px,
            f.acceleration_sd_px_s2,
          ],
        ],
      );
      $("tuneConfig").textContent =
        "The active preset applies only to a new run. Existing recordings and the search results above stay unchanged.";
    }
    function bars(rows) {
      const group = $("tuneBars");
      group.replaceChildren();
      const worst = Math.max(
        0.00001,
        ...rows.flatMap((r) => [r.default_loss_px, r.selected_loss_px]),
      );
      for (const r of rows) {
        const item = el("div", undefined, "comparisonRow"),
          lane = el("div", undefined, "lossLane");
        const title = "#" + r.clip + "  " + r.scene.replaceAll("_", " ");
        item.append(el("span", title), lane);
        for (const key of ["default", "selected"]) {
          const strip = el(
            "span",
            undefined,
            key === "default" ? "" : "chosen",
          );
          strip.style.width = (100 * r[key + "_loss_px"]) / worst + "%";
          lane.append(strip);
        }
        item.append(
          el("span", fmt(r.default_loss_px) + " → " + fmt(r.selected_loss_px)),
        );
        item.title =
          title +
          " · " +
          fmt(r.default_loss_px, 4) +
          " → " +
          fmt(r.selected_loss_px, 4) +
          " px";
        group.append(item);
      }
    }
    async function run() {
      const example = $("tuneInput").value === "example";
      const files = example
        ? undefined
        : ["tuneDev", "tuneDevCSV", "tuneTest", "tuneTestCSV"].map(
            (k) => $(k).files[0],
          );
      if (files?.some((v) => !v))
        throw Error("Select a video and label CSV for each set.");
      if (files && (files[1].size > 2000000 || files[3].size > 2000000))
        throw Error("Select CSV files up to 2 MB each.");
      const params = {
        seed: example ? number("tuneSeed") : 4100,
        miss_px: number("tuneCap"),
        kalman_weight: number("tuneWeight") / 100,
      };
      study = await request("tune/" + $("tuneInput").value, params, files);
      const m = study.summary,
        c = study.configuration;
      $("tuneSource").textContent =
        c.source + " · " + m.held_count + " held out";
      kpis("tuneStats", [
        ["Default loss", fmt(m.default_loss_px, 2, " px")],
        ["Selected loss", fmt(m.selected_loss_px, 2, " px")],
        ["Relative gain", pct(m.relative_gain)],
        ["Raw coverage", pct(m.selected_coverage)],
      ]);
      bars(study.detail.heldout);
      table(
        "tuneTable",
        [
          "Clip",
          "Condition",
          "Default (px)",
          "Selected (px)",
          "Raw coverage",
          "Kalman RMSE (px)",
          "Kalman coverage",
        ],
        study.detail.heldout.map((r) => [
          r.clip,
          r.scene.replaceAll("_", " "),
          fmt(r.default_loss_px, 3),
          fmt(r.selected_loss_px, 3),
          pct(r.selected_raw_coverage),
          fmt(r.selected_kalman_rmse_px),
          pct(r.selected_kalman_coverage),
        ]),
      );
      const issue =
        m.selected_coverage < 0.5
          ? " Low raw coverage. Inspect the target colour and size."
          : m.change_px >= -1e-9
            ? " The search did not reduce test loss."
            : "";
      $("tuneReading").textContent =
        m.improved +
        " improved · " +
        m.worse +
        " worse · " +
        (m.held_count - m.improved - m.worse) +
        " tied. Raw coverage " +
        pct(m.default_coverage) +
        " → " +
        pct(m.selected_coverage) +
        ". " +
        (example
          ? "These results apply to rendered clips."
          : "This comparison describes a single held-out recording.") +
        issue;
      select("tuneGroup", [
        ["", "All profiles"],
        ...study.detail.profiles.map((r) => [r.profile, r.profile]),
      ]);
      drawRanking();
      links($("tuneLinks"), study.study_id, [
        ["preset.json", "Preset JSON"],
        ["ranking.csv", "Ranking CSV"],
      ]);
      configure(c.preset, "Candidate " + m.winner.candidate);
    }
    function runLink(rid) {
      const a = el("a", "Open the new run in the workbench →");
      a.href = "/?run=" + rid;
      $("tuneRun").replaceChildren(a);
      $("tuneRun").hidden = false;
    }
    $("tuneGroup").onchange = drawRanking;
    $("tuneInput").onchange = () => {
      const example = $("tuneInput").value === "example";
      $("tuneLocal").hidden = example;
      $("tuneSynthetic").hidden = !example;
    };
    $("tuneStart").onclick = () =>
      task("Selecting a preset and checking held-out recordings", run);
    $("tuneRestore").onchange = (e) =>
      task("Validating preset", async () => {
        const f = e.target.files[0];
        e.target.value = "";
        if (!f) return;
        if (f.size > 16384) throw Error("Choose a preset JSON under 16 KiB.");
        const preset = await request(
          "tune/validate",
          JSON.parse(await f.text()),
        );
        configure(preset, "Imported preset");
      });
    $("tuneDemo").onclick = () =>
      task("Recording with this preset", async () => {
        if (!active) throw Error("Run a search or load a preset.");
        runLink((await request("tune/apply", active)).run_id);
      });
    $("tuneTry").onchange = (e) =>
      task("Analyzing with this preset", async () => {
        const f = e.target.files[0];
        e.target.value = "";
        if (!f) return;
        if (!active) throw Error("Run a search or load a preset.");
        if (!f.size || f.size > 128 * 1024 * 1024)
          throw Error("Choose a recording up to 128 MiB.");
        const response = await fetch("/api/video", {
          method: "POST",
          headers: {
            "Content-Type": "application/octet-stream",
            "X-Vista-Lab": "workbench",
            "X-Video-Bytes": String(f.size),
            "X-Preset": JSON.stringify(active),
          },
          body: f,
        });
        const data = await response.json();
        if (!response.ok) throw Error(data.error);
        runLink(data.run_id);
      });
    $("tuneStart").click();
    return {};
  }
})();
