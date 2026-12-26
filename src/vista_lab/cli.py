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
from .calibration import Calibration, fit_plane
from .db import Store
from .filters import ALGORITHMS, FilterConfig
from .hand.protocol import ZoneConfig
from .model import DetectionConfig
from .research.preset import Preset
from .run import synthetic_run, video_run
from .sources import file_id
from .synthetic import RENDERER, SCENES, Sequence


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="vista-lab", description="Offline vision, motion and simulation experiments"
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
    demo.add_argument(
        "--zone", type=Path, help="Override virtual zone with a local JSON configuration"
    )
    hand = sub.add_parser("hand-demo", help="Run the synthetic vision-to-intent demo")
    hand.add_argument("--mock", action="store_true", required=True, help="Simulate only")
    hand.add_argument("--seed", type=int, default=42)
    hand.add_argument("--zone", type=Path)
    handlog = sub.add_parser("validate-events", help="Replay and verify a complete hand JSONL log")
    handlog.add_argument("file", type=Path)
    handlog.add_argument(
        "--clock", choices=("synthetic", "video_pts", "monotonic"), default="synthetic"
    )
    handlog.add_argument(
        "--calibration", type=Path, help="Trusted calibration for a plane-coordinate log"
    )
    intake = sub.add_parser(
        "hand-import", help="Import read-only HandSim CSVs from a directory or ZIP"
    )
    source = intake.add_mutually_exclusive_group(required=True)
    source.add_argument("--fixture", action="store_true", help="Use the built-in synthetic example")
    source.add_argument("--input", type=Path, help="HandSim root directory or ZIP archive")
    intake.add_argument("--reference", action="store_true", help="Check full v1 reference counts")
    video = sub.add_parser("analyze", help="Analyse a local video, saving numeric tracks only")
    video.add_argument("--video", type=Path, required=True)
    video.add_argument("--labels", type=Path)
    video.add_argument("--calibration", type=Path)
    video.add_argument("--setup-id", help="Confirm the camera and setup are unchanged")
    calibration = sub.add_parser(
        "calibrate", help="Estimate and validate an image-to-plane mapping"
    )
    mode = calibration.add_mutually_exclusive_group(required=True)
    mode.add_argument("--synthetic", action="store_true")
    mode.add_argument("--image", type=Path, help="A photograph of the printed target")
    mode.add_argument("--points", type=Path, help="Known fit and check pairs in JSON")
    mode.add_argument("--print-board", type=Path, help="Write a printable vector target PDF")
    calibration.add_argument("--setup-id")
    calibration.add_argument("--threshold-mm", type=float, default=1.0)
    calibration.add_argument("--out", type=Path)
    repeat = sub.add_parser("repeat", help="Repeat an experiment from an exported config.json")
    repeat.add_argument("--config", type=Path, required=True)
    repeat.add_argument("--video", type=Path)
    repeat.add_argument("--labels", type=Path)
    for cmd in (demo, video):
        settings = cmd.add_mutually_exclusive_group()
        settings.add_argument(
            "--preset", type=Path, help="Use a complete detector and filter preset from tune"
        )
        settings.add_argument(
            "--detector", type=Path, help="JSON object overriding detection thresholds"
        )
    report = sub.add_parser("report", help="Recompute a stored run and export PDF, CSV and HTML")
    report.add_argument("--run-id", default="latest")
    audit = sub.add_parser("audit", help="Check missing values and database integrity for a run")
    audit.add_argument("--run-id", default="latest")
    sub.add_parser("summary", help="Return SQL groups of complete experiments")
    benchmark = sub.add_parser(
        "benchmark", help="Evaluate a paired, frozen set of complete sequences"
    )
    benchmark.add_argument("--config", type=Path, default=Path("configs/benchmark.json"))
    benchmark.add_argument("--split", choices=("development", "test"), default="test")
    benchmark.add_argument("--resume", help="Continue a benchmark by its 32-character ID")
    association = sub.add_parser("association", help="Run the secondary, disjoint crossing test")
    association.add_argument("--config", type=Path, default=Path("configs/benchmark.json"))
    association.add_argument(
        "--extension", type=Path, default=Path("configs/association-check.json")
    )
    association.add_argument("--split", choices=("development", "test"), default="test")
    ui = sub.add_parser("ui", help="Start a local web interface")
    ui.add_argument("--port", type=int, default=8765)
    ui.add_argument("--no-browser", action="store_true")
    from .research.commands import register

    register(sub)
    return p


def _read(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Configuration must be a JSON object")
    return data


def repeat_run(store: Store, args: argparse.Namespace) -> str:
    meta = _read(args.config)
    cfg = meta["config"]
    detector = DetectionConfig.from_snapshot(cfg["detector"])
    if cfg["algorithms"] != ALGORITHMS:
        raise ValueError("Algorithm versions changed. Repeat using the original version.")
    filters = FilterConfig(**cfg["filter"])
    if meta["source"] == "synthetic":
        if cfg["renderer"] != RENDERER:
            raise ValueError("Renderer version mismatch. Use the recorded version.")
        return synthetic_run(
            store,
            Sequence(**cfg["sequence"]),
            detector=detector,
            filters=filters,
            tolerance_ms=cfg["tolerance_ms"],
            group=cfg.get("group"),
            zone=ZoneConfig(**cfg["zone"]) if cfg.get("zone") else None,
            default_zone=False,
        )
    if not args.video or file_id(args.video) != meta["input_id"]:
        raise ValueError("Supply the original --video. Its digest must match the run.")
    if cfg.get("annotation_id") != (file_id(args.labels) if args.labels else None):
        raise ValueError("Supply the original --labels matching the run.")
    mapping = Calibration.restore(cfg["calibration"]) if cfg.get("calibration") else None
    return video_run(
        store,
        args.video,
        detector=detector,
        labels=args.labels,
        filters=filters,
        calibration=mapping,
        setup_id=mapping.setup_id if mapping else None,
    )


def calibrate(args, home: Path) -> int:
    from .board import calibrate_board, print_board, synthetic_board

    if args.print_board:
        print_board(args.print_board)
        print(args.print_board)
        return 0
    if args.synthetic:
        result = calibrate_board(synthetic_board(), "synthetic-board-v1", args.threshold_mm)
    elif args.points:
        pairs = _read(args.points)
        result = fit_plane(
            pairs["fit"],
            pairs["checks"],
            pairs["width"],
            pairs["height"],
            args.setup_id or pairs.get("setup_id"),
            args.threshold_mm,
        )
    else:
        if not args.setup_id:
            raise ValueError("Identify this installation using --setup-id")
        result = calibrate_board(cv2.imread(str(args.image)), args.setup_id, args.threshold_mm)
    path = args.out or home / "calibration" / (result.calibration_id + ".json")
    result.save(path)
    print(path)
    print(
        f"{len(result.fit)} controls, {len(result.checks)} independent checks, "
        f"RMSE {result.check_rmse_mm:.4f} mm, maximum {result.max_error_mm:.4f} mm"
    )
    return 0


def execute(args: argparse.Namespace) -> int:
    cv2.setNumThreads(1)
    home = args.home.expanduser()
    db = home / "vista.sqlite3"
    from .research import commands

    if args.task in commands.MODES:
        return commands.execute(args, home)
    if args.task == "validate-events":
        from .hand.validation import validate_file

        calibration = Calibration.load(args.calibration) if args.calibration else None
        print(
            json.dumps(
                validate_file(args.file, clock=args.clock, calibration=calibration), indent=2
            )
        )
        return 0
    if args.task == "association":
        from uuid import uuid4

        from .association import challenge
        from .study import association_pdf

        base, extension = _read(args.config), _read(args.extension)
        out = home / "association" / uuid4().hex
        frame = challenge(base, extension, args.split)
        out.mkdir(parents=True, exist_ok=False)
        frame.to_csv(out / "association.csv", index=False, lineterminator="\n")
        (out / "protocol.json").write_text(
            json.dumps(
                {
                    "base": base,
                    "extension": extension,
                    "split": args.split,
                    "app_version": __version__,
                    "renderer": RENDERER,
                },
                indent=2,
                allow_nan=False,
            )
            + "\n",
            encoding="utf-8",
        )
        association_pdf(frame, extension, base, out / "association.pdf", args.split)
        print(out)
        return 0
    if args.task == "calibrate":
        return calibrate(args, home)
    if args.task == "ui":
        from .server import serve

        serve(db, args.port, not args.no_browser)
        return 0
    with Store(db) as store:
        if args.task == "hand-import":
            from .hand.files import read_pair
            from .hand.importer import import_pair

            print(
                json.dumps(
                    import_pair(store, read_pair(args.input), reference=args.reference), indent=2
                )
            )
            return 0
        if args.task == "benchmark":
            from .benchmark import benchmark

            print(
                benchmark(store, _read(args.config), home / "benchmarks", args.split, args.resume)
            )
            return 0
        if args.task == "summary":
            print(json.dumps(store.group_metrics(), indent=2))
            return 0
        if args.task == "audit":
            result = store.audit(args.run_id)
            print(json.dumps(result, indent=2))
            return 0 if result["consistent"] else 1
        if args.task == "hand-demo":
            rid = synthetic_run(
                store,
                Sequence(seed=args.seed),
                zone=ZoneConfig(**_read(args.zone)) if args.zone else None,
            )
        elif args.task in ("demo", "analyze"):
            profile = (
                Preset.read(args.preset)
                if args.preset
                else Preset(commands.detector(args.detector))
            )
            if args.task == "demo":
                spec = Sequence(args.scene, args.seed, args.frames, args.fps)
                rid = synthetic_run(
                    store,
                    spec,
                    detector=profile.detector,
                    filters=profile.filters,
                    zone=ZoneConfig(**_read(args.zone)) if args.zone else None,
                )
            else:
                mapping = Calibration.load(args.calibration) if args.calibration else None
                rid = video_run(
                    store,
                    args.video,
                    labels=args.labels,
                    detector=profile.detector,
                    filters=profile.filters,
                    calibration=mapping,
                    setup_id=args.setup_id,
                )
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
    if exp.meta["config"].get("zone"):
        from .hand.validation import validate_file

        events = directory / "hand-events.jsonl"
        print(events)
        print(json.dumps(validate_file(events), indent=2))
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
