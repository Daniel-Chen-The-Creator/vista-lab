"""Build the English field study using committed numerical records only."""

import json
from pathlib import Path

from vista_lab.publication import BLACK, BLUE, BOLD, LEFT, RIGHT, SPAN, H
from vista_lab.research.paper import ResearchPaper, percent

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output/pdf/VISTA-Lab-Field-Validation.pdf"
REPO = "https://github.com/Daniel-Chen-The-Creator/vista-lab"
CODE = "8b142148dcc73d12eb846a671a53c8e652e707d9"
VERSION = "4.6.0"


def data(key):
    return json.loads((ROOT / f"examples/validation/{key}.json").read_text(encoding="utf-8"))


def cite(p, y, label, path):
    p.text(LEFT, y, label, 10.2, BOLD, limit=SPAN - 68)
    p.text(RIGHT, y, "Open source", 9.5, align="right")
    p.line(LEFT, y + 6, RIGHT, y + 6, BLUE, 1.4)
    link = path if path.startswith("https://") else f"{REPO}/blob/{CODE}/{path}"
    p.pdf.linkURL(link, (LEFT, H - y - 8, RIGHT, H - y + 13), thickness=0, relative=0)


def overview(p, clips, fish, clocks, stereo):
    all_points = stereo["summary"]["all"]
    held = sum(s["motion"]["retained"] for s in fish)
    count = sum(s["motion"]["episodes"] for s in fish)
    p.page(
        "Experimental report    /    27 December 2026",
        "Field validation",
        "Can a tracker tuned on one video keep its accuracy in a new scene? Three recordings expose a transfer failure. Separate experiments test identity, clock alignment and depth.",
    )
    p.measures(
        [
            ("Single-target frames", f"{sum(c['frames'] for c in clips):,}"),
            ("Multi-target frames", f"{sum(r['frames'] for r in fish):,}"),
            ("Stereo pairs", str(len(stereo["frames"]))),
        ]
    )
    p.text(LEFT, 306, "Evidence from the five research modes", 16, BOLD)
    p.table(
        323,
        ["Question", "Test material", "Main observation"],
        [
            ("Label consistency", "24 second readings", "Agreement varies by recording"),
            ("Parameter transfer", "Three VOT sequences", "Preset had no later hits at 5 px"),
            (
                "Identity retention",
                "Two 3D-ZeF20 videos",
                f"{held} of {count} interruptions retained",
            ),
            (
                "Clock alignment",
                "KITTI camera and laser",
                f"Median absolute error {clocks['camera_to_scan']['median_abs_ms']:.3f} ms",
            ),
            (
                "Stereo depth",
                "KITTI laser returns",
                f"Median absolute error {all_points['median_abs_m']:.3f} m",
            ),
        ],
        [135, 152, 233],
        height=31,
        size=10.3,
    )
    p.block(
        547,
        "Interpretation",
        "The frozen colour preset can produce a plausible centre on every frame while following the wrong object. The motion model also loses identity accuracy on the denser recording. Both results favour checking each new scene against independent labels.",
        622,
    )
    p.block(
        644,
        "Study design",
        "The protocol specified separate development and evaluation recordings before scoring. Results describe these sequences. Consecutive video frames and laser returns share a scene and cannot be treated as independent trials.",
        704,
    )
    cite(p, 722, "Methods and replication instructions", "docs/validation.md")


def transfer(p, clips):
    p.page(
        "01   Parameter transfer",
        "A response can miss the target",
        "A preset selected on VOT2016 ball1 was frozen before evaluation. It produced a centre on every frame of ball3, but none of those centres was within 5 pixels after the first frame.",
    )
    p.text(LEFT, 217, "Capped loss on all annotated frames", 15, BOLD)
    p.table(
        237,
        ["Clip", "Frames", "Default (px)", "Preset (px)", "Change (px)"],
        [
            (
                c["scene"],
                c["frames"],
                f"{c['default_loss_px']:.4f}",
                f"{c['selected_loss_px']:.4f}",
                f"{c['change_px']:+.4f}",
            )
            for c in clips
        ],
        [106, 67, 110, 112, 125],
        height=28,
        size=10.7,
    )
    p.paragraph(
        LEFT,
        370,
        "Change equals preset minus default. Lower loss is better. Missing centres cost 25 px. Larger errors are capped at 25 px. The score weights raw, exponential and Kalman errors by 0.20, 0.20 and 0.60 respectively.",
        size=10.8,
        leading=15,
        bottom=406,
    )
    p.text(LEFT, 432, "Fraction of frames with a raw detection", 15, BOLD)
    for i, c in enumerate(clips):
        y = 463 + 35 * i
        p.text(LEFT, y, c["scene"], 11.4, BOLD)
        for offset, key, ink in [(-13, "default", BLACK), (-3, "selected", BLUE)]:
            value = c[f"{key}_raw_coverage"]
            if value:
                p.fill(140, y + offset, 274 * value, 8, ink)
        p.text(
            RIGHT,
            y,
            f"{c['default_raw_coverage']:.1%}   /   {c['selected_raw_coverage']:.1%}",
            11,
            BOLD,
            align="right",
        )
    for i, (label, ink) in enumerate([("Default", BLACK), ("Frozen preset", BLUE)]):
        x = 140 + 125 * i
        p.fill(x, 553, 19, 8, ink)
        p.text(x + 26, 561, label, 10.3, BOLD)
    p.block(
        602,
        "Why the loss saturates",
        "On sphere both configurations missed every frame. On the out-of-domain dinosaur sequence, the preset cut loss by less than 0.002 px. Once an error reaches the cap, a very distant detection and a missing centre cost the same. Coverage therefore needs a separate accuracy check.",
        688,
    )
    cite(
        p,
        722,
        "VOT2019 ball3 and VOT2016 sphere and dinosaur    /    Paired measurements",
        "examples/validation/tracking.json",
    )


def labels(p, clips):
    p.page(
        "02   Video annotation",
        "How precise is the reference?",
        "An AI reviewer estimated centres on a 25 px grid before seeing the reference labels. Twelve evenly spaced frames per ball clip were compared with the means of the published polygon vertices.",
    )
    p.text(LEFT, 216, "Absolute disagreement between centre readings", 15, BOLD)
    p.table(
        235,
        ["Clip", "Shared", "Within 5 px", "Median (px)", "P95 (px)", "Max (px)"],
        [
            (
                c["scene"],
                a["common"],
                a["within"],
                f"{a['median_px']:.2f}",
                f"{a['p95_px']:.2f}",
                f"{a['maximum_px']:.2f}",
            )
            for c in clips
            if (a := c.get("agreement"))
        ],
        [84, 68, 97, 102, 85, 84],
        height=29,
        size=10.3,
    )
    p.paragraph(
        LEFT,
        344,
        "Both sources marked all 24 points visible. On ball3, the largest difference occurred at frame 31. These sparse, grid-assisted readings show localisation uncertainty. A second human review remains open.",
        size=11,
        leading=15,
        bottom=390,
    )
    p.text(LEFT, 417, "Hits within 5 px after initialisation", 15, BOLD)
    table = []
    for c in clips:
        h = c["hits_after_initialisation"]
        init = h["initialised"]
        table.append(
            (
                c["scene"],
                init["visible"],
                h["default"],
                h["selected"],
                init["hits"],
                percent(init["hit_rate"]),
            )
        )
    p.table(
        436,
        ["Clip", "Frames", "Default", "Preset", "Template", "Template rate"],
        table,
        [81, 72, 75, 71, 92, 129],
        height=27,
        size=10.4,
    )
    p.block(
        581,
        "A separate task with a starting box",
        "The template tracker receives the first annotated rectangle. It searches locally using a fixed template and an updated one. The colour methods receive no initial box. All columns omit frame zero and count misses as failures. The template gains on sphere depend on this extra supervision.",
        665,
    )
    cite(p, 693, "Frame indices and second readings", "examples/validation/second-readings.json")
    cite(p, 722, "Initial rectangle and trajectory scoring", "scripts/validate_tracking.py")


def identities(p, fish):
    a, b = fish

    def total(key):
        return sum(r["motion"][key] for r in fish)

    p.page(
        "03   Multiple targets",
        "Identity through occlusion",
        "The motion model improved the identity F1 score (IDF1) slightly with two targets. With five, it lost nearly ten percentage points against the last-centre control. Both trackers received the same image detections.",
    )
    p.measures(
        [
            ("Same identity", str(total("retained"))),
            ("Changed identity", str(total("changed"))),
            ("Missing boundary", str(total("missed_boundary"))),
        ]
    )
    p.text(LEFT, 306, "Identity and detection scores per recording", 15, BOLD)
    body = []
    for clip in (a, b):
        for key, name in [("motion", "Motion"), ("last", "Last centre")]:
            s = clip[key]
            body.append(
                (
                    f"0{clip['sequence']}   /   {name}",
                    s["visible"],
                    s["misses"],
                    s["switches"],
                    f"{100 * s['idf1']:.2f}%",
                    f"{s['retained']} / {s['episodes']}",
                )
            )
    p.table(
        324,
        ["Clip and rule", "Boxes", "Misses", "Switches", "IDF1", "Retained"],
        body,
        [133, 71, 75, 84, 77, 80],
        height=27,
        size=10.2,
    )
    p.paragraph(
        LEFT,
        479,
        "IDF1 uses a global identity assignment. Switches compare successive measured matches, including matches after gaps. The three counts above describe the motion model at occlusion boundaries only.",
        size=10.7,
        leading=14.6,
        bottom=515,
    )
    short = [c["motion"]["by_duration"]["short"] for c in fish]
    long = [c["motion"]["by_duration"]["long"] for c in fish]

    def rate(seq):
        return f"{sum(r['retained'] for r in seq)} of {sum(r['total'] for r in seq)}"

    p.block(
        550,
        "What counts as recovery",
        f"Each run of occlusion flags defines one episode. The matches immediately before and after it must share an ID. Missing matches count as failures. The tracker retained {rate(short)} episodes up to 24 frames and {rate(long)} longer episodes.",
        617,
    )
    p.paragraph(
        LEFT,
        642,
        "MOTChallenge 3D-ZeF20. Sequences 01 and 02 informed the detector. Held-out sequences 03 and 04 use the top view at half resolution, 60 fps, a 30 px centre gate and a 400 ms track lifetime. This is a 2D diagnostic on published identities.",
        size=10.6,
        leading=14.4,
        bottom=693,
    )
    cite(p, 722, "Held-out scores and episode counts", "examples/validation/occlusion.json")


def timing(p, clocks):
    laser, right = clocks["camera_to_scan"], clocks["left_to_right"]
    fixture = clocks["synthetic_fixture"]
    p.page(
        "04   Synchronized replay",
        "Does the clock map hold?",
        "We fitted a linear time map to the first and last paired timestamps in KITTI drive 0001. The other 106 events test how accurately a camera time predicts the second sensor's local time.",
    )
    p.pdf.setLineJoin(1)
    p.plot(
        210,
        "Camera to laser scan residual (ms)",
        "Frame index",
        [("Signed error", list(enumerate(laser["errors_ms"], 1)))],
        height=103,
        limits=(0, 108),
    )
    p.table(
        404,
        ["Time map", "Bias", "Median", "P95", "Maximum", "Within 1 ms"],
        [
            (
                label,
                f"{s['bias_ms']:+.3f}",
                f"{s['median_abs_ms']:.3f}",
                f"{s['p95_abs_ms']:.3f}",
                f"{s['max_abs_ms']:.3f}",
                f"{s['within']} / {s['count']}",
            )
            for label, s in [("Camera to scan", laser), ("Left to right camera", right)]
        ],
        [142, 63, 72, 59, 83, 101],
        height=28,
        size=10.4,
    )
    p.paragraph(
        LEFT,
        512,
        f"Values are in milliseconds. Bias is the mean predicted time minus recorded time. Median, P95 and maximum use absolute residuals. The first camera time was {laser['initial_difference_ms']:.2f} ms later than the scan timestamp. Subtracting each starting time removes this initial offset.",
        size=10.7,
        leading=14.6,
        bottom=567,
    )
    p.block(
        600,
        "A separate five-finger simulation check",
        f"Frames 99 and 186 were mapped to 0 and 2,900 ms in the M1 fixture. At five other constructed frame indices, the largest discrepancy from the simulated contact markers was {fixture['summary']['max_abs_ms']:.2f} ms. This measures rounding at 30 fps. Physical contact latency requires a shared recording.",
        681,
    )
    cite(
        p,
        722,
        "Signed residuals, interpolation rate and individual finger records",
        "examples/validation/clock.json",
    )


def calibration(p, rig):
    s = rig["summary"]
    p.page(
        "05   Stereo calibration",
        "A check on unseen poses",
        "Nine OpenCV chessboard pairs determined the camera model. Four additional poses tested whether matching corners moved to the same image row after rectification.",
    )
    p.measures(
        [
            ("Median before", f"{s['median_before_px']:.2f} px"),
            ("Median after", f"{s['median_after_px']:.3f} px"),
            ("P95 after", f"{s['p95_after_px']:.3f} px"),
        ]
    )
    p.text(LEFT, 307, "Vertical differences on reserved poses", 15, BOLD)
    p.table(
        325,
        ["Pose", "Raw (px)", "Corrected (px)", "Redetected (px)", "Edge error"],
        [
            (
                c["suffix"],
                f"{c['median_before_px']:.3f}",
                f"{c['median_after_px']:.3f}",
                f"{c['remapped_median_px']:.3f}",
                f"{c['median_edge_error_pct']:.3f}%",
            )
            for c in rig["poses"]
            if c["split"] == "check"
        ],
        [66, 86, 122, 138, 108],
        height=27,
        size=10.5,
    )
    p.paragraph(
        LEFT,
        482,
        f"Entries are medians. The first two measurements use the same {s['corners']} corner pairs before and after geometric correction. Redetection locates new corners on all eight resampled images. The joint fit had an RMS reprojection error of {s['rms_px']:.3f} px.",
        size=10.9,
        leading=15,
        bottom=531,
    )
    p.block(
        569,
        "The scale check is relative",
        f"Triangulating {s['edges']} neighbouring corner pairs gave a median absolute edge error of {s['median_edge_error_pct']:.3f}% and a P95 of {s['p95_edge_error_pct']:.3f}%. The original square pitch is unverified. A uniform error in the supplied pitch scales every depth and baseline without changing the percentage error. Independent physical distances are essential.",
        659,
    )
    cite(
        p,
        692,
        "OpenCV 4.12.0    /    List of source pairs",
        "https://github.com/opencv/opencv/blob/4.12.0/samples/data/stereo_calib.xml",
    )
    cite(p, 722, "Camera fit and reserved-pose residuals", "examples/validation/rig.json")


def depth(p, stereo):
    m = stereo["summary"]
    s = m["all"]
    frames = stereo["frames"]
    p.page(
        "06   Independent depth measurements",
        "Error rises with distance",
        "Stereo estimates were compared with laser measurements in a moving scene. The camera geometry came from KITTI. The chessboard calibration on the previous page was a separate experiment.",
    )
    p.measures(
        [
            ("Projected laser returns", f"{s['reference']:,}"),
            ("Valid estimates", f"{s['accepted']:,}"),
            ("Coverage", percent(s["coverage"])),
        ]
    )
    p.text(LEFT, 303, "Absolute axial error by laser reference distance", 15, BOLD)
    rows = []
    for label, name in [
        ("Below 10", "under_10m"),
        ("10 to <20", "10_to_20m"),
        ("20 to <40", "20_to_40m"),
        ("40 and up", "40m_and_over"),
        ("All", "all"),
    ]:
        r = m[name]
        rows.append(
            (
                label,
                f"{r['reference']:,}",
                f"{r['reference'] - r['accepted']:,}",
                percent(r["coverage"]),
                f"{r['median_abs_m']:.3f}",
                f"{r['p95_abs_m']:.3f}",
            )
        )
    p.table(
        321,
        ["Band (m)", "Reference", "Rejected", "Coverage", "Median (m)", "P95 (m)"],
        rows,
        [75, 97, 87, 85, 98, 78],
        height=26,
        size=10.3,
    )
    p.paragraph(
        LEFT,
        497,
        f"Each reference is the nearest positive laser return projected to a left-image pixel. Coverage uses all such pixels. Errors use accepted estimates only. The mean signed difference was {s['bias_m']:+.3f} m, yet {s['over_1m']:,} estimates differed by more than 1 m. The overall RMSE was {s['rmse_m']:.2f} m.",
        size=10.9,
        leading=15,
        bottom=550,
    )
    p.block(
        588,
        "Reconstruction and rejection",
        f"All {len(frames)} rectified monochrome pairs were matched at 1242 x 375 pixels. Semi-global block matching used 5 px blocks, disparities 0 to 127 and a 1 px reverse check. The {stereo['rig']['baseline_mm']:.2f} mm baseline and camera matrices were supplied by KITTI. Maximum view skew was {max(r['skew_ms'] for r in frames):.3f} ms, below the 5 ms limit. No pair failed the time check.",
        683,
    )
    cite(
        p,
        722,
        "KITTI raw data    /    26 September 2011, drive 0001",
        "https://www.cvlibs.net/datasets/kitti/raw_data.php",
    )


def motion(p, stereo):
    m = stereo["summary"]
    p.page(
        "07   Motion and scene composition",
        "Moving targets and depth",
        "Laser returns within labelled 3D boxes allow a closer look at moving objects. Comparing the two trajectories shows why overall accuracy can hide large object-level errors.",
    )
    p.pdf.setLineJoin(1)
    p.plot(
        205,
        "Median absolute depth error by frame (m)",
        "Frame index",
        [
            (kind.title(), [(r["frame"], r[kind]["median_abs_m"]) for r in stereo["frames"]])
            for kind in ("tram", "cyclist")
        ],
        height=100,
        limits=(0, 108),
    )
    rows = []
    for label, name in [
        ("All boxes", "boxes"),
        ("Tram", "tram"),
        ("Cyclist", "cyclist"),
        ("Under 5 m/s", "speed_under_5"),
        ("5 to <10 m/s", "speed_5_to_10"),
        ("10 m/s and up", "speed_over_or_equal_10"),
        ("Unknown speed", "speed_unknown"),
    ]:
        r = m[name]
        rows.append(
            (
                label,
                f"{r['reference']:,}",
                percent(r["coverage"]),
                f"{r['median_reference_m']:.1f}",
                f"{r['bias_m']:+.3f}",
                f"{r['median_abs_m']:.3f}",
                f"{r['p95_abs_m']:.3f}",
            )
        )
    p.table(
        392,
        ["Group", "Returns", "Valid", "Z (m)", "Bias", "Median", "P95"],
        rows,
        [109, 77, 73, 60, 64, 76, 61],
        height=23,
        size=9.8,
    )
    p.paragraph(
        LEFT,
        597,
        "Z is the median laser distance. All errors are in metres. Bias is mean stereo minus laser Z. Median and P95 use absolute errors. Object categories overlap the speed groups. The last four rows partition all returns inside boxes.",
        size=10.4,
        leading=14,
        bottom=635,
    )
    p.paragraph(
        LEFT,
        659,
        "Speed is the absolute change in box centre Z per second relative to the moving camera. Its apparent association with error is confounded by range. Overlaps and missing prior poses leave speed unknown. Laser sampling time, mixed surfaces and occlusion can also affect the comparison.",
        size=10.4,
        leading=14,
        bottom=700,
    )
    cite(
        p,
        722,
        "Point counts, frame-level errors and exploratory speed groups",
        "examples/validation/range.json",
    )


def reproduce(p):
    checked = data("platforms")
    hosted = checked["mac_offline_run"]
    mac = hosted["check"]["environment"]
    p.page(
        "08   Reproduction and limits",
        "Scope of the evidence",
        "The software runs offline with the bundled examples. Replicating the field study requires the original data listed in the source manifest. Each archive is checked before analysis.",
    )
    p.notes(
        [
            (
                "01   Reproduce the measurements",
                "Install the pinned Python dependencies. Use the protocol below to obtain and verify the 42 source files, then run the five validation scripts. Compare the resulting JSON tables before rebuilding this report. No source image or recording is embedded.",
            ),
            (
                "02   Repeat on the intended cameras",
                "Record sessions that vary illumination, speed and background. Freeze the preset and visibility rules before testing. Have two people label the same subset without detector overlays. Save disagreements before adjudication and report results separately for each session.",
            ),
            (
                "03   Establish independent timing and scale",
                "For a hand experiment, reserve a shared event per finger after fitting two anchors. For stereo, measure the board pitch and baseline, then test a marker at known depths and speeds. Driving data cannot certify accuracy at manipulation distances.",
            ),
            (
                "04   Software verification",
                f"Linux x86-64 and macOS {mac['macos']} on {mac['architecture']} passed all five examples. After installation from {hosted['verified_wheels']} local wheels, the hosted Mac passed {hosted['application_tests']['passed']} application tests and {hosted['browser_tests']['passed']} browser tests. Camera access requires a local check. No actuator was operated.",
            ),
        ],
        top=195,
        step=104,
        size=11.1,
    )
    cite(p, 610, "Native Mac installation and browser tests", hosted["url"])
    cite(p, 638, "Evaluation source    /    VISTA Lab 4.6.0", f"{REPO}/tree/{CODE}")
    cite(p, 666, "Protocol, sources and reproduction commands", "docs/validation.md")
    cite(p, 694, "Dataset URLs and SHA-256 digests", "configs/field-sources.json")
    cite(
        p,
        722,
        "Installation, offline checks and camera procedure",
        f"{REPO}/blob/v{VERSION}/output/pdf/VISTA-Lab-Installation-and-Run-Guide.pdf",
    )


def build(path=OUT):
    p = ResearchPaper(path, "Field validation")
    clips = data("tracking")["clips"]
    fish = data("occlusion")["clips"]
    clocks = data("clock")
    stereo = data("range")
    overview(p, clips, fish, clocks, stereo)
    transfer(p, clips)
    labels(p, clips)
    identities(p, fish)
    timing(p, clocks)
    calibration(p, data("rig"))
    depth(p, stereo)
    motion(p, stereo)
    reproduce(p)
    p.finish()


if __name__ == "__main__":
    build()
