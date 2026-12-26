"""Run, checkpoint and recompute paired experiments without treating frames as replicates."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from uuid import uuid4

import pandas as pd

from . import __version__
from .db import Store, encode, environment
from .filters import ALGORITHMS, FilterConfig
from .model import HORIZONS, DetectionConfig
from .run import synthetic_run
from .scoring import score
from .synthetic import RENDERER, TEST_SCENES, Sequence

LABELS = {
    "constant": "Constant",
    "turn": "Abrupt turn",
    "brightness": "Brightness",
    "short_occlusion": "Short gap",
    "long_occlusion": "Long gap",
    "distractor": "Distractor",
    "stationary": "Stationary",
}


def validate(cfg: dict):
    for key in ("development_seeds", "test_seeds"):
        seeds = cfg[key]
        if not seeds or any(type(seed) is not int or not 0 <= seed < 2**32 for seed in seeds):
            raise ValueError(f"Expected a nonempty list of unsigned integer {key}")
        if len(set(seeds)) != len(seeds):
            raise ValueError("Each seed must identify exactly one sequence per scene")
    if set(cfg["development_seeds"]) & set(cfg["test_seeds"]):
        raise ValueError("Development and test seeds must be disjoint")
    scenes = cfg["scenes"]
    if not scenes or not set(scenes) <= set(TEST_SCENES) or len(set(scenes)) != len(scenes):
        raise ValueError("Each scene must be known and appear exactly once")
    if cfg["horizons_ms"] != list(HORIZONS):
        raise ValueError(f"Required horizons are {HORIZONS} ms")
    if not math.isfinite(cfg["tolerance_ms"]) or not 0 <= cfg["tolerance_ms"] < min(HORIZONS):
        raise ValueError("Invalid time matching tolerance")
    DetectionConfig.from_snapshot(cfg["detector"])
    FilterConfig(**cfg["filter"])
    Sequence(**sequence_settings(cfg))


def sequence_settings(cfg: dict) -> dict:
    return {key: cfg[key] for key in ("frames", "fps", "width", "height", "radius")}


def _checkpoint(directory: Path, manifest: dict):
    temp = directory / "manifest.new"
    temp.write_text(json.dumps(manifest, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    temp.replace(directory / "manifest.json")


def _identity(cfg: dict, split: str) -> str:
    details = {
        "config": cfg,
        "split": split,
        "renderer": RENDERER,
        "algorithm_versions": ALGORITHMS,
        "app": __version__,
    }
    return hashlib.sha256(encode(details).encode()).hexdigest()


def evaluate(
    store: Store, cfg: dict, root: Path, split: str = "test", resume: str | None = None
) -> tuple[Path, dict]:
    validate(cfg)
    if split not in ("development", "test"):
        raise ValueError("Unknown split")
    spec_hash = _identity(cfg, split)
    if resume:
        if len(resume) != 32 or not all(c in "0123456789abcdef" for c in resume):
            raise ValueError("Supply the 32-character benchmark identifier")
        directory = root / resume
        manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
        if (
            manifest["spec_hash"] != spec_hash
            or manifest["id"] != resume
            or manifest["config"] != cfg
            or manifest["split"] != split
            or manifest["algorithms"] != ALGORITHMS
            or manifest["renderer"] != RENDERER
        ):
            raise ValueError("The checkpoint belongs to a different protocol or split")
    else:
        identity = uuid4().hex
        directory = root / identity
        directory.mkdir(parents=True, exist_ok=False)
        manifest = {
            "id": identity,
            "spec_hash": spec_hash,
            "split": split,
            "config": cfg,
            "environment": environment(),
            "app_version": __version__,
            "renderer": RENDERER,
            "algorithms": ALGORITHMS,
            "runs": [],
            "complete": False,
        }
        _checkpoint(directory, manifest)
    print(f"Benchmark {manifest['id']} ({split})", flush=True)
    group = {"batch": manifest["id"], "split": split, "spec_hash": spec_hash}
    detector = DetectionConfig.from_snapshot(cfg["detector"])
    filters = FilterConfig(**cfg["filter"])
    cases = [(scene, seed) for scene in cfg["scenes"] for seed in cfg[split + "_seeds"]]
    if len(manifest["runs"]) > len(cases):
        raise ValueError("Checkpoint has more runs than the protocol")
    for i, (scene, seed) in enumerate(cases):
        seq = Sequence(scene=scene, seed=seed, **sequence_settings(cfg))
        if i < len(manifest["runs"]):
            entry = manifest["runs"][i]
            rid = entry["run_id"]
            info = store.info(rid)
            if (
                info["config"]["group"] != group
                or info["status"] != "complete"
                or (entry["scene"], entry["seed"]) != (scene, seed)
                or (info["scene"], info["seed"]) != (scene, seed)
            ):
                raise ValueError("Stored checkpoint does not match the database")
        else:
            rid = synthetic_run(
                store,
                seq,
                detector=detector,
                filters=filters,
                group=group,
                tolerance_ms=cfg["tolerance_ms"],
            )
            manifest["runs"].append({"run_id": rid, "scene": scene, "seed": seed})
            _checkpoint(directory, manifest)
        if not store.audit(rid)["consistent"]:
            raise ValueError(f"Run {rid} failed data integrity checks")
        print(f"{i + 1:>2}/{len(cases)}  {scene:18} seed={seed}  {rid[:8]}", flush=True)
    return directory, manifest


def recompute(store: Store, manifest: dict) -> pd.DataFrame:
    rows = []
    for item in manifest["runs"]:
        experiment = store.load(item["run_id"])
        if experiment.meta["status"] != "complete":
            raise ValueError("An incomplete sequence cannot be a benchmark replicate")
        scores = score(experiment.samples, item["scene"], manifest["config"]["tolerance_ms"])
        if scores != experiment.metrics:
            raise ValueError(f"Persisted metrics differ on {item['run_id']}")
        for a, metrics in scores.items():
            row = {**item, "algorithm": a}
            for name, metric in metrics.items():
                row[name] = metric.value
                row[name + "_n"] = metric.n
            rows.append(row)
    return pd.DataFrame(rows)


def aggregate(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Sequence means, within-sequence differences and their sample dispersion."""
    ids = ["scene", "seed", "run_id"]
    if (
        df.duplicated(ids + ["algorithm"]).any()
        or df.duplicated(["scene", "seed", "algorithm"]).any()
    ):
        raise ValueError("Duplicate algorithm or independent sequence")
    if (
        df.empty
        or not df.groupby(ids)["algorithm"].apply(lambda v: set(v) == set(ALGORITHMS)).all()
    ):
        raise ValueError("Every sequence must have all three algorithms")
    measure = [k for k in df if k not in [*ids, "algorithm"] and not k.endswith("_n")]
    organised = df.set_index([*ids, "algorithm"])
    summaries = []
    for (scene, algorithm), group in df.groupby(["scene", "algorithm"], sort=False):
        for k in measure:
            valid = group[k].dropna().astype(float)
            denom = group[k + "_n"]
            if denom.notna().any():
                summaries.append(
                    dict(
                        scene=scene,
                        algorithm=algorithm,
                        metric=k,
                        sequences=len(group),
                        valid_sequences=len(valid),
                        support=int(denom.sum()),
                        mean=valid.mean(),
                        sd=valid.std(ddof=1),
                    )
                )
    baseline = organised.xs("raw", level="algorithm")
    comparisons = []
    for name in ALGORITHMS:
        sample = organised.xs(name, level="algorithm")
        if name != "raw":
            for metric in (
                "common_rmse_px",
                "coverage",
                "jitter_px",
                "turn_delay_ms",
                "turn_peak_error_px",
            ):
                if metric in sample:
                    diff = sample[metric] - baseline[metric]
                    comparisons.append(
                        diff.astype(float)
                        .rename("delta")
                        .reset_index()
                        .assign(algorithm=name, baseline="raw", metric=metric)
                    )
        for h in HORIZONS:
            key = f"cv_{h}_rmse_px"
            if key in sample:
                diff = sample[key] - sample[f"hold_{h}_rmse_px"]
                comparisons.append(
                    diff.astype(float)
                    .rename("delta")
                    .reset_index()
                    .assign(algorithm=name, baseline="own_hold", metric=key)
                )
    contrasts = pd.concat(comparisons, ignore_index=True).dropna(subset=["delta"])
    pairs = (
        contrasts.groupby(["scene", "algorithm", "baseline", "metric"], sort=False)["delta"]
        .agg(pairs="size", mean_delta="mean", sd_delta="std", minimum="min", maximum="max")
        .reset_index()
    )
    return pd.DataFrame(summaries), contrasts, pairs


def benchmark(
    store: Store,
    cfg: dict,
    root: Path,
    split: str = "test",
    resume: str | None = None,
    *,
    publication: bool = True,
) -> Path:
    folder, manifest = evaluate(store, cfg, root, split, resume)
    df = recompute(store, manifest)
    summary, contrasts, pairs = aggregate(df)
    for name, table in (
        ("sequences", df),
        ("by-scene", summary),
        ("paired-sequences", contrasts),
        ("paired-summary", pairs),
    ):
        table.to_csv(folder / (name + ".csv"), index=False, na_rep="", lineterminator="\n")
    (folder / "protocol.json").write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    if publication:
        from .study import publish

        publish(store, manifest, df, summary, pairs, folder)
    manifest["complete"] = True
    _checkpoint(folder, manifest)
    return folder
