"""Data-driven academic report for paired runs. All axes and counts use recorded values."""

from __future__ import annotations

import math
from pathlib import Path

import pandas as pd

from .benchmark import LABELS
from .board import calibrate_board, synthetic_board
from .db import Store
from .filters import ALGORITHMS
from .model import HORIZONS
from .publication import BLACK, BLUE, BOLD, LEFT, MONO, RIGHT, SPAN, Paper
from .replay import NAMES
from .report import fmt, trace
from .scoring import error_px


def number(v, digits=2):
    return fmt(float(v), digits) if pd.notna(v) and math.isfinite(float(v)) else "N/A"


class Study:
    def __init__(self, store, manifest, df, summary, pairs):
        self.store = store
        self.m = manifest
        self.cfg = manifest["config"]
        self.seeds = self.cfg[manifest["split"] + "_seeds"]
        self.scenes = self.cfg["scenes"]
        self.df = df
        self.summary = summary.set_index(["scene", "algorithm", "metric"])
        self.pairs = pairs.set_index(["scene", "algorithm", "metric"])
        self.k = len(self.seeds)
        self.total = len(manifest["runs"])
        self.comparison = (
            "instant"
            if self.cfg["detector"].get("association", "instant") == "instant"
            else "trend"
        )

    def entry(self, scene, method, metric, column="mean"):
        key = (scene, method, metric)
        return self.summary.loc[key, column] if key in self.summary.index else float("nan")

    def delta(self, scene, method, metric):
        k = (scene, method, metric)
        if k not in self.pairs.index:
            return "N/A"
        row = self.pairs.loc[k]
        return f"{row.mean_delta:+.2f} ({number(row.sd_delta)})"

    def spread(self, scene, method, metric):
        a, b = (self.entry(scene, method, metric, key) for key in ("mean", "sd"))
        if pd.isna(a):
            return "N/A"
        return f"{number(a)} ({number(b)})"

    def experiment(self, scene, algorithm="raw", *, worst=False):
        rows = self.df[(self.df.scene == scene) & (self.df.algorithm == algorithm)]
        row = rows.sort_values("rmse_px", ascending=False).iloc[0] if worst else rows.iloc[0]
        return self.store.load(row.run_id)

    def title(self, p: Paper):
        p.next_page()
        p.text(LEFT, 47, "VISTA Lab", 15, BOLD)
        p.text(RIGHT, 47, "EXPERIMENTAL STUDY", 10, BOLD, align="right")
        p.line(LEFT, 65, RIGHT, 65, BLACK, 0.8)
        p.text(LEFT - 2, 140, "Jitter, delay and", 47, BOLD)
        p.text(LEFT - 2, 192, "motion prediction", 47, BOLD)
        p.paragraph(
            LEFT,
            235,
            "A paired evaluation of single-target tracking in synthetic video",
            SPAN,
            17,
            22,
            bottom=263,
        )
        p.fill(LEFT, 295, SPAN, 85, BLUE)
        counts = [
            (self.total, "Sequences"),
            (len(self.scenes), "Scenes"),
            (self.total * self.cfg["frames"], "Input frames"),
        ]
        for i, (n, label) in enumerate(counts):
            x = LEFT + 17 + 170 * i
            p.text(x, 338, f"{n:,}", 29, BOLD)
            p.text(x, 362, label, 10.5)
        p.block(
            428,
            "Research question",
            "How much stationary jitter does smoothing remove? What delay and peak error does it introduce when motion reverses? All estimators use the same causal detector, so the comparison isolates their response to identical observations.",
            505,
        )
        if self.entry("stationary", "raw", "jitter_px") > 0 and "turn" in self.scenes:
            reductions = [
                100
                * (
                    1
                    - self.entry("stationary", a, "jitter_px")
                    / self.entry("stationary", "raw", "jitter_px")
                )
                for a in ("ema", "kalman")
            ]
            delays = [self.entry("turn", a, "turn_delay_ms") for a in ("ema", "kalman")]
            answer = (
                f"Compared with raw centres, exponential smoothing reduced mean radial jitter by {number(reductions[0], 1)}% and the Kalman filter by {number(reductions[1], 1)}%. "
                f"Their mean reversal delays were {number(delays[0], 1)} and {number(delays[1], 1)} ms, respectively. "
                "These averages describe the simulated sequences and the specified filter settings."
            )
        else:
            answer = "The selected subset cannot answer both questions. Interpret the reported coverage and errors only within the recorded scenes."
        p.block(542, "Principal findings", answer, 638)
        split = "Held-out test set" if self.m["split"] == "test" else "Development set"
        p.line(LEFT, 656, RIGHT, 656, BLACK, 0.5)
        p.text(
            LEFT,
            684,
            f"{split}   /   {self.k} seeds per scene   /   {self.cfg['fps']:g} Hz   /   {self.cfg['width']} x {self.cfg['height']} px",
            11,
            BOLD,
        )
        p.text(
            LEFT,
            712,
            "Synthetic observations only. No physical grasp or camera measurements were collected.",
            10.5,
        )
        p.footer()

    def methods(self, p):
        p.page(
            "01   Methods",
            "Experimental design",
            "A seeded renderer supplies images. A single detector supplies accepted observations. Reference positions and visibility enter only after estimation.",
        )
        c = self.cfg
        d = c["detector"]
        f = c["filter"]
        rule = (
            "the last measured displacement"
            if self.comparison == "instant"
            else "a robust short-term motion trend"
        )
        p.block(
            212,
            "Input and detection",
            f"Each sequence has {c['frames']} frames and a disc of radius {c['radius']} px. Independent horizontal and vertical rendering perturbations have a standard deviation of 1.7 px before rounding. The detector thresholds hue between {d.get('hue_low', 4)} and {d.get('hue_high', 26)} in OpenCV units, rejects small contours, then ranks plausible candidates using {rule}.",
            312,
        )
        p.block(
            336,
            "Position and uncertainty",
            f"Raw returns accepted centroids. The exponential moving average (EMA) weights a new sample by 1 - exp(-dt / tau), with tau = {f['ema_tau_ms']:g} ms. The Kalman state contains two coordinates and two velocities. The first centre starts the filter with zero velocity and a velocity standard deviation of {f['initial_speed_sd_px_s']:g} px/s per axis.",
            431,
        )
        p.block(
            463,
            "Model assumptions",
            f"Independent position noise has standard deviation {f['measurement_sd_px']:g} px. A random acceleration with standard deviation {f['acceleration_sd_px_s2']:g} px/s² acts over each time step. The filter propagates velocity through missing data while EMA holds its last position. Both discard state after {d.get('coast_ms', 350):g} ms without a detection.",
            555,
        )
        p.block(
            591,
            "Evaluation unit",
            "Compute each metric per sequence, then average equally over the seeds in a scene. Parentheses give sample standard deviations across sequences. Signed contrasts subtract Raw within each seed. Reusing seeds across scenes can induce dependence. No pooled significance test is claimed.",
            685,
        )
        p.text(
            LEFT,
            715,
            "The accompanying tables contain per-sequence metrics and paired differences.",
            10,
        )

    def accuracy(self, p):
        p.page(
            "02   Position error",
            "Common-frame accuracy",
            "Each method is scored on the intersection of frames with known reference positions and valid outputs from all three estimators.",
        )
        rows = []
        for s in self.scenes:
            count = self.entry(s, "raw", "common_rmse_px", "support")
            rows.append(
                [LABELS[s], int(count), *[self.spread(s, a, "common_rmse_px") for a in ALGORITHMS]]
            )
        p.table(
            205,
            ["Scene", "Frames", "Raw (px)", "EMA (px)", "Kalman (px)"],
            rows,
            [109, 63, 116, 116, 116],
            height=25,
            size=10,
        )
        p.text(
            LEFT,
            427,
            "Frame counts are summed across sequences. RMSE is the square root of mean squared radial error.",
            9.8,
        )
        p.text(LEFT, 468, "Within-sequence differences from Raw", 15, BOLD)
        paired = [
            [
                LABELS[s],
                int(self.entry(s, "raw", "common_rmse_px", "valid_sequences")),
                self.delta(s, "ema", "common_rmse_px"),
                self.delta(s, "kalman", "common_rmse_px"),
            ]
            for s in self.scenes
        ]
        p.table(
            484,
            ["Scene", "Pairs", "EMA - Raw (px)", "Kalman - Raw (px)"],
            paired,
            [138, 76, 153, 153],
            height=24,
            size=10,
        )
        p.paragraph(
            LEFT,
            701,
            "A negative difference indicates lower error than Raw. A positive difference indicates higher error. Samples without a reference or a common estimate contribute to neither side.",
            size=10,
            leading=14,
            bottom=720,
        )

    def coverage(self, p):
        p.page(
            "03   Coverage",
            "When observations disappear",
            "A valid position may be a prediction. A visible miss requires a labelled visible frame without a raw detection. These outcomes have different denominators.",
        )

        def rate(s, a, key):
            v = self.entry(s, a, key)
            return number(v * 100, 1) + "%" if pd.notna(v) else "N/A"

        rows = []
        for s in self.scenes:
            total = int(self.entry(s, "raw", "visible_miss_rate", "support"))
            rows.append(
                [
                    LABELS[s],
                    total,
                    rate(s, "raw", "visible_miss_rate"),
                    *[rate(s, a, "coverage") for a in ALGORITHMS],
                ]
            )
        p.table(
            210,
            ["Scene", "Visible n", "Miss rate", "Raw", "EMA", "Kalman"],
            rows,
            [116, 82, 81, 80, 80, 81],
            height=24,
            size=10,
        )
        p.text(
            LEFT,
            423,
            f"Coverage uses all {self.cfg['frames'] * self.k:,} input frames per scene. The miss rate is shared by all methods.",
            10,
        )
        p.text(LEFT, 466, "RMSE on each method's own outputs", 15, BOLD)
        rows = []
        for s in self.scenes:
            values = []
            for a in ALGORITHMS:
                values.append(
                    number(self.entry(s, a, "rmse_px"))
                    + " / "
                    + str(int(self.entry(s, a, "rmse_px", "support")))
                )
            rows.append([LABELS[s], *values])
        p.table(
            482,
            ["Scene", "Raw (px / n)", "EMA (px / n)", "Kalman (px / n)"],
            rows,
            [118, 134, 134, 134],
            height=24,
            size=10,
        )
        p.paragraph(
            LEFT,
            700,
            "Each cell gives the mean sequence RMSE and total scored positions. A filter can reduce missingness while introducing large errors during the gap.",
            size=10,
            leading=14,
            bottom=720,
        )

    def reversal(self, p):
        p.page(
            "04   Temporal response",
            "Jitter and reversal lag",
            "Stationary jitter is the root mean squared distance from the sequence mean. Lag measures a shift in the timing of the horizontal maximum.",
        )
        rows = []
        for a in ALGORITHMS:
            rows.append(
                [
                    NAMES[a],
                    self.spread("stationary", a, "jitter_px"),
                    self.spread("turn", a, "turn_delay_ms"),
                    self.spread("turn", a, "turn_peak_error_px"),
                ]
            )
        p.table(
            210,
            ["Estimator", "Jitter (px)", "Delay (ms)", "Peak error (px)"],
            rows,
            [110, 124, 144, 142],
            height=29,
        )
        p.paragraph(
            LEFT,
            350,
            "Within 350 ms of the true reversal, take the first maximum of estimated x on common frames and subtract the true peak time. A negative value means the estimate peaked early. Peak error is the largest radial residual in the same window.",
            size=10.5,
            leading=15,
            bottom=396,
        )
        exp = self.experiment("turn")
        refs = [s for s in exp.samples if s.reference and s.reference.x is not None]
        apex = max(refs, key=lambda s: s.reference.x).observation.stamp.t_ms
        near = [s for s in refs if abs(s.observation.stamp.t_ms - apex) <= 500]
        series = {
            NAMES[a]: [((s.observation.stamp.t_ms - apex) / 1000, s.estimates[a].x) for s in near]
            for a in ALGORITHMS
        }
        trace(p, series, 442, 123, "Horizontal position (px) relative to turn time (s)")
        p.block(
            635,
            "Response versus computation",
            f"The trace shows seed {exp.meta['seed']}, with time zero at the reference reversal. Timing is sampled at {1000 / self.cfg['fps']:.2f} ms per frame. Averaging frame-level delays across seeds produces fractional values. This is distinct from the processing cost of an update.",
            719,
        )

    def forecast(self, p):
        tol = self.cfg["tolerance_ms"]
        p.page(
            "05   Forecasts",
            "How far ahead can we predict?",
            f"At each horizon, compare holding the current position with constant-velocity extrapolation. Match the nearest future label within {tol:g} ms.",
        )
        rows = []
        for s in self.scenes:
            for a in ALGORITHMS:
                values = []
                for h in HORIZONS:
                    values.append(
                        " / ".join(
                            number(self.entry(s, a, f"{method}_{h}_rmse_px"))
                            for method in ("hold", "cv")
                        )
                    )
                rows.append([LABELS[s] if a == "raw" else "", NAMES[a], *values])
        p.table(
            205,
            ["Scene", "Origin", "100 ms", "250 ms", "500 ms"],
            rows,
            [94, 66, 120, 120, 120],
            height=19,
            size=9.3,
        )
        p.paragraph(
            LEFT,
            648,
            "Entries show mean RMSE in pixels for hold / velocity. All six forecasts and a current detection must be available. Ties go to the earlier future frame. Forecasts beyond the recorded end are excluded. Synthetic centres are known even during occlusion.",
            size=10.5,
            leading=15,
            bottom=698,
        )
        p.text(LEFT, 718, "The next page gives the number of matched pairs at each horizon.", 10)

    def costs(self, p):
        p.page(
            "06   Support and processing",
            "Forecast support and cost",
            "Matched origin counts apply to every forecast in a row. Processing time includes detection and one estimator, measured with a monotonic high-resolution timer.",
        )
        rows = []
        for s in self.scenes:
            values = [self.entry(s, "raw", f"cv_{h}_rmse_px", "support") for h in HORIZONS]
            rows.append([LABELS[s], *[str(int(x)) if pd.notna(x) else "0" for x in values]])
        p.table(
            209,
            ["Matched origins", "100 ms", "250 ms", "500 ms"],
            rows,
            [166, 118, 118, 118],
            height=23.5,
        )
        p.text(LEFT, 436, "Median and 95th percentile per frame", 15, BOLD)
        rows = []
        for s in self.scenes:
            rows.append(
                [
                    LABELS[s],
                    *[
                        " / ".join(number(self.entry(s, a, k), 3) for k in ("median_ms", "p95_ms"))
                        for a in ALGORITHMS
                    ],
                ]
            )
        p.table(
            454,
            ["Scene", "Raw (ms)", "EMA (ms)", "Kalman (ms)"],
            rows,
            [117, 133, 133, 137],
            height=23.5,
            size=9.8,
        )
        env = self.m["environment"]
        p.paragraph(
            LEFT,
            670,
            f"Values are the means of sequence medians and P95s. Input generation, decoding, SQL, export and display are excluded. Recorded on {env['platform']} {env['machine']} with Python {env['python']} and OpenCV {env['opencv']} (thread count {env['opencv_threads']}). Results depend on machine load.",
            size=10.5,
            leading=15,
            bottom=720,
        )

    def failures(self, p):
        s = "distractor" if "distractor" in self.scenes else self.scenes[0]
        exp = self.experiment(s, worst=True)
        p.page(
            "07   Failure analysis",
            "Recovery and target identity",
            "Recovery requires a new detection on a visible frame. A tracker may return a plausible centre while following the wrong object.",
        )
        gaps = [key for key in ("short_occlusion", "long_occlusion") if key in self.scenes]
        if gaps:
            rows = []
            for name in gaps:
                raw = self.df[(self.df.scene == name) & (self.df.algorithm == "raw")]
                rows.append(
                    [
                        LABELS[name],
                        int(raw.unrecovered_n.sum()),
                        int(raw.unrecovered.sum()),
                        number(self.entry(name, "raw", "recovery_ms"), 1),
                        *[
                            number(self.entry(name, a, "occluded_rmse_px"))
                            for a in ("ema", "kalman")
                        ],
                    ]
                )
            p.table(
                207,
                ["Scene", "Gaps", "Missed", "Delay (ms)", "EMA (px)", "Kalman (px)"],
                rows,
                [104, 62, 69, 95, 88, 102],
                height=26,
                size=9.8,
            )
            p.paragraph(
                LEFT,
                305,
                "Missed counts gaps with no observed recovery. A zero delay means detection on the first visible frame. The last two columns use hidden frames with valid outputs only. A missing recovery has no latency value.",
                size=10.5,
                leading=15,
                bottom=350,
            )
        series = {
            "Reference": [(q.observation.stamp.t_ms / 1000, q.reference.x) for q in exp.samples],
            "Observed": [
                (q.observation.stamp.t_ms / 1000, q.estimates["raw"].x) for q in exp.samples
            ],
        }
        trace(p, series, 393, 132, "Horizontal position (px) over source time (s)")
        errors = [
            (q.observation.stamp.index, error_px(q.estimates["raw"], q.reference))
            for q in exp.samples
        ]
        valid = [(i, e) for i, e in errors if e is not None]
        if valid:
            idx, peak = max(valid, key=lambda pair: pair[1])
            desc = (
                f"The largest raw residual was {peak:.2f} px at frame {idx}. "
                f"The run was selected by maximum sequence RMSE within this scene. "
            )
            if s == "distractor" and peak > 2 * self.cfg["radius"]:
                desc += "The tracks diverge as similar discs cross. Smoothing a wrong association cannot restore target identity. The follow-up evaluates association independently."
            else:
                desc += "This is a diagnostic selection. It cannot estimate the frequency of a failure in new scenes."
        else:
            desc = "No raw centre was available for an error comparison in this recording."
        p.block(606, f"{LABELS[s]}   /   seed {exp.meta['seed']}", desc, 715)

    def scope(self, p):
        p.page(
            "08   Reproduction",
            "Scope of the evidence",
            "A separate perspective-rendered marker board tests whether the software can recover a known mapping from pixels to millimetres.",
        )
        c = calibrate_board(synthetic_board(), "synthetic-board-v1")
        rows = [
            [
                i + 1,
                number(check[0]),
                number(check[1]),
                number(check[2]),
                number(check[3]),
                number(err, 4),
            ]
            for i, (check, err) in enumerate(zip(c.checks, c.errors_mm, strict=True))
        ]
        p.table(
            209,
            ["Check", "u (px)", "v (px)", "X (mm)", "Y (mm)", "Error (mm)"],
            rows,
            [70, 88, 88, 88, 88, 98],
            height=24,
        )
        p.paragraph(
            LEFT,
            354,
            f"{len(c.fit)} marker centres fitted the homography. The {len(c.checks)} excluded centres gave RMSE {c.check_rmse_mm:.4f} mm and maximum error {c.max_error_mm:.4f} mm. This synthetic mapping was not applied to the tracking sequences.",
            size=10.5,
            leading=15,
            bottom=402,
        )
        p.block(
            438,
            "Limits of inference",
            "The position perturbations model centre noise and do not reproduce all sensor effects. A single colour cannot establish identity at a crossing. A planar mapping cannot infer depth. Camera movement, lens distortion or an off-plane target can invalidate a physical interpretation.",
            533,
        )
        p.text(LEFT, 563, "Reproduction", 15, BOLD)
        p.text(
            LEFT,
            588,
            "python -m vista_lab benchmark --config protocol.json --split " + self.m["split"],
            10,
            MONO,
        )
        p.text(LEFT, 608, "python -m vista_lab calibrate --synthetic", 10, MONO)
        seeds = (
            ", ".join(map(str, self.seeds)) if len(self.seeds) <= 8 else "listed in protocol.json"
        )
        p.paragraph(
            LEFT,
            636,
            f"Seeds in this split were {seeds}. The accompanying protocol and manifest identify settings and run IDs. The evaluation software was developed with AI assistance.",
            size=10,
            leading=14,
            bottom=684,
        )
        p.text(
            LEFT,
            701,
            "Kalman, R. E. (1960). Journal of Basic Engineering, 82(1), 35-45. doi:10.1115/1.3662552.",
            9.5,
        )
        p.text(
            LEFT,
            718,
            "Hartley, R., and Zisserman, A. (2004). Multiple View Geometry in Computer Vision, 2nd ed., ch. 4.",
            9.5,
        )


def publish(
    store: Store,
    manifest: dict,
    df: pd.DataFrame,
    summary: pd.DataFrame,
    pairs: pd.DataFrame,
    directory: Path,
):
    paper = Paper(
        directory / "benchmark.pdf",
        "VISTA Lab | Jitter, delay and motion prediction",
        "VISTA Lab    /    Paired tracking experiments",
    )
    study = Study(store, manifest, df, summary, pairs)
    study.title(paper)
    study.methods(paper)
    study.accuracy(paper)
    study.coverage(paper)
    if "turn" in study.scenes:
        study.reversal(paper)
    study.forecast(paper)
    study.costs(paper)
    study.failures(paper)
    study.scope(paper)
    paper.save()


def association_pdf(df: pd.DataFrame, config: dict, base: dict, path: Path, split="test"):
    p = Paper(
        path,
        "VISTA Lab | Association after a crossing",
        "VISTA Lab    /    Secondary association experiment",
    )
    p.page(
        "01   Follow-up study",
        "Identity after a crossing",
        "Can a short motion history reduce incorrect target selection after two similar discs overlap? This secondary test followed the primary error analysis.",
    )
    summary = []
    for key, name in (("instant", "Last displacement"), ("trend", "Motion history")):
        e = df[key + "_rmse_px"]
        summary.append(
            [
                name,
                len(df),
                int(df[key + "_terminal_failure"].sum()),
                number(df[key + "_coverage"].mean() * 100, 2) + "%",
                number(e.mean(), 3),
                number(e.std(), 3),
            ]
        )
    p.table(
        206,
        ["Association", "Runs", "Failures", "Coverage", "RMSE (px)", "SD (px)"],
        summary,
        [123, 59, 73, 85, 94, 86],
        height=29,
    )
    n = config["trailing_frames"]
    threshold = base["radius"] * 2 * config["threshold_diameters"]
    p.paragraph(
        LEFT,
        320,
        f"A terminal failure means any missing detection or centre error above {threshold:g} px in the final {n} frames. RMSE uses frames with valid raw centres from both methods. Coverage includes all input frames. SD measures variation among sequences.",
        size=10.5,
        leading=15,
        bottom=375,
    )
    p.block(
        407,
        "Association rule",
        "The original method ranks candidates using the last displacement. The alternative uses at most 15 accepted centres from the preceding 700 ms. It computes median pairwise slopes over intervals of at least 90 ms and the median projected position across the retained history. Only the candidate ranking changes.",
        505,
    )
    p.block(
        539,
        "Paired effect",
        f"The mean difference in RMSE for history minus last displacement was {number(df.delta_px.mean(), 3)} px, with a sample SD of {number(df.delta_px.std(), 3)} px. "
        f"{int((df.delta_px < 0).sum())} sequences improved, {int((df.delta_px > 0).sum())} worsened, and {int((df.delta_px == 0).sum())} were unchanged. A small number of tracking failures can dominate the mean.",
        620,
    )
    p.block(
        646,
        "Limits",
        "The additional seeds are disjoint from both primary splits. They use the same scene generator. Large accelerations, long mergers and natural backgrounds require separate tests.",
        722,
    )
    for page_idx, start in enumerate(range(0, len(df), 20)):
        p.page(
            f"{page_idx + 2:02d}   Sequence evidence",
            "Individual comparisons",
            f"Each row is a paired {split} sequence. A failure flag of one indicates the terminal criterion was met. The signed difference is history minus last displacement.",
        )
        rows = [
            [
                str(int(row.seed)),
                int(row.common_n),
                number(row.instant_rmse_px, 3),
                number(row.trend_rmse_px, 3),
                number(row.delta_px, 3),
                str(int(row.instant_terminal_failure))
                + " / "
                + str(int(row.trend_terminal_failure)),
            ]
            for row in df.iloc[start : start + 20].itertuples()
        ]
        p.table(
            205,
            ["Seed", "Shared n", "Last (px)", "History (px)", "Delta (px)", "Flags L / H"],
            rows,
            [60, 85, 91, 98, 94, 92],
            height=21,
            size=9.5,
        )
        p.text(
            LEFT,
            676,
            "L indicates last displacement. H indicates motion history. Numerical results are synthetic.",
            10,
        )
        p.text(LEFT, 710, "python -m vista_lab association --split " + split, 10, MONO)
    p.save()
