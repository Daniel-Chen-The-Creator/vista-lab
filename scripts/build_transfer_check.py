"""Test the tuner on the VOT2016 pair and quantify the influence of target size."""

import argparse
import hashlib
import io
import json
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
from build_field_study import MANIFEST, archive

from vista_lab.clock import Timeline
from vista_lab.model import Reference
from vista_lab.publication import BOLD
from vista_lab.research.paper import ResearchPaper, fmt, percent
from vista_lab.research.tune import run_search

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "examples/research/tune"
RESULT = BASE / "transfer.json"


class VotRecording:
    def __init__(self, source, name):
        self.name = name
        self.video = source / f"{name}-frames.zip"
        self.labels = source / f"{name}-anno16.zip"
        meta = json.loads((source / "vot2016-main.json").read_text())
        self.specification = next(x for x in meta["sequences"] if x["name"] == name)
        self.digest = hashlib.sha256(self.video.read_bytes()).hexdigest()

    def identity(self):
        return self.digest

    def describe(self):
        return dict(
            name=self.name,
            input_id=self.digest,
            labels_id=hashlib.sha256(self.labels.read_bytes()).hexdigest(),
        )

    def frames(self):
        meta = self.specification
        clock = Timeline("video_pts", meta["fps"])
        with archive(self.labels, meta["annotations"]) as f:
            points = (
                np.loadtxt(io.BytesIO(f.read("groundtruth.txt")), delimiter=",")
                .reshape(-1, 4, 2)
                .mean(axis=1)
            )
        color = meta["channels"]["color"]
        with archive(self.video, color) as z:
            for i, (x, y) in enumerate(points):
                frame = cv2.imdecode(
                    np.frombuffer(z.read(color["pattern"] % (i + 1)), np.uint8), cv2.IMREAD_COLOR
                )
                yield (
                    frame,
                    clock.advance(i * 1000 / meta["fps"]),
                    Reference(i, float(x), float(y), True),
                )


def measure(source):
    dev = VotRecording(source, "ball1")
    test = VotRecording(source, "ball2")
    study = run_search(development=[dev], held=[test])
    return dict(
        manifest=MANIFEST,
        summary=study.summary,
        configuration=study.configuration,
        transfer=study.tables["heldout"][0],
    )


def paper():
    results = json.loads(RESULT.read_text())
    s = results["summary"]
    c = results["configuration"]
    t = results["transfer"]
    p = ResearchPaper(ROOT / "output/pdf/VISTA-Lab-Transfer-Check.pdf", "Transfer analysis")
    p.page(
        "01   Transfer analysis",
        "When tuning stops helping",
        "A detector selected on one ball recording fails to localise a different ball. The response count alone conceals that failure.",
    )
    p.measures(
        [
            ("Development frames", "105"),
            ("Transfer frames", str(t["frames"])),
            ("Test loss reduction", percent(s["relative_gain"])),
        ]
    )
    p.text(46, 307, "Changing colour and apparent size", 14, BOLD)
    rows = []
    for key, label, condition in [
        ("baseline", "Default", "default"),
        ("winner", "Selected", "selected"),
    ]:
        dev = s[key]
        rows.append(
            (
                label,
                fmt(dev["loss_px"]),
                fmt(t[condition + "_loss_px"]),
                percent(t[condition + "_raw_coverage"]),
                fmt(t[condition + "_kalman_rmse_px"]),
            )
        )
    p.table(
        327,
        ["Profile", "Dev. loss (px)", "Test loss (px)", "Raw coverage", "Kalman RMSE (px)"],
        rows,
        [87, 101, 101, 100, 131],
    )
    p.notes(
        [
            (
                "The selected profile",
                f"The {s['candidates']} candidates used the labelled centres of ball1 for colour proposals and ranking. The selected blur profile responded on {s['winner']['raw_coverage']:.1%} of those frames. On ball2, only {round(t['selected_raw_coverage'] * t['visible'])} raw detections were recorded. All were more than {c['miss_px']:g} pixels from the target.",
            ),
            (
                "Why coverage is insufficient",
                "Coverage and Kalman RMSE in the table refer to ball2. RMSE conditions on available estimates. A filter can preserve an incorrect track and increase coverage. Both configurations reach the same capped loss on this recording.",
            ),
            (
                "Exploratory status",
                "An earlier loss charged for raw misses alone and rewarded distant detections. After inspecting this failure, we replaced that term with capped raw distance. This pair is a diagnostic case. An independent test requires new recordings.",
            ),
        ],
        top=441,
        step=96,
        size=11,
    )
    scores = pd.read_csv(BASE / "heldout.csv")
    small = scores.scene == "stationary"
    gains = -scores.change_px
    share = gains[small].sum() / gains.sum()
    p.page(
        "02   Sensitivity analysis",
        "How target size affects loss",
        "The synthetic benchmark contains three clips of a stationary six-pixel-radius disc. We recompute the mean loss with and without this subgroup, keeping the preset fixed.",
    )
    p.measures(
        [
            ("Small-target clips", f"{sum(small)} of {len(small):d}"),
            ("Share of reduction", percent(share)),
            ("Other clips", str(sum(~small))),
        ]
    )
    p.table(
        307,
        ["Subset", "Clips", "Default (px)", "Selected (px)", "Difference (px)"],
        [
            (
                label,
                len(part),
                fmt(part.default_loss_px.mean()),
                fmt(part.selected_loss_px.mean()),
                fmt(part.change_px.mean()),
            )
            for label, part in [
                ("All recordings", scores),
                ("Small and stationary", scores[small]),
                ("Other conditions", scores[~small]),
            ]
        ],
        [145, 55, 96, 105, 119],
        size=10.2,
    )
    p.notes(
        [
            (
                "Interpretation",
                f"Small stationary targets contribute {share:.1%} of the total reduction in loss. The default area floor is 165 square pixels. The selected floor is 100. A six-pixel-radius circle has a geometric area of about 113 square pixels.",
            ),
            (
                "Limits of the comparison",
                "The difference is selected minus default. The subset analysis is descriptive. Size and motion change together, so this comparison cannot isolate a causal effect of size. All test clips use the same renderer as the development clips.",
            ),
            (
                "Sources",
                "Kristan et al., The Visual Object Tracking VOT2016 Challenge Results, ECCV Workshops, 2016. The case study uses native JPEG frames and mean corner positions. The synthetic analysis uses the 15 paired clips in the parameter search study.",
            ),
        ],
        top=461,
        step=91,
        size=10.9,
    )
    p.save()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--source", type=Path)
    args = cli.parse_args()
    if args.source:
        cv2.setNumThreads(1)
        RESULT.write_text(
            json.dumps(measure(args.source), sort_keys=True, indent=2, allow_nan=False) + "\n"
        )
    paper()
