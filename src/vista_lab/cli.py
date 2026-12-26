"""Command-line entry points. Devices and servers are never started implicitly."""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import webbrowser
from pathlib import Path

import cv2

from . import __version__
from .db import Store
from .model import DetectionConfig
from .run import synthetic_run, video_run
from .sources import file_id
from .synthetic import RENDERER, SCENES, Sequence


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="vista-lab", description="Offline single-target vision experiments"
    )
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument(
        "--home",
        type=Path,
        default=Path(os.environ.get("VISTA_HOME", "results")),
        help="Experiment directory (default: results or VISTA_HOME)",
    )
    sub = p.add_subparsers(dest="task", required=True)
    demo = sub.add_parser("demo", help="Record a synthetic sequence and export it")
    demo.add_argument("--seed", type=int, default=42)
    demo.add_argument("--scene", choices=SCENES, default="demo")
    demo.add_argument("--frames", type=int, default=210)
    demo.add_argument("--fps", type=float, default=30)
    demo.add_argument("--headless", action="store_true", help="Do not open the offline replay")
    video = sub.add_parser("analyze", help="Analyse a local video, saving numeric tracks only")
    video.add_argument("--video", type=Path, required=True)
    video.add_argument("--labels", type=Path)
    repeat = sub.add_parser("repeat", help="Repeat an experiment from an exported config.json")
    repeat.add_argument("--config", type=Path, required=True)
    repeat.add_argument("--video", type=Path)
    repeat.add_argument("--labels", type=Path)
    for cmd in (demo, video):
        cmd.add_argument(
            "--detector", type=Path, help="JSON object overriding detection thresholds"
        )
    report = sub.add_parser("report", help="Recompute a stored run and export PDF, CSV and HTML")
    report.add_argument("--run-id", default="latest")
    audit = sub.add_parser("audit", help="Check missing values and database integrity for a run")
    audit.add_argument("--run-id", default="latest")
    sub.add_parser("summary", help="Return SQL groups of complete experiments")
    ui = sub.add_parser("ui", help="Start a local web interface")
    ui.add_argument("--port", type=int, default=8765)
    ui.add_argument("--no-browser", action="store_true")
    return p


def _read(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Configuration must be a JSON object")
    return data


def repeat_run(store: Store, args: argparse.Namespace) -> str:
    meta = _read(args.config)
    cfg = meta["config"]
    detector = DetectionConfig(**cfg["detector"])
    if meta["source"] == "synthetic":
        if cfg["renderer"] != RENDERER:
            raise ValueError("Renderer version mismatch. Use the recorded version.")
        return synthetic_run(
            store,
            Sequence(**cfg["sequence"]),
            detector=detector,
            tolerance_ms=cfg["tolerance_ms"],
            group=cfg.get("group"),
        )
    if not args.video or file_id(args.video) != meta["input_id"]:
        raise ValueError("Supply the original --video. Its digest must match the run.")
    if cfg.get("annotation_id") != (file_id(args.labels) if args.labels else None):
        raise ValueError("Supply the original --labels matching the run.")
    return video_run(store, args.video, detector=detector, labels=args.labels)


def execute(args: argparse.Namespace) -> int:
    cv2.setNumThreads(1)
    home = args.home.expanduser()
    db = home / "vista.sqlite3"
    if args.task == "ui":
        from .server import serve

        serve(db, args.port, not args.no_browser)
        return 0
    with Store(db) as store:
        if args.task == "summary":
            print(json.dumps(store.group_metrics(), indent=2))
            return 0
        if args.task == "audit":
            result = store.audit(args.run_id)
            print(json.dumps(result, indent=2))
            return 0 if result["consistent"] else 1
        if args.task in ("demo", "analyze"):
            detector = (
                DetectionConfig(**_read(args.detector)) if args.detector else DetectionConfig()
            )
            if args.task == "demo":
                spec = Sequence(args.scene, args.seed, args.frames, args.fps)
                rid = synthetic_run(store, spec, detector=detector)
            else:
                rid = video_run(store, args.video, labels=args.labels, detector=detector)
        elif args.task == "repeat":
            rid = repeat_run(store, args)
        else:
            rid = store.info(args.run_id)["run_id"]
            store.rescore(rid)
        exp = store.load(rid)
        from .exports import export

        directory = export(exp, home / "runs" / rid)
    print("run_id", rid)
    for f in ("replay.html", "report.pdf", "tracks.csv", "metrics.csv", "config.json"):
        print(directory / f)
    if args.task == "demo" and not args.headless:
        webbrowser.open((directory / "replay.html").resolve().as_uri())
    return 0


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        return execute(args)
    except (ValueError, OSError, KeyError, TypeError, sqlite3.Error, cv2.error) as exc:
        print(f"VISTA Lab: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("Stopped. Previously committed frames remain available.", file=sys.stderr)
        return 130
