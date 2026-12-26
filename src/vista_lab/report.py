"""A standalone English run report. All estimates and denominators come from SQLite."""

from __future__ import annotations

import math
from pathlib import Path
from threading import Lock

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from .model import HORIZONS, Experiment
from .publication import BLACK, BLUE, BOLD, LEFT, MONO, RIGHT, Paper
from .replay import NAMES
from .scoring import error_px, recovery_windows, score, worst_frames

PLOT_LOCK = Lock()
STYLES = {
    "raw": ("black", 0.95, ":"),
    "ema": ("black", 1.25, "--"),
    "kalman": ("#83C8FF", 2.3, "-"),
    "hold": ("#83C8FF", 2.3, "-"),
}


def _series(exp: Experiment, name: str, mode: str):
    for s in exp.samples:
        e = s.estimates[name]
        y = error_px(e, s.reference) if mode == "error" else e.x
        yield (s.observation.stamp.t_ms / 1000, y)


def plot_comparison(exp: Experiment, path: Path):
    with PLOT_LOCK:
        fig = Figure(figsize=(9, 5.5), layout="constrained")
        FigureCanvasAgg(fig)
        axes = fig.subplots(2, 1, sharex=True)
        labelled = any(r.reference and r.reference.x is not None for r in exp.samples)
        for i, ax in enumerate(axes):
            for name in exp.samples[0].estimates:
                data = list(_series(exp, name, "error" if i else "x"))
                t, y = zip(*data, strict=True)
                if i and not labelled:
                    y = [
                        s.observation.elapsed_ms + s.estimates[name].elapsed_ms for s in exp.samples
                    ]
                colour, lw, style = STYLES[name]
                ax.plot(t, y, color=colour, lw=lw, ls=style, label=NAMES[name])
            ax.set_ylabel(
                ("Error (px)" if labelled else "Processing time (ms)")
                if i
                else "Horizontal position (px)"
            )
            ax.spines[["top", "right"]].set_visible(False)
            ax.grid(axis="y", color="#B7DFFF", lw=0.6)
        axes[0].legend(ncols=3, frameon=False, loc="best")
        axes[1].set_xlabel("Source time (s)")
        fig.savefig(path, dpi=170, facecolor="white")
        fig.clear()


def fmt(value: float | None, precision=3) -> str:
    return "N/A" if value is None else f"{value:.{precision}f}"


def trace(
    p: Paper,
    series: dict[str, list[tuple[float, float | None]]],
    y: float,
    height: float,
    label: str,
):
    """Vector chart. A missing value starts a new segment, never a line to zero."""
    p.text(LEFT, y, label, 11, BOLD)
    xmin, xmax = math.inf, -math.inf
    values = []
    for pairs in series.values():
        for x, v in pairs:
            xmin = min(xmin, x)
            xmax = max(xmax, x)
            if v is not None:
                values.append(v)
    if not values:
        p.text(LEFT, y + 35, "No labelled positions available.", 11)
        return
    ymin, ymax = min(values), max(values)
    if ymax == ymin:
        ymax += 1
        ymin -= 1
    x0, x1 = LEFT + 44, RIGHT - 12
    top = y + 20
    for fraction in (0, 0.5, 1):
        pos = top + height * (1 - fraction)
        p.line(x0, pos, x1, pos, BLUE, 0.8)
        p.text(x0 - 9, pos + 3, fmt(ymin + (ymax - ymin) * fraction, 1), 9, align="right")
    for i in range(6):
        x = x0 + (x1 - x0) * i / 5
        p.text(x, top + height + 16, fmt(xmin + (xmax - xmin) * i / 5, 2), 9, align="center")
    for j, (a, pairs) in reversed(list(enumerate(series.items()))):
        color, weight, dash = [(BLACK, 1, (1.3, 2)), (BLACK, 1.3, (6, 3)), (BLUE, 3, ())][j % 3]
        if len(series) == 2 and j == 1:
            color, weight, dash = BLUE, 2.5, ()

        def segment(points, colour=color, w=weight, pattern=dash):
            if len(points) == 1:
                p.circle(*points[0], 1.5, colour)
            elif len(points) > 1:
                p.path(points, colour, w, pattern)

        part = []
        for x, v in pairs:
            if v is None:
                segment(part)
                part = []
            else:
                part.append(
                    (
                        x0 + (x1 - x0) * (x - xmin) / max(xmax - xmin, 1e-9),
                        top + height * (ymax - v) / (ymax - ymin),
                    )
                )
        segment(part)
        tx = RIGHT - (len(series) - j) * 77
        p.line(tx, y - 3, tx + 20, y - 3, color, weight, dash)
        p.text(tx + 25, y, a, 9)


def run_pdf(exp: Experiment, path: Path):
    meta = exp.meta
    rid = meta["run_id"]
    cfg = meta["config"]
    metrics = exp.metrics or score(exp.samples, meta["scene"], cfg["tolerance_ms"])
    names = [a for a in NAMES if a in metrics]
    focus = names[-1]
    p = Paper(
        path,
        "VISTA Lab | Tracking experiment",
        "VISTA Lab    /    Tracking experiment     " + rid[:12],
    )
    labelled = any(v["rmse_px"].n for v in metrics.values())
    deck = (
        "How accurately does each method recover the target centre, and how often does it return a position?"
        if labelled
        else "How often does the detector return a position, and how long does a frame take to process? This input has no usable reference centres."
    )
    p.page("01   Results", "Single-target tracking", deck)
    p.text(
        LEFT,
        205,
        meta["scene"].replace("_", " ").title() + "    /    " + meta["source"].title(),
        12,
        BOLD,
    )
    p.text(
        RIGHT,
        205,
        f"{meta['width']} x {meta['height']} px     {len(exp.samples)} frames     {meta['status'].title()}",
        10,
        align="right",
    )
    rows = []
    for a in names:
        v = metrics[a]
        rows.append(
            [
                NAMES[a],
                fmt(v["coverage"].value * 100, 1) + "%",
                fmt(v["rmse_px"].value),
                str(v["rmse_px"].n),
                fmt(v["common_rmse_px"].value),
                fmt(v["median_ms"].value),
                fmt(v["p95_ms"].value),
            ]
        )
    p.table(
        226,
        ["Method", "Coverage", "RMSE (px)", "n", "Paired (px)", "Med. (ms)", "P95 (ms)"],
        rows,
        [77, 82, 84, 45, 82, 75, 75],
        height=28,
        size=10,
    )
    n = metrics["raw"]["common_rmse_px"].n
    p.paragraph(
        LEFT,
        362,
        f"RMSE uses each method's labelled outputs. Paired RMSE uses the same {n} labelled frames for every method. Processing includes detection and one estimator. N/A indicates insufficient labels.",
        size=10,
        leading=14,
        bottom=400,
    )
    trace(
        p,
        {NAMES[a]: list(_series(exp, a, "x")) for a in names},
        435,
        125,
        "Horizontal position (px) over source time (s)",
    )
    if labelled and n:
        best = min(names, key=lambda a: metrics[a]["common_rmse_px"].value)
        delta = metrics[focus]["common_rmse_px"].value - metrics["raw"]["common_rmse_px"].value
        conclusion = (
            f"{NAMES[best]} had the smallest paired RMSE ({metrics[best]['common_rmse_px'].value:.3f} px, including any ties). "
            f"The signed difference for {NAMES[focus]} minus Raw was {delta:+.3f} px on this sequence. This single comparison does not establish a general advantage."
        )
    else:
        conclusion = (
            "The available reference data do not support a paired accuracy comparison. "
            f"The detector returned a centre in {metrics['raw']['valid_outputs'].value:.0f} of {len(exp.samples)} frames. A reference centre is required to assess position error."
        )
    p.block(638, "Interpretation", conclusion, 720)
    p.page(
        "02   Diagnostics",
        "Error and recovery",
        "Inspect the recorded trajectory at the listed source times. Hidden targets may have reference positions in controlled simulations.",
    )
    if labelled:
        trace(
            p,
            {NAMES[a]: list(_series(exp, a, "error")) for a in names},
            206,
            118,
            "Position error (px) over source time (s)",
        )
    else:
        trace(
            p,
            {
                NAMES[a]: [
                    (
                        s.observation.stamp.t_ms / 1000,
                        s.observation.elapsed_ms + s.estimates[a].elapsed_ms,
                    )
                    for s in exp.samples
                ]
                for a in names
            },
            206,
            118,
            "Processing (ms) over source time (s)",
        )
    worst = worst_frames(exp.samples, focus)
    p.text(LEFT, 410, f"Failure review   /   {NAMES[focus]}", 14, BOLD)
    if worst:
        table = []
        for i, v in worst:
            o = exp.samples[i].observation
            table.append(
                [
                    o.stamp.index,
                    fmt(o.stamp.t_ms / 1000),
                    o.status,
                    exp.samples[i].estimates[focus].status,
                    fmt(v),
                ]
            )
        p.table(
            427,
            ["Frame", "Time (s)", "Detector", "Estimator", "Error (px)"],
            table,
            [80, 95, 128, 125, 92],
            height=25,
        )
        p.text(LEFT, 548, "Largest labelled errors, separated by at least 350 ms.", 10)
    else:
        missing = [s.observation.stamp.index for s in exp.samples if not s.observation.detection]
        text = (
            "Missing observations begin at frame indices " + ", ".join(map(str, missing[:10]))
            if missing
            else "No missing detections."
        )
        p.paragraph(
            LEFT, 449, text + " No labelled errors can be ranked for this estimator.", bottom=523
        )
    windows = recovery_windows(exp.samples)
    recovered = sum(w["delay_ms"] is not None for w in windows)
    v = metrics["raw"]
    rate = v["visible_miss_rate"]
    description = (
        f"Visible misses were {rate.value * 100:.2f}% over {rate.n} labelled visible frames. "
        if rate.n
        else "No labelled visible frames were available. "
    )
    description += (
        f"The detector recovered in {recovered} of {len(windows)} completed occlusions. "
        f"Mean delay among observed recoveries was {fmt(v['recovery_ms'].value, 1)} ms. "
        if windows
        else "There were no labelled hidden-to-visible transitions. "
    )
    description += (
        "A missing recovery contributes no latency value. A predicted point is never a detection."
    )
    p.block(604, "Visibility and recovery", description, 713)
    has_forecasts = any(m.get("cv_100_rmse_px") and m["cv_100_rmse_px"].n for m in metrics.values())
    if labelled and has_forecasts:
        _forecast_page(p, exp, metrics, names)
    _methods_page(p, exp, names)
    p.save()


def _forecast_page(p, exp, metrics, names):
    p.page(
        "03   Prediction",
        "Forecast error by horizon",
        "Does constant-velocity extrapolation improve on holding the latest estimate? Each comparison uses the same origins and future reference positions.",
    )
    rows = []
    for h in HORIZONS:
        for a in names:
            hold = metrics[a][f"hold_{h}_rmse_px"]
            cv = metrics[a][f"cv_{h}_rmse_px"]
            delta = f"{cv.value - hold.value:+.3f}" if cv.n else "N/A"
            rows.append(
                [
                    f"{h} ms" if a == names[0] else "",
                    NAMES[a],
                    cv.n,
                    fmt(hold.value),
                    fmt(cv.value),
                    delta,
                ]
            )
    p.table(
        202,
        ["Horizon", "Origin", "Pairs", "Hold (px)", "Velocity (px)", "Delta (px)"],
        rows,
        [80, 80, 68, 97, 100, 95],
        height=25,
    )
    p.paragraph(
        LEFT,
        476,
        "Entries are two-dimensional RMSE values. Delta is velocity minus hold. A negative value favours extrapolation. Pairs count matched origins within this sequence.",
        size=10.5,
        leading=15,
        bottom=523,
    )
    p.block(
        556,
        "Time matching",
        f"At each origin with a detection and a complete set of forecasts, select the closest later frame within {exp.meta['config']['tolerance_ms']:g} ms of the requested time. Ties go to the earlier frame. Exclude targets past the end and frames with no reference centre.",
        634,
    )
    p.block(
        665,
        "Interpretation",
        "Velocity is held constant through the forecast horizon. A reversal can invalidate this assumption. Overlapping forecasts share frames and cannot serve as independent trials.",
        724,
    )


def _methods_page(p, exp, names):
    m = exp.meta
    cfg = m["config"]
    d = cfg["detector"]
    p.page(
        f"{p.number + 1:02d}   Protocol",
        "Methods and limitations",
        "One sequence provides one paired experimental unit. All estimators receive the same sequence of colour-based detections.",
    )
    p.block(
        218,
        "Observation model",
        f"OpenCV HSV thresholds use hue {d['hue_low']} to {d['hue_high']}, saturation at least {d['saturation_min']} and value at least {d['value_min']}. Morphology and contour tests reject small or noncircular regions. The area threshold is {d['min_area_px2']:g} square pixels. A motion gate limits displacement.",
        304,
    )
    if "kalman" in names:
        f = cfg["filter"]
        p.block(
            329,
            "Filters and forecasts",
            f"Exponential smoothing uses a {f['ema_tau_ms']:g} ms time constant. The linear Kalman model uses position and velocity with a {f['measurement_sd_px']:g} px observation standard deviation. Forecasts use the nearest future sample within {cfg['tolerance_ms']:g} ms. Origins with no common forecast are excluded.",
            414,
        )
    else:
        p.block(
            329,
            "Gap handling",
            f"After a missed observation the previous position is retained for at most {d['coast_ms']:g} ms. The held output has no new measurement. A longer absence resets the state.",
            414,
        )
    p.block(
        446,
        "Limitations",
        "Colour alone cannot distinguish every similar target. Lighting and occlusion can alter the detected contour. Pixel errors refer to the image only. Neither planar calibration nor a simulated intent establishes depth, physical contact or grasp retention.",
        534,
    )
    p.text(LEFT, 567, "Reproduction", 15, BOLD)
    p.text(LEFT, 591, "Run identifier    " + m["run_id"], 10, MONO)
    p.text(
        LEFT,
        612,
        f"App {m['app_version']}     Python {m['environment']['python']}     OpenCV {m['environment']['opencv']}     {m['environment']['platform']}",
        10,
    )
    p.text(LEFT, 639, "python -m vista_lab report --run-id " + m["run_id"], 10, MONO)
    p.paragraph(
        LEFT,
        671,
        "Use the original database to regenerate this report. To repeat the analysis, run the following command with the exported configuration. Private input files must be supplied separately.",
        size=10.5,
        leading=14,
        bottom=700,
    )
    cmd = "python -m vista_lab repeat --config config.json"
    if m["source"] != "synthetic":
        cmd += " --video INPUT"
        if cfg.get("annotation_id"):
            cmd += " --labels LABELS"
    p.text(LEFT, 715, cmd, 9.5, MONO)
