"""Offline study entry points, identical to the interactive analysis paths."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from ..annotations import read_labels
from ..db import Store, encode
from ..model import DetectionConfig
from ..run import video_run
from .core import MODES, Study
from .review import demo_clip, evaluate


def register(sub):
    review = sub.add_parser("review", help="Evaluate a labelled video or a practice recording")
    choice = review.add_mutually_exclusive_group(required=True)
    choice.add_argument("--video", type=Path)
    choice.add_argument("--example", action="store_true")
    review.add_argument("--labels", type=Path)
    review.add_argument("--detector", type=Path)
    review.add_argument("--threshold", type=float, default=5.0)


def detector(path: Path | None):
    return (
        DetectionConfig(**json.loads(path.read_text(encoding="utf-8")))
        if path
        else DetectionConfig()
    )


def compute(args: argparse.Namespace, store: Store) -> Study:
    if args.task == "review":
        if args.video and not args.labels:
            raise ValueError(
                "A video review needs --labels. Use Research modes to mark the centres."
            )
        with TemporaryDirectory(dir=store.path.parent) as folder:
            path = args.video or Path(folder) / "fixture.avi"
            refs = demo_clip(path) if args.example else {}
            exp = store.load(video_run(store, path, detector=detector(args.detector)))
        if args.labels:
            refs = read_labels(args.labels, exp.meta["width"], exp.meta["height"])
        return evaluate(
            exp,
            refs,
            args.threshold,
            source="Synthetic practice video" if args.example else "Local video",
        )
    raise ValueError("Unknown research mode")


def execute(args, home):
    with Store(home / "vista.sqlite3") as store:
        study = compute(args, store)
    directory = study.save(home)
    print(MODES[study.mode])
    print(encode(study.summary))
    print(directory)
    return 0
