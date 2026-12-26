"""Rebuild the English validation handover for the 4.5.0 research checkpoint."""

import json
from pathlib import Path

from vista_lab.publication import BLACK, BLUE, BOLD, LEFT, MONO, RIGHT, SPAN, H
from vista_lab.research.paper import ResearchPaper

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "examples/research"
OUT = ROOT / "output/pdf/VISTA-Lab-Outstanding-Work.pdf"
REVISION = "d26d5159fd02b73e1320fb48b02f72a0233bd049"
BASE = "https://github.com/Daniel-Chen-The-Creator/vista-lab"


def read(name):
    return json.loads((SOURCE / name).read_text(encoding="utf-8"))


def link(p, y, text, path):
    p.text(LEFT, y, text, 11.5, BOLD, limit=SPAN - 80)
    p.text(RIGHT, y, "View source", 10, align="right")
    p.line(LEFT, y + 8, RIGHT, y + 8, BLUE, 1.4)
    p.pdf.linkURL(
        f"{BASE}/blob/{REVISION}/{path}",
        (LEFT, H - y - 9, RIGHT, H - y + 14),
        relative=0,
        thickness=0,
    )


def build():
    study = read("video-evaluation.json")["sequences"]
    multi = read("multi/results.json")["summary"]["scores"]
    tune = read("tune/results.json")["summary"]
    transfer = read("tune/transfer.json")["summary"]
    sync = read("sync/results.json")["summary"]
    depth = read("depth/results.json")["summary"]
    stereo = read("depth/adirondack.json")
    p = ResearchPaper(OUT, "Remaining work")
    p.page(
        "Research checkpoint    /    26 December 2026",
        "Remaining work",
        "All five modes run offline. The main open question is whether the tracking results hold on new recordings from the intended cameras.",
    )
    p.measures([("Source version", "4.5.0"), ("Tests passed", "159"), ("Line coverage", "95%")])
    p.text(LEFT, 306, "What remains to be verified", 16, BOLD)
    p.table(
        323,
        ["Mode", "Available evidence", "Open validation"],
        [
            ["Video annotation", "Two VOT2016 sequences", "Independent labels on local clips"],
            ["Multiple targets", "Synthetic crossing", "Identities through real occlusions"],
            ["Synchronized replay", "Simulated five-finger traces", "Independent timing reference"],
            ["Parameter search", "Synthetic and real comparisons", "Transfer to a new recording"],
            ["Stereo 3D", "One real static scene", "Moving targets on a measured rig"],
        ],
        [123, 179, 218],
        height=33,
        size=10.2,
    )
    p.block(
        560,
        "Highest priority",
        f"Prioritise a fresh, independently labelled video set. The tuned and default settings both reached the {transfer['selected_loss_px']:.0f} px loss cap on the second real recording. Improving a synthetic score alone cannot resolve this failure.",
        639,
    )
    p.block(
        657,
        "Scope of the checkpoint",
        "The study covers local software, recorded data and simulated hand signals. No physical gripper was operated. Device control remains outside the offline research scope.",
        725,
    )
    p.page(
        "01   Visual tracking",
        "Transfer to new recordings",
        "The first two recordings show why the next comparison needs a locked protocol. The detector profile was selected after viewing the first sequence.",
    )
    p.text(LEFT, 214, "Raw centres within 5 pixels of the reference", 14, BOLD)
    for i, name in enumerate(["ball1", "ball2"]):
        score = study[name]["scores"]["Blur"]["methods"][0]
        hits = round(score["visible"] * score["in_tolerance"])
        pos = 247 + 36 * i
        p.text(LEFT, pos, name, 12, BOLD)
        p.fill(117, pos - 12, 350, 14, BLUE)
        if hits:
            p.fill(117, pos - 12, 350 * score["in_tolerance"], 14, BLACK)
        p.text(RIGHT, pos, f"{hits} / {score['visible']}", 12, BOLD, align="right")
    p.paragraph(
        LEFT,
        315,
        "VOT2016. Black indicates hits with the same blur profile on both clips. Light blue includes misses and detections outside the tolerance. Frames from one clip share a scene.",
        size=10.5,
        leading=14,
        bottom=350,
    )
    p.notes(
        [
            (
                "01   Check the reference labels",
                "Collect independent sessions across changes in speed, light and background. Hide detector overlays. Have a second reviewer mark a subset. Report disagreement in pixels and reconcile visibility labels before scoring.",
            ),
            (
                "02   Verify identities through crossings",
                f"The motion model produced {multi[0]['switches']} identity switches in the synthetic crossing. Reversing the assigned identities after contact gave {multi[2]['switches']} switches on the same images. Label real crossings with independent identity evidence and report IDF1, missed detections and switches per clip.",
            ),
            (
                "03   Repeat the parameter comparison",
                f"Mean capped loss fell from {tune['default_loss_px']:.2f} to {tune['selected_loss_px']:.2f} px on {tune['held_count']} held-out synthetic clips. Freeze the grid, loss and split by recording session. Test the saved preset once on fresh clips. Publish paired loss and coverage, including all regressions.",
            ),
        ],
        top=364,
        step=122,
        size=11.5,
    )
    p.page(
        "02   Timing and depth",
        "Independent measurements",
        "A clock mapping needs a separate timing reference. Depth estimates need a calibrated rig and distances measured independently of the images.",
    )
    p.block(
        216,
        "Check the alignment against a third event",
        f"The replay paired {sync['matched']:,} of {sync['requests']:,} frame and finger requests. The remaining {sync['outside']:,} fell outside the simulated trace. Use two shared events to set a clock map. Reserve a third event to measure timing error and report the residual by finger. Physical latency remains unknown.",
        304,
    )
    p.text(LEFT, 332, "Depth errors in one static scene", 15, BOLD)
    p.table(
        351,
        ["Matching grid", "Coverage", "Median error", "95th percentile"],
        [
            [
                "Full" if r["scale"] == 1 else "Half",
                f"{r['coverage']:.1%}",
                f"{r['own']['median_mm']:.2f} mm",
                f"{r['own']['p95_mm']:.2f} mm",
            ]
            for r in stereo["results"]
        ],
        [144, 103, 131, 142],
        height=29,
        size=10.8,
    )
    p.paragraph(
        LEFT,
        461,
        f"Middlebury 2014, Adirondack. Coverage uses {stereo['valid_reference']:,} pixels with reference disparity. Each row describes absolute depth error on its own accepted pixels. The two masks overlap at {stereo['shared']:,} pixels.",
        size=10.7,
        leading=14.5,
        bottom=509,
    )
    p.notes(
        [
            (
                "Calibrate the camera pair",
                "The software expects externally rectified views. Measure the baseline, verify left and right order, and check the projection matrices at the capture resolution. Retain calibration images and residuals locally.",
            ),
            (
                "Measure a moving target",
                f"The simulated trajectory yielded {depth['valid']} valid pairs out of {depth['total']}. Repeat at known distances and speeds with synchronised recordings. Report depth bias, error percentiles and rejection counts, including skew and missing views.",
            ),
        ],
        top=523,
        step=104,
        size=11.1,
    )
    p.page(
        "03   Reproducibility",
        "Resume the evaluation",
        "The checkpoint fixes the code, example results and analysis settings. Use the linked revision to reproduce the reported results before collecting new data.",
    )
    p.text(LEFT, 208, "Verified environment", 15, BOLD)
    p.paragraph(
        LEFT,
        231,
        "Linux x86-64, CPython 3.11 and headless Chromium. The test suite includes browser interaction, a read-only simulation reference, stereo geometry, file imports and numerical exports.",
        size=11.5,
        bottom=278,
    )
    p.fill(LEFT, 289, SPAN, 86)
    for i, cmd in enumerate(
        [
            "python -m vista_lab --version",
            "python -m vista_lab depth --example",
            "python -m vista_lab ui",
        ]
    ):
        p.text(LEFT + 15, 311 + 23 * i, cmd, 11.5, MONO)
    p.block(
        410,
        "Verify the Mac installation",
        "Install this revision on the target Mac. Launch the local workbench, verify camera permission and release, then repeat an offline example and inspect its exported tables and PDF. Record the OS, chip, camera and Python versions.",
        487,
    )
    p.text(LEFT, 515, "Evidence and instructions", 15, BOLD)
    link(p, 546, "Installation at the tested revision", "README.md")
    link(p, 577, "Five research modes and input specifications", "docs/research-modes.md")
    link(p, 608, "Real video transfer experiment", "examples/research/tune/transfer.json")
    link(p, 639, "Stereo reference comparison", "examples/research/depth/adirondack.json")
    p.text(LEFT, 688, "Tested code", 10, BOLD)
    p.text(LEFT + 80, 688, REVISION, 10, MONO)
    p.pdf.linkURL(
        f"{BASE}/commit/{REVISION}", (LEFT, H - 695, RIGHT, H - 673), relative=0, thickness=0
    )
    p.text(
        LEFT,
        713,
        "New recordings, device logs and independent annotations remain local to the experiment.",
        10,
    )
    p.finish()


if __name__ == "__main__":
    build()
