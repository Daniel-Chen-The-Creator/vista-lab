"""Typeset the prospectus from the frozen protocol and its clean regression result."""

import json
import math
from pathlib import Path

from vista_lab.publication import BLACK, BLUE, BOLD, LEFT, MONO, REGULAR, RIGHT, SPAN, WHITE, Paper

ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = json.loads((ROOT / "configs/benchmark.json").read_text(encoding="utf-8"))
RESULT = json.loads((ROOT / "examples/clean-regression.json").read_text(encoding="utf-8"))


def cover(p):
    p.next_page()
    p.text(LEFT, 53, "RESEARCH PLAN", 10, BOLD)
    p.text(RIGHT, 53, "December 2026", 10, align="right")
    p.line(LEFT, 68, RIGHT, 68, BLACK, 0.7)
    p.text(LEFT - 3, 178, "VISTA Lab", 76, BOLD)
    p.text(LEFT, 218, "Vision-based Intelligent Sensing, Tracking and Analysis", 18, limit=SPAN)
    p.fill(LEFT, 268, SPAN, 270, BLUE)
    for i in range(13):
        for j in range(6):
            p.circle(66 + 40 * i, 297 + 42 * j, 1.35, WHITE)

    def xy(u):
        return 68 + 465 * u, 461 - 103 * u - 48 * math.sin(2.55 * math.pi * u - 0.37)

    p.path([xy(i / 200) for i in range(147)], BLACK, 2.2)
    p.path([xy(i / 200) for i in range(146, 201)], BLACK, 2.2, (5, 5))
    for i in range(17):
        a, b = xy(i * 0.042)
        p.circle(a + 4 * math.sin(3 * i), b + 12 * math.cos(i * 5.3), 3.8, WHITE, BLACK, 1.35)
    x, y = xy(0.73)
    p.circle(x, y, 15, WHITE, BLACK, 2.3)
    p.circle(x, y, 6, BLACK)
    x, y = xy(1)
    p.circle(x, y, 7, BLUE, BLACK, 1.8)
    p.line(x - 4, y, x + 4, y, width=1)
    p.line(x, y - 4, x, y + 4, width=1)
    p.text(LEFT, 562, "Tracking a coloured target through a brief interruption", 10, BOLD)
    p.text(RIGHT, 562, "Conceptual trajectory", 10, align="right")
    p.paragraph(
        LEFT,
        628,
        "How much jitter does smoothing remove, and how far does the estimate lag after a turn?",
        SPAN,
        23,
        29,
        BOLD,
        bottom=705,
    )
    p.footer()


def question(p):
    p.page(
        "01   Research objectives",
        "Precision and delay",
        "Filtering a stationary target can make its estimated position steadier. The same filter may continue in the wrong direction after a turn.",
    )
    p.text(LEFT, 225, "Two competing objectives", 16, BOLD)
    for n, (title, desc) in enumerate(
        [
            (
                "Stationary precision",
                "Measure the spread of positions about their mean. Also report error against the true centre so that a stable bias remains visible.",
            ),
            (
                "Motion response",
                "Measure the timing of an abrupt horizontal reversal and the largest error around the turn. Keep processing time separate from response delay.",
            ),
        ]
    ):
        x = LEFT + n * 270
        p.fill(x, 247, 250, 5)
        p.text(x, 277, title, 13, BOLD)
        p.paragraph(x, 301, desc, 245, 11, 16, bottom=386)
    p.block(
        419,
        "Hypothesis 1",
        "Exponential smoothing and a constant-velocity Kalman filter should reduce two-dimensional jitter relative to raw detections when the target is stationary. A paired change above zero would contradict this expectation.",
        500,
    )
    p.block(
        523,
        "Hypothesis 2",
        "At a sharp turn, the velocity model can extrapolate past the true path. Compare the filtered position with the raw centre near the reversal. Score longer forecasts separately to expose accumulated error.",
        608,
    )
    p.block(
        632,
        "Scope",
        "The experiment concerns one distinctive coloured disc observed by a fixed camera. The synthetic reference provides known centres and visibility. Claims about new objects, real sensors and grasp retention require independent observations.",
        720,
    )


def signal(p):
    p.page(
        "02   System architecture",
        "From pixels to evidence",
        "All three estimators will receive the same time-stamped detections. A separate scoring step will join the saved outputs to the reference labels.",
    )
    stages = [
        ("01", "Input", "Synthetic frames, local video or an explicitly selected camera"),
        ("02", "Detection", "HSV mask, morphological cleanup, shape and motion checks"),
        ("03", "Estimation", "Raw centre, exponential average and Kalman state"),
        ("04", "Storage", "One experiment identifier, ordered samples and events"),
        ("05", "Evaluation", "Join reference labels, compute scores and inspect failures"),
    ]
    for i, (num, title, desc) in enumerate(stages):
        y = 218 + 61 * i
        if i < 4:
            p.line(63, y, 63, y + 61, BLUE, 4)
        p.circle(63, y, 16, BLACK if i == 4 else BLUE)
        p.text(63, y + 3.4, num, 10, BOLD, color=WHITE if i == 4 else BLACK, align="center")
        p.text(97, y + 4, title, 12, BOLD)
        p.text(186, y + 4, desc, 10.5, limit=374)
    p.line(LEFT, 504, RIGHT, 504, BLACK, 0.7)
    p.block(
        538,
        "Time and causality",
        "Use presentation timestamps for video and a monotonic clock for capture. Flag repeated, missing or reversed times. Record the fallback interval and its reason. Changing later frames must leave earlier outputs unchanged.",
        615,
    )
    p.block(
        644,
        "Reproducibility",
        "Store the source identifier, seed, detector and filter settings, software versions, resolution and calibration with each run. Save numerical records in SQLite. Recompute scores from those records without decoding the input again.",
        720,
    )


def tracking(p):
    p.page(
        "03   Methods",
        "Three position estimates",
        "The independent variable is the estimator. The detector, input sequence and evaluation windows remain fixed within each comparison.",
    )
    items = [
        (
            "A",
            "Raw observation",
            "Use the detected centre at the current frame. A missed detection produces a missing value. This method quantifies the noise already present in the observations.",
        ),
        (
            "B",
            "Exponential smoothing",
            "Move the estimate towards each new measurement. For an interval dt and time constant tau, use a weight of 1 - exp(-dt / tau). This makes the effective smoothing interval comparable across frame rates.",
        ),
        (
            "C",
            "Constant-velocity Kalman filter",
            "Track horizontal and vertical position and velocity. Initialize at the first centre with zero velocity and broad velocity uncertainty. Propagate by elapsed time, then correct using the measured centre and its assumed noise.",
        ),
    ]
    for i, (code, name, desc) in enumerate(items):
        y = 209 + i * 118
        p.fill(LEFT, y, 38, 38, BLACK if i == 2 else BLUE)
        p.text(LEFT + 19, y + 26, code, 19, BOLD, color=WHITE if i == 2 else BLACK, align="center")
        p.text(104, y + 14, name, 15, BOLD)
        p.paragraph(104, y + 37, desc, 462, 11, 15.5, bottom=y + 102)
    p.line(LEFT, 558, RIGHT, 558, BLACK, 0.65)
    p.block(
        586,
        "Prediction baselines",
        "At 100, 250 and 500 ms, compare a constant-velocity forecast against holding the current position. Match the nearest future reference timestamp within 17 ms. Exclude unsupported horizons at the recording boundary.",
        659,
    )
    p.paragraph(
        LEFT,
        689,
        "During a gap, label model output as prediction only. Discard the state after 350 ms without a measurement. A later observation starts a new state.",
        SPAN,
        11,
        16,
        bottom=722,
    )


def design(p):
    p.page(
        "04   Experimental design",
        "A paired sequence study",
        "Seven controlled scenes isolate different sources of error. Each complete test sequence supplies one paired comparison across all methods.",
    )
    scenarios = [
        ("Constant velocity", "Steady translation", "Position error"),
        ("Abrupt turn", "Horizontal reversal", "Response delay"),
        ("Brightness change", "Varying target intensity", "Miss rate"),
        ("Short occlusion", "6 hidden frames", "Gap prediction"),
        ("Long occlusion", "30 hidden frames", "State reset"),
        ("Similar distractor", "Crossing discs", "Identity errors"),
        ("Stationary target", "Centre perturbations", "Jitter"),
    ]
    y = 207
    p.fill(LEFT, y, SPAN, 30, BLUE)
    for i, row in enumerate([("Scene", "Perturbation", "Primary outcome"), *scenarios]):
        for x, title, width in zip((54, 215, 420), row, (149, 197, 136), strict=True):
            p.text(x, y + i * 31 + 19, title, 10.5, BOLD if i == 0 else REGULAR, limit=width)
        if i:
            p.line(LEFT, y + (i + 1) * 31, RIGHT, y + (i + 1) * 31, BLACK, 0.35)
    dev = ", ".join(str(v) for v in PROTOCOL["development_seeds"])
    test = ", ".join(str(v) for v in PROTOCOL["test_seeds"])
    p.block(
        500,
        "Development and test sets",
        f"Reserve seeds {dev} for development. Freeze settings before evaluation on seeds {test}. This gives 35 test sequences, each with 151 frames at 30 Hz and a resolution of 640 by 480 pixels.",
        583,
    )
    p.block(
        611,
        "Sampling unit",
        "Frames within a sequence share a trajectory and are temporally correlated. Compute one score per sequence, then report the mean and sample standard deviation of five paired differences per scene. Treat the seven scenes separately.",
        711,
    )


def evaluation(p):
    p.page(
        "05   Analysis",
        "What counts as an error?",
        "An estimator can appear accurate by returning fewer positions. Report valid output counts alongside every error estimate.",
    )
    p.fill(LEFT, 205, SPAN, 98, BLUE)
    p.text(63, 231, "Two-dimensional root mean square error", 12, BOLD)
    p.text(63, 259, "RMSE = √[ Σᵢ (Δxᵢ² + Δyᵢ²) / n ]", 14, MONO)
    p.text(
        63, 283, "Each residual compares an estimate with a known centre in the same frame.", 10.5
    )
    blocks = [
        (
            "Support and coverage",
            "Compute position error on common valid frames and on each method's own support. Divide the number of outputs by all frames for coverage. Divide visible misses by the number of labelled visible frames.",
        ),
        (
            "Occlusion recovery",
            "Measure elapsed source time from the first visible frame after an occlusion to the first valid detection. Report absent recoveries explicitly. A zero delay requires detection on that first visible frame.",
        ),
        (
            "Timing and variability",
            "Measure the median and 95th percentile of per-frame processing time. Separately report stationary radial spread and the delay of the estimated turning point on the source clock.",
        ),
        (
            "Failure analysis",
            "Retain the time and frame of the largest error and inspect the corresponding replay. Preserve cases where smoothing increases error. Unlabelled videos support coverage and timing claims only.",
        ),
    ]
    for i, (title, desc) in enumerate(blocks):
        top = 348 + 99 * i
        p.block(top, title, desc, top + 80)


def calibration(p):
    p.page(
        "06   Measurement",
        "Calibrate a single plane",
        "Known points on a flat surface define the map between image coordinates in pixels and positions on that surface in millimetres.",
    )
    p.fill(LEFT, 205, SPAN, 213, BLUE)
    corners = [(84, 357), (121, 245), (252, 231), (276, 371)]
    for a, b in zip(corners, [*corners[1:], corners[0]], strict=True):
        p.line(*a, *b, width=1.5)
    for a, b in corners:
        p.circle(a, b, 5)
    p.arrow(295, 304, 340, 304)
    for x in (366, 524):
        p.line(x, 238, x, 370, width=1.5)
    for y in (238, 370):
        p.line(366, y, 524, y, width=1.5)
        for x in (366, 524):
            p.circle(x, y, 5)
    for x, y in [(151, 282), (213, 331), (406, 274), (478, 332)]:
        p.circle(x, y, 6, WHITE, BLACK, 1.5)
    p.text(180, 399, "Image plane (px)", 11, BOLD, align="center")
    p.text(445, 399, "Reference plane (mm)", 11, BOLD, align="center")
    p.text(
        LEFT,
        441,
        "Filled points fit the mapping. Open points are reserved for independent checks.",
        10,
    )
    p.block(
        496,
        "Estimation and validation",
        "Fit a homography using at least four well-distributed correspondences. Reject repeated or poorly conditioned geometry. Evaluate Euclidean distances at disjoint check points. Report the check count, RMSE and maximum error in millimetres.",
        583,
    )
    p.block(
        621,
        "Validity conditions",
        "Save the image dimensions and installation identifier. A camera move, a crop or a resolution change requires recalibration. A target above the plane introduces parallax. A single view does not establish depth or reachability.",
        717,
    )


def hand(p):
    p.page(
        "07   Offline integration",
        "A simulated hand cue",
        "A stable series of valid observations inside a virtual region can generate one simulated intent. The interface has no connection to a motor.",
    )
    words = ["Observe", "Confirm", "Emit once", "Cool down", "Rearm"]
    for i, word in enumerate(words):
        x = LEFT + i * 108
        p.fill(x, 214, 88, 39, BLACK if i == 2 else BLUE)
        p.text(x + 44, 238, word, 11, BOLD, color=WHITE if i == 2 else BLACK, align="center")
        if i < 4:
            p.arrow(x + 91, 234, x + 105, 234)
    p.paragraph(
        LEFT,
        283,
        "Rearming requires an observed exit and expiry of the cooldown. Missing, prediction-only, stale or out-of-order samples cannot trigger an intent.",
        size=11,
        leading=16,
        bottom=332,
    )
    p.block(
        367,
        "Event contract",
        "Versioned JSON Lines records identify the run, target, clock, coordinate frame, units, position, velocity, forecast horizon, zone state and decision reason. Reject coordinate mismatches and millimetre requests without valid calibration.",
        452,
    )
    p.block(
        488,
        "Read-only comparison",
        "Compare fixed closure (M0) with per-finger contact stop (M1) over five fingers. Index every sample by import batch, mode, cycle, finger and source time. Preserve missing contact times in M0.",
        565,
    )
    p.block(
        610,
        "Interpretation",
        "The hand log and the visual sequence have independent clocks. Any demonstration alignment must disclose offset, tolerance and unmatched events. Simulated ADC counts do not measure physical force or demonstrate sustained grasp.",
        708,
    )


def milestones(p):
    p.page(
        "08   Verification",
        "Evidence and milestones",
        "A clean synthetic sequence establishes a regression check. More difficult scenes and a physical installation require separate evidence.",
    )
    vals = [
        (str(RESULT["detected"]) + "/150", "Valid centres"),
        (f"{RESULT['coverage'] * 100:.1f}%", "Coverage"),
        (f"{RESULT['rmse_px']:.3f} px", "Position RMSE"),
    ]
    p.fill(LEFT, 204, SPAN, 86, BLUE)
    for i, (value, name) in enumerate(vals):
        x = LEFT + 17 + 170 * i
        p.text(x, 245, value, 27, BOLD)
        p.text(x, 270, name, 11)
    p.paragraph(
        LEFT,
        314,
        "V1 acceptance test. A noise-free disc of radius 15 px moves at constant velocity in a 640 by 480 image. Required coverage is at least 99% and RMSE at most 2 px. This check measures software behaviour on generated pixels.",
        size=10.5,
        leading=15,
        bottom=357,
    )
    for i, (label, desc) in enumerate(
        [
            (
                "V1   Tracking",
                "Verify real file decoding, missing values and recovery on synthetic motion.",
            ),
            (
                "V2   Workbench",
                "Audit SQLite records, synchronized replay, exports and offline access.",
            ),
            ("V3   Prediction", "Compare the held-out sequences and validate the planar mapping."),
            (
                "V4   Simulation",
                "Validate event gating, import integrity and the five-finger comparison.",
            ),
            (
                "V5   Future work",
                "Plan independent slip labels, calibration, emergency stop and fault tests.",
            ),
        ]
    ):
        y = 399 + i * 37
        p.line(LEFT, y - 19, RIGHT, y - 19, BLACK, 0.4)
        p.text(LEFT, y, label, 10.5, BOLD)
        p.text(175, y, desc, 10.5, limit=390)
    p.line(LEFT, 563, RIGHT, 563, BLACK, 0.4)
    p.text(LEFT, 602, "Method references", 13, BOLD)
    p.paragraph(
        LEFT,
        626,
        "Kalman, R. E. (1960). A new approach to linear filtering and prediction problems. Journal of Basic Engineering, 82(1), 35-45. doi:10.1115/1.3662552.",
        size=10,
        leading=14,
        bottom=655,
    )
    p.paragraph(
        LEFT,
        663,
        "Hartley, R., and Zisserman, A. (2004). Multiple View Geometry in Computer Vision. Second edition. Cambridge University Press, chapter 4.",
        size=10,
        leading=14,
        bottom=690,
    )
    p.text(LEFT, 715, "The software and this research plan were developed with AI assistance.", 10)


def build(path: Path):
    p = Paper(
        path,
        "VISTA Lab | Research plan and experimental protocol",
        "VISTA Lab    /    Research plan and experimental protocol",
    )
    for section in [
        cover,
        question,
        signal,
        tracking,
        design,
        evaluation,
        calibration,
        hand,
        milestones,
    ]:
        section(p)
    p.save()


if __name__ == "__main__":
    build(ROOT / "output/pdf/VISTA-Lab-Research-Plan.pdf")
