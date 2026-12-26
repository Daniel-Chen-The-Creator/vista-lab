"""Compare independent numerical exports with the published evidence without editing either."""

import argparse
import json
import os
from pathlib import Path

import pandas as pd

from vista_lab.hand.validation import validate_file

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
TIMERS = {"median_ms", "p95_ms", "processing_ms", "filter_ms", "detection_ms"}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def select(folder: Path, member: str, predicate):
    for path in sorted(
        folder.glob("*/" + member), key=lambda p: p.stat().st_mtime_ns, reverse=True
    ):
        if predicate(read(path)):
            return path.parent
    raise ValueError(
        f"No matching {member} in {folder}. See docs/reproduction.md for the commands."
    )


def scientific_rows(path: Path):
    df = pd.read_csv(path)
    if "metric" in df:
        df = df[~df.metric.isin(TIMERS)].reset_index(drop=True)
    return df.drop(columns=[c for c in df if c in TIMERS or c == "run_id"])


def compare(published: Path, new: Path):
    original, repeat = map(scientific_rows, (published, new))
    try:
        pd.testing.assert_frame_equal(
            original, repeat, check_dtype=False, check_exact=False, atol=1e-8, rtol=1e-10
        )
    except AssertionError as exc:
        raise ValueError(f"Mismatch in {new} against {published}\n{exc}") from exc
    print(f"{new.name:<25} {len(repeat):>5} rows verified")


def check(home: Path):
    cfg = read(EXAMPLES / "benchmark/protocol.json")
    ext = read(ROOT / "configs/association-check.json")
    snapshot = read(EXAMPLES / "demo/config.json")
    primary = select(
        home / "benchmarks",
        "manifest.json",
        lambda d: d.get("config") == cfg and d.get("split") == "test" and d.get("complete"),
    )
    demo = select(
        home / "runs",
        "config.json",
        lambda d: d.get("config") == snapshot["config"] and d.get("status") == "complete",
    )
    followup = select(
        home / "association",
        "protocol.json",
        lambda d: d.get("base") == cfg and d.get("extension") == ext and d.get("split") == "test",
    )
    print("Demo", demo.name)
    for name in ["tracks.csv", "metrics.csv", "predictions.csv", "recovery.csv"]:
        compare(EXAMPLES / "demo" / name, demo / name)
    tested = validate_file(demo / "hand-events.jsonl")
    published = validate_file(EXAMPLES / "hand-events.jsonl")
    for record in (tested, published):
        del record["run_id"]
    if tested != published:
        raise ValueError("Intent count, support or frame mismatch")
    print(f"Intent frames             {tested['intent_frames']}")
    print("Primary", primary.name)
    for name in ["sequences.csv", "by-scene.csv", "paired-sequences.csv", "paired-summary.csv"]:
        compare(EXAMPLES / "benchmark" / name, primary / name)
    print("Follow-up", followup.name)
    compare(EXAMPLES / "association.csv", followup / "association.csv")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--home", type=Path, default=Path(os.environ.get("VISTA_HOME", "results")))
    try:
        check(cli.parse_args().home.expanduser())
    except (ValueError, OSError, KeyError) as exc:
        cli.exit(1, f"Verification failed. {exc}\n")
