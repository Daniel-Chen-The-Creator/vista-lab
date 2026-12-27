"""Assess independent pose geometry without inferring the printed square size."""

import argparse
from pathlib import Path

import cv2
import numpy as np
from field_sources import checked, save

from vista_lab.research.rectify import Rectification
from vista_lab.research.stereo_calibration import Board, read_observations, solve


def run(source):
    cv2.setNumThreads(1)
    files = [
        tuple(checked(source, f"board/{side}{n:02}.jpg") for side in ("left", "right"))
        for n in (*range(1, 10), 11, 12, 13, 14)
    ]
    # The public examples have no verified printed pitch. The unit for this run is one square.
    board = Board(9, 6, 1.0, 4)
    size, observations, _ = read_observations(files, board)
    params, summary, rows = solve(size, observations, board)
    rectifier = Rectification.parse(params)
    for i, (a, b) in enumerate(files):
        rows[i]["suffix"] = a.stem.removeprefix("left")
        if i < len(files) - board.holdout:
            continue
        images = rectifier.pair(cv2.imread(str(a), 0), cv2.imread(str(b), 0))
        corners = []
        for image in images:
            found, pts = cv2.findChessboardCorners(image, (9, 6))
            if found:
                pts = cv2.cornerSubPix(image, pts, (5, 5), (-1, -1), (3, 60, 1e-6))
                corners.append(pts.reshape(-1, 2))
        r = rows[i]
        r["redetected_views"] = len(corners)
        if len(corners) == 2:
            y1, y2 = [p[:, 1] for p in corners]
            r["remapped_median_px"] = float(
                min(np.median(np.abs(y1 - y2)), np.median(np.abs(y1 - y2[::-1])))
            )
    return dict(
        source="OpenCV 4.12.0 stereo_calib.xml",
        baseline_squares=params["rig"]["baseline_mm"],
        units="board squares",
        summary=summary,
        poses=rows,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--source", required=True, type=Path)
    save("rig.json", run(cli.parse_args().source))
