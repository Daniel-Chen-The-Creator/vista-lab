"""Fit two anchors to recorded timestamps and test the 106 interior samples."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import numpy as np
from field_sources import ROOT, checked, save

from vista_lab.db import Store
from vista_lab.research.checkpoints import residuals
from vista_lab.research.sync import Clock, synchronize
from vista_lab.run import synthetic_run

DRIVE = "2011_09_26_drive_0001_sync"
PREFIX = f"2011_09_26/{DRIVE}"


def timestamps(archive, sensor):
    raw = archive.read(f"{PREFIX}/{sensor}/timestamps.txt").decode().splitlines()
    ns = np.asarray(raw, dtype="datetime64[ns]").astype(np.int64)
    if len(ns) != 108 or not (np.diff(ns) > 0).all():
        raise ValueError("Unexpected timestamp series")
    return ns


def timed_trial(left, other):
    times = ((left - left[0]) / 1e6).tolist()
    target = (other - other[0]) / 1e6
    model = Clock(anchor_frame=0, second_frame=len(times) - 1, second_ms=float(target[-1]))
    anchor, rate = model.fit(times, [])
    offsets = (left - other) / 1e6
    errors = [
        (times[i] - times[anchor]) * rate - float(target[i]) for i in range(1, len(times) - 1)
    ]
    return dict(
        anchors=[0, len(times) - 1],
        rate=rate,
        initial_difference_ms=float(offsets[0]),
        last_difference_ms=float(offsets[-1]),
        tolerance_ms=1.0,
        **residuals(errors, 1.0),
        errors_ms=errors,
    )


def run(source):
    with ZipFile(checked(source, DRIVE + ".zip")) as archive:
        left = timestamps(archive, "image_00")
        scans = timed_trial(left, timestamps(archive, "velodyne_points"))
        right = timed_trial(left, timestamps(archive, "image_01"))
    with TemporaryDirectory() as tmp, Store(Path(tmp) / "demo.sqlite") as store:
        events = (ROOT / "examples/validation/synthetic-events.csv").read_text()
        result = synchronize(
            store,
            store.load(synthetic_run(store)),
            mode="M1",
            cycle=1,
            clock=Clock(99, 0, 1, 17, 186, 2900),
            checkpoints=events,
        )
        by_finger = {r["finger"]: r["contact_ms"] for r in result.tables["contacts"]}
        if any(by_finger[r["finger"]] != r["cycle_ms"] for r in result.tables["checkpoints"]):
            raise ValueError("Sample events must agree with the offline cycle.")
    return dict(
        drive=DRIVE,
        camera_to_scan=scans,
        left_to_right=right,
        synthetic_fixture=dict(
            summary=result.summary["checkpoints"], events=result.tables["checkpoints"]
        ),
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--source", required=True, type=Path)
    save("clock.json", run(cli.parse_args().source))
