"""Recompute a two-clip VOT2016 case study from local archives, or typeset its saved scores."""

import argparse
import hashlib
import io
import json
from dataclasses import asdict, replace
from pathlib import Path
from zipfile import ZipFile

import cv2
import numpy as np

from vista_lab.engine import Processor
from vista_lab.model import DetectionConfig, Experiment, Reference
from vista_lab.publication import BOLD
from vista_lab.research.commands import detector
from vista_lab.research.paper import ResearchPaper, fmt, percent
from vista_lab.research.review import evaluate
from vista_lab.run import settings

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "examples/research/video-evaluation.json"
MANIFEST = "https://data.votchallenge.net/vot2016/main/description.json"


def archive(path, spec):
    # Validate the exact archive version against the dataset's native checksums.
    if hashlib.sha1(path.read_bytes()).hexdigest() != spec["checksum"]:
        raise ValueError(f"VOT2016 archive mismatch in {path.name}")
    return ZipFile(path)


def measure(source):
    cfg = detector(ROOT / "configs/blur-ball.json")
    options = {"Default": DetectionConfig(), "Disc": replace(cfg, shape="disc"), "Blur": cfg}
    data = json.loads((source / "vot2016-main.json").read_text())
    results = {}
    for name in ["ball1", "ball2"]:
        spec = next(item for item in data["sequences"] if item["name"] == name)
        color = spec["channels"]["color"]
        labels = spec["annotations"]
        with archive(source / f"{name}-anno16.zip", labels) as z:
            points = np.loadtxt(io.BytesIO(z.read("groundtruth.txt")), delimiter=",")
            if points.shape != (spec["length"], 8):
                raise ValueError("Expected one four-corner label per frame")
            refs = {
                i: Reference(i, float(x), float(y), True)
                for i, (x, y) in enumerate(points.reshape(-1, 4, 2).mean(axis=1))
            }
        scores = {}
        with archive(source / f"{name}-frames.zip", color) as z:
            for key, config in options.items():
                proc = Processor("video_pts", spec["fps"], config)
                samples = []
                for i in range(len(refs)):
                    im = cv2.imdecode(
                        np.frombuffer(z.read(color["pattern"] % (i + 1)), np.uint8),
                        cv2.IMREAD_COLOR,
                    )
                    if im is None or im.shape[:2] != (spec["height"], spec["width"]):
                        raise ValueError("Invalid video frame")
                    samples.append(proc.step(im, i * 1000 / spec["fps"]))
                meta = dict(
                    run_id=name,
                    input_id=color["checksum"],
                    width=spec["width"],
                    height=spec["height"],
                    frame_count=spec["length"],
                    fps=spec["fps"],
                    config=settings(config),
                )
                study = evaluate(Experiment(meta, samples, {}), refs)
                scores[key] = study.summary
        results[name] = dict(
            scores=scores,
            frames_sha1=color["checksum"],
            labels_sha1=labels["checksum"],
            fps=spec["fps"],
            frames=spec["length"],
        )
    return dict(
        manifest=MANIFEST,
        profiles={key: asdict(cfg) for key, cfg in options.items()},
        threshold_px=5,
        sequences=results,
    )


def paper(data):
    p = ResearchPaper(ROOT / "output/pdf/VISTA-Lab-Video-Evaluation.pdf", "Video evaluation")
    clips = data["sequences"]
    n = clips["ball1"]["frames"]
    raw = clips["ball1"]["scores"]["Blur"]["methods"][0]
    p.page(
        "01   Field study",
        "Tracking a ball in motion",
        "How much does motion blur affect a colour detector? Two VOT2016 recordings test centre localisation and transfer to a different ball.",
    )
    p.measures(
        [
            ("Labelled frames", str(sum(c["frames"] for c in clips.values()))),
            ("ball1  /  blur coverage", percent(raw["coverage"])),
            ("ball1  /  within 5 px", percent(raw["in_tolerance"])),
        ]
    )
    p.text(46, 302, "Raw detections by recording", 14, BOLD)
    rows = []
    for clip, c in clips.items():
        for name, profile in c["scores"].items():
            r = profile["methods"][0]
            rows.append(
                (
                    clip,
                    name,
                    f"{r['compared']} / {c['frames']}",
                    fmt(r["rmse_px"]),
                    round(r["in_tolerance"] * c["frames"]),
                    percent(r["in_tolerance"]),
                )
            )
    p.table(
        320,
        ["Sequence", "Profile", "Compared", "RMSE (px)", "Hits", "Hit rate"],
        rows,
        [91, 76, 98, 95, 62, 98],
        size=10.6,
    )
    p.notes(
        [
            (
                "What changes with the shape test?",
                f"On ball1 the adapted hue range with the roundness test yields {rows[1][4]} hits in {n} frames. Allowing elongated contours increases this to {rows[2][4]}. Conditional error also increases because the second detector reports positions on more difficult frames.",
            ),
            (
                "Where does the detector fail?",
                "The adapted colour range misses the ball throughout ball2. A high score on a single recording gives little evidence of colour transfer. The three default responses on ball2 all fall outside the acceptance radius.",
            ),
        ],
        top=551,
        step=93,
        size=11.1,
    )
    p.page(
        "02   Evidence and limits",
        "Measuring estimation error",
        "Each estimator receives identical detections from the blur profile on ball1. Predictions can fill gaps while introducing error during abrupt motion.",
    )
    p.table(
        197,
        ["Estimator", "Count", "RMSE (px)", "Paired (px)", "P95 (px)", "Within 5 px"],
        [
            (
                m["method"],
                m["compared"],
                fmt(m["rmse_px"]),
                fmt(m["paired_rmse_px"]),
                fmt(m["p95_px"]),
                percent(m["in_tolerance"]),
            )
            for m in clips["ball1"]["scores"]["Blur"]["methods"]
        ],
        [92, 59, 88, 95, 87, 99],
        size=10.3,
    )
    p.notes(
        [
            (
                "Reference positions",
                "The mean of four annotated corners defines a centre. Both sequences contain 1280 x 720 JPEG frames sampled at 30 Hz. The tracker processes them in order without receiving the labels or a starting position.",
            ),
            (
                "Denominators",
                "A hit requires an estimate within 5 pixels of a labelled centre. Missing estimates fail this test. RMSE and the 95th percentile use available errors. Paired RMSE uses only frames shared by all three estimators. N/A denotes an empty sample.",
            ),
            (
                "Exploratory design",
                "The disc and blur profiles share an OpenCV hue interval of 166 to 178 and a minimum area of 185 square pixels. The settings were developed on ball1. These descriptive results do not estimate out-of-sample accuracy.",
            ),
            (
                "Source and replication",
                "Kristan et al., The Visual Object Tracking VOT2016 Challenge Results, ECCV Workshops, 2016. The local script checks both source archives. This centre-distance analysis uses a separate protocol from the official challenge.",
            ),
        ],
        top=338,
        step=98,
        size=11.25,
    )
    p.save()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source", type=Path, help="Local directory with manifest and VOT2016 archives"
    )
    args = parser.parse_args()
    if args.source:
        EVIDENCE.parent.mkdir(exist_ok=True, parents=True)
        EVIDENCE.write_text(json.dumps(measure(args.source), indent=2, allow_nan=False) + "\n")
    paper(json.loads(EVIDENCE.read_text()))
