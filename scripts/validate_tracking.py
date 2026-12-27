"""Evaluate the frozen 4.5 preset, a separate initialised tracker and second point readings."""

import argparse
import io
import json
import math
from pathlib import Path
from zipfile import ZipFile

import cv2
import numpy as np
from field_sources import OUT, ROOT, checked, save

from vista_lab.clock import Timeline
from vista_lab.detect import Detector
from vista_lab.model import Reference
from vista_lab.research.agreement import agreement
from vista_lab.research.preset import Preset
from vista_lab.research.template import follow, score_template
from vista_lab.research.tune import Search, compare
from vista_lab.sources import file_id


class Sequence:
    def __init__(self, root, year, name):
        self.name = name
        self.video = checked(root, f"{name}-frames.zip")
        self.labels = checked(root, f"{name}-labels.zip")
        manifest = json.loads(checked(root, f"vot{year}-main.json").read_text())
        self.info = next(s for s in manifest["sequences"] if s["name"] == name)
        with ZipFile(self.labels) as z:
            coords = np.loadtxt(io.BytesIO(z.read("groundtruth.txt")), delimiter=",")
        if coords.shape != (self.info["length"], 8) or not np.isfinite(coords).all():
            raise ValueError("Expected one finite quadrilateral per frame.")
        polygons = coords.reshape(-1, 4, 2)
        self.refs = {
            i: Reference(i, float(x), float(y), True)
            for i, (x, y) in enumerate(polygons.mean(axis=1))
        }
        low = polygons[0].min(axis=0)
        self.box = [*low.tolist(), *(polygons[0].max(axis=0) - low).tolist()]

    def identity(self):
        return file_id(self.video)

    def images(self):
        pattern = self.info["channels"]["color"]["pattern"]
        with ZipFile(self.video) as z:
            for i in range(self.info["length"]):
                raw = z.read(pattern % (i + 1))
                image = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
                if image is None or image.shape[:2] != (self.info["height"], self.info["width"]):
                    raise ValueError("Unexpected frame dimensions.")
                yield image

    def frames(self):
        fps = self.info["fps"]
        clock = Timeline("video_pts", fps)
        for i, im in enumerate(self.images()):
            yield im, clock.advance(i * 1000 / fps), self.refs[i]


def compare_centres(seq, selected):
    detectors = {"default": Detector(), "selected": Detector(selected.detector)}
    hits = dict.fromkeys(detectors, 0)
    for i, (im, stamp, r) in enumerate(seq.frames()):
        for key, detector in detectors.items():
            d = detector.update(im, stamp).detection
            if i and d and math.hypot(d.x - r.x, d.y - r.y) <= 5:
                hits[key] += 1
    rows = list(follow(seq.images(), seq.box))
    return {**hits, "initialised": score_template(rows, seq.refs, 5)[0]}


def measure(source):
    cv2.setNumThreads(1)
    inputs = [
        Sequence(source, year, name)
        for year, name in [(2019, "ball3"), (2016, "sphere"), (2016, "dinosaur")]
    ]
    baseline = ROOT / "examples/research/tune/transfer.json"
    cfg = json.loads(baseline.read_text())["configuration"]
    preset = Preset.parse(cfg["preset"])
    ids = {x["input_id"] for x in cfg["development"] + cfg["held"]}
    if ids.intersection(s.identity().removeprefix("sha256:") for s in inputs):
        raise ValueError("Old material in the new test set")
    test, _ = compare(
        inputs, preset, Search(miss_px=cfg["miss_px"], kalman_weight=cfg["kalman_weight"]), set()
    )
    readings = json.loads((OUT / "second-readings.json").read_text())
    for seq, row in zip(inputs, test, strict=True):
        row["hits_after_initialisation"] = compare_centres(seq, preset)
        if seq.name in readings["points"]:
            second = {i: Reference(i, x, y, True) for i, x, y in readings["points"][seq.name]}
            row["agreement"] = agreement(seq.refs, second)[0]
    return {
        "preset_source": file_id(baseline),
        "clips": test,
        "radius_px": 5,
        "reading_method": readings["method"],
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--source", required=True, type=Path)
    save("tracking.json", measure(cli.parse_args().source))
