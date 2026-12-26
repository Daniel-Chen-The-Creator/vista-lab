"""Compute the acceptance check directly from synthetic pixels, independent of UI."""

import json
from dataclasses import asdict
from math import sqrt

from vista_lab.engine import Processor
from vista_lab.synthetic import Sequence, Synthetic


def run() -> dict:
    spec = Sequence(scene="clean", seed=42, frames=150, radius=15)
    stream = Synthetic(spec)
    processor = Processor("synthetic", spec.fps)
    squared = []
    for i, frame in enumerate(stream.frames()):
        detection = processor.step(*frame).observation.detection
        truth = stream.reference(i)
        if detection is not None:
            squared.append((detection.x - truth.x) ** 2 + (detection.y - truth.y) ** 2)
    if not squared:
        raise ValueError("No valid observations")
    rmse = sqrt(sum(squared) / len(squared))
    coverage = len(squared) / spec.frames
    return {
        "source": "synthetic",
        "sequence": asdict(spec),
        "detected": len(squared),
        "coverage": coverage,
        "rmse_px": rmse,
        "passed": coverage >= 0.99 and rmse <= 2,
    }


if __name__ == "__main__":
    result = run()
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["passed"] else 1)
