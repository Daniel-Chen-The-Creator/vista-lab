"""Test pixel-to-identity tracking on annotated, unaltered 3D-ZeF20 top views."""

import argparse
import csv
import io
import json
import math
from dataclasses import asdict, replace
from pathlib import Path
from zipfile import ZipFile

import cv2
from field_sources import ROOT, checked, save

from vista_lab.detect import candidates
from vista_lab.model import DetectionConfig
from vista_lab.research.mot_scores import evaluate_tracks, interruptions
from vista_lab.research.multi import TrackConfig, Tracker
from vista_lab.sources import capture

# The right half of the official raw preview is the 1352 x 760 top view.
# Crop to the tank, excluding the reflected border. Restore view coordinates for scoring.
ROI = (315, 28, 1030, 700)
FRAMES = {1: 7188, 2: 900, 3: 1800, 4: 910}


def reference(path, number, n):
    with ZipFile(path) as z:
        text = z.read(f"3DZeF20Lables/train/ZebraFish-0{number}/gt/gt.txt").decode()
    refs = []
    seen = set()
    for values in csv.reader(io.StringIO(text)):
        i, target = int(values[0]) - 1, int(values[1])
        x, y, w, h = map(float, values[7:11])
        if len(values) != 19 or (i, target) in seen or not 0 <= i < n or min(w, h) <= 0:
            raise ValueError("Unexpected dataset annotation.")
        seen.add((i, target))
        refs.append(
            dict(
                frame_index=i,
                target_id=target,
                x_px=(x + w / 2) / 2,
                y_px=(y + h / 2) / 2,
                visible=1,
                occluded=int(values[11]),
            )
        )
    if len(refs) != n * (2 if number in (1, 3) else 5):
        raise ValueError("Unexpected label count")
    return refs


def measure(source, number, cfg, options):
    path = checked(source, f"z{number}.mp4")
    tracks = {"motion": [], "last": []}
    trackers = {name: Tracker(options, cfg, motion=name == "motion", fps=60) for name in tracks}
    x0, y0, x1, y1 = ROI
    n = 0
    with capture(path) as video:
        if not math.isclose(video.fps, 60):
            raise ValueError("Expected 60 fps")
        for i, (image, _) in enumerate(video.frames()):
            if image.shape[:2] != (760, 2704):
                raise ValueError("Expected original paired preview dimensions.")
            top = image[y0:y1, 1352 + x0 : 1352 + x1]
            ds = [replace(d, x=d.x + x0, y=d.y + y0) for d in candidates(top, cfg)]
            for name, tracker in trackers.items():
                tracks[name].extend(tracker.update(i, 1000 * i / 60, ds))
            n += 1
    if n != FRAMES[number]:
        raise ValueError("Unexpected frame count")
    # The independent identity labels first enter here, after both trajectories are final.
    refs = reference(checked(source, "labels.zip"), number, n)
    result = dict(sequence=number, frames=n, occluded_boxes=sum(r["occluded"] for r in refs))
    for name, rows in tracks.items():
        summary, events = evaluate_tracks(rows, refs, options.score_radius_px)
        gaps, episodes = interruptions(refs, events)
        summary.update(gaps)
        summary["tracks"] = trackers[name].next_id - 1
        summary["by_duration"] = {}
        for key, low, high in (("short", 1, 24), ("long", 25, n)):
            group = [g for g in episodes if low <= g["duration_frames"] <= high]
            summary["by_duration"][key] = dict(
                total=len(group), retained=sum(g["outcome"] == "retained" for g in group)
            )
        result[name] = summary
    return result


def run(root, development):
    cv2.setNumThreads(1)
    cfg = DetectionConfig(**json.loads((ROOT / "configs/elongated.json").read_text()))
    options = TrackConfig(score_radius_px=30)
    output = []
    for number in (1, 2) if development else (3, 4):
        row = measure(root, number, cfg, options)
        output.append(row)
        print(number, row["motion"], flush=True)
    return dict(
        view="top", fps=60, roi=ROI, detector=asdict(cfg), tracking=asdict(options), clips=output
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--source", type=Path, required=True)
    cli.add_argument("--development", action="store_true")
    args = cli.parse_args()
    save(
        "occlusion-dev.json" if args.development else "occlusion.json",
        run(args.source, args.development),
    )
