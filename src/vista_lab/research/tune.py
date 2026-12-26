"""Exhaustive, auditable parameter selection with a separate, sealed comparison."""

from __future__ import annotations

import hashlib
import math
from dataclasses import asdict, dataclass
from itertools import product
from statistics import fmean

from ..detect import Detector
from ..filters import Estimators, FilterConfig
from ..model import DetectionConfig
from ..scoring import error_px
from .core import Study, number
from .preset import Preset
from .tune_inputs import Recording, detector_grid, fixtures, hue_from_centres
from .tune_report import tune_pdf

TAUS = (90.0, 35.0, 12.0)
MEASUREMENT = (1.8, 0.8, 3.2)
ACCELERATION = (400.0, 120.0, 1200.0)
NOISE = tuple(product(MEASUREMENT, ACCELERATION))


@dataclass(frozen=True)
class Search:
    seed: int = 4100
    miss_px: float = 25.0
    kalman_weight: float = 0.75

    def __post_init__(self):
        number(self.seed, 0, 2**32 - 500, "Seed", integer=True)
        number(self.miss_px, 1, 10000, "Error cap")
        number(self.kalman_weight, 0, 1, "Kalman weight")


@dataclass
class Observations:
    series: dict
    refs: dict
    visible: int
    frame_count: int
    digest: str


def observe(movie: Recording, profiles: dict) -> Observations:
    """Decode each frame once per pass. Labels are kept out of every detector call."""
    detectors = {key: Detector(cfg) for key, cfg in profiles.items()}
    series = {key: [] for key in profiles}
    refs = {}
    digest = hashlib.sha256()
    count = 0
    for frame, stamp, r in movie.frames():
        if movie.video is not None:
            digest.update(memoryview(frame))
        count += 1
        for key, d in detectors.items():
            series[key].append(d.update(frame, stamp))
        if r is not None:
            refs[stamp.index] = r
    visible = sum(r.visible for r in refs.values())
    if visible < 5:
        raise ValueError("Mark at least five visible frames in each recording.")
    return Observations(
        series,
        refs,
        visible,
        count,
        movie.identity() if movie.video is None else digest.hexdigest(),
    )


def filtered(seq, refs, cfg, filters):
    """Estimate locations on the full timeline and measure only selected visible frames."""
    estimators = Estimators(cfg.coast_ms, filters)
    ema, kalman = [], []
    for i, obs in enumerate(seq):
        estimates = estimators.update(obs)
        ref = refs.get(i)
        if ref and ref.visible:
            ema.append(error_px(estimates["ema"], ref))
            kalman.append(error_px(estimates["kalman"], ref))
    return ema, kalman


def error_summary(errors, cap):
    valid = [x for x in errors if x is not None]
    return dict(
        capped=fmean(min(cap, x) if x is not None else cap for x in errors),
        rmse=math.sqrt(fmean(x * x for x in valid)) if valid else None,
        coverage=len(valid) / len(errors),
    )


def detection_counts(seq, data, cap):
    hits = sum(seq[i].detection is not None for i, r in data.refs.items() if r.visible)
    extras = sum(seq[i].detection is not None for i, r in data.refs.items() if not r.visible)
    errors = []
    for i, r in data.refs.items():
        if not r.visible:
            continue
        d = seq[i].detection
        errors.append(min(cap, math.hypot(d.x - r.x, d.y - r.y)) if d else cap)
    return dict(
        visible=data.visible,
        hidden=len(data.refs) - data.visible,
        missed=data.visible - hits,
        extra=extras,
        raw_capped_px=fmean(errors),
    )


def cost(counts, ema, kal, search):
    weight = search.kalman_weight
    errors = weight * kal["capped"] + (1 - weight) * ema["capped"]
    penalty = 0.2 * counts["raw_capped_px"] + 0.25 * search.miss_px * counts["extra"] / max(
        1, counts["hidden"]
    )
    return 0.8 * errors + penalty


def development_grid(data, profiles, search):
    """Cross independent EMA and Kalman settings without repeating detector work.

    The observation stream and the reset criterion are shared. EMA has no Kalman
    inputs, so its three traces can be paired with all nine noise combinations.
    """
    candidates = {}
    for key, cfg in profiles.items():
        seq = data.series[key]
        counts = detection_counts(seq, data, search.miss_px)
        ema_cache = {}
        kalman_cache = {}
        for i, (sd, acc) in enumerate(NOISE):
            tau = TAUS[i % len(TAUS)]
            ema, kal = filtered(seq, data.refs, cfg, FilterConfig(tau, sd, acc))
            if tau not in ema_cache:
                ema_cache[tau] = error_summary(ema, search.miss_px)
            kalman_cache[(sd, acc)] = error_summary(kal, search.miss_px)
        for tau, (sd, acc) in product(TAUS, NOISE):
            e, k = ema_cache[tau], kalman_cache[(sd, acc)]
            candidates[key, tau, sd, acc] = dict(
                loss_px=cost(counts, e, k, search),
                raw_capped_px=counts["raw_capped_px"],
                raw_coverage=1 - counts["missed"] / data.visible,
                ema_capped_px=e["capped"],
                kalman_capped_px=k["capped"],
                extra=counts["extra"],
            )
    return candidates


def select_preset(development, search):
    """This function deliberately accepts no held-out arguments."""
    hue = hue_from_centres(development)
    profiles = detector_grid(hue, DetectionConfig())
    folds = []
    hashes = set()
    for movie in development:
        observations = observe(movie, profiles)
        if observations.digest in hashes:
            raise ValueError("Duplicate development recording.")
        hashes.add(observations.digest)
        folds.append(development_grid(observations, profiles, search))
    ranking = []
    for index, opt in enumerate(folds[0]):
        name, tau, sd, acc = opt
        means = {k: fmean(fold[opt][k] for fold in folds) for k in folds[0][opt]}
        ranking.append(
            dict(
                candidate=index + 1,
                profile=name,
                ema_tau_ms=tau,
                measurement_sd_px=sd,
                acceleration_sd_px_s2=acc,
                **means,
            )
        )
    # Stable ordering makes the fully default preset the winner of an exact tie.
    ranking.sort(key=lambda r: (r["loss_px"], r["candidate"]))
    for rank, r in enumerate(ranking, 1):
        r["rank"] = rank
    best = ranking[0]
    if not best["raw_coverage"]:
        raise ValueError(
            "No candidate detected the labelled targets. Check the colour contrast and scale."
        )
    winner = Preset(
        profiles[best["profile"]],
        FilterConfig(best["ema_tau_ms"], best["measurement_sd_px"], best["acceleration_sd_px_s2"]),
    )
    return winner, ranking, profiles, hue, hashes


def compare(held, winner, search, hashes):
    """Evaluate exactly two presets after selection. Include misses at the declared cost."""
    result = []
    errors = []
    seen = set(hashes)
    for j, movie in enumerate(held, 1):
        instances = {"default": Preset(), "selected": winner}
        data = observe(movie, {k: x.detector for k, x in instances.items()})
        if data.digest in seen:
            raise ValueError(
                "The same decoded sequence cannot be used twice. Choose independent videos."
            )
        seen.add(data.digest)
        entry = dict(
            clip=j,
            scene=movie.name,
            frames=data.frame_count,
            visible=data.visible,
            hidden=len(data.refs) - data.visible,
        )
        vectors = {}
        for key, preset in instances.items():
            seq = data.series[key]
            counts = detection_counts(seq, data, search.miss_px)
            ema, kal = filtered(seq, data.refs, preset.detector, preset.filters)
            vectors[key] = kal
            e, k = error_summary(ema, search.miss_px), error_summary(kal, search.miss_px)
            entry.update(
                {
                    key + "_" + field: v
                    for field, v in dict(
                        loss_px=cost(counts, e, k, search),
                        raw_coverage=1 - counts["missed"] / counts["visible"],
                        raw_capped_px=counts["raw_capped_px"],
                        hidden_detections=counts["extra"],
                        kalman_coverage=k["coverage"],
                        kalman_rmse_px=k["rmse"],
                        ema_rmse_px=e["rmse"],
                        kalman_capped_px=k["capped"],
                        ema_capped_px=e["capped"],
                    ).items()
                }
            )
        entry["change_px"] = entry["selected_loss_px"] - entry["default_loss_px"]
        indices = [i for i, r in data.refs.items() if r.visible]
        for q, i in enumerate(indices):
            errors.append(
                dict(
                    clip=j,
                    frame_index=i,
                    default_kalman_px=vectors["default"][q],
                    selected_kalman_px=vectors["selected"][q],
                )
            )
        result.append(entry)
    return result, errors


def run_search(
    search: Search | None = None,
    *,
    development: list[Recording] | None = None,
    held: list[Recording] | None = None,
):
    search = search or Search()
    if (development is None) != (held is None):
        raise ValueError("Provide both development and held-out recordings.")
    synthetic = development is None
    if synthetic:
        development = fixtures(search.seed, held=False)
        held = fixtures(search.seed, held=True)
    if not development or not held:
        raise ValueError("Both recording sets must be nonempty.")
    ids = [m.identity() for m in (*development, *held)]
    if len(ids) != len(set(ids)):
        raise ValueError("Use independent videos. Duplicate source content was detected.")
    winner, ranking, profiles, hue, signatures = select_preset(development, search)
    # No test labels, pixels or scores enter selection. The winner is frozen here.
    test, errors = compare(held, winner, search, signatures)
    baseline = next(r for r in ranking if r["candidate"] == 1)
    old, new = (fmean(r[key + "_loss_px"] for r in test) for key in ("default", "selected"))
    summary = dict(
        dev_count=len(development),
        held_count=len(held),
        candidates=len(ranking),
        profile_count=len(profiles),
        winner=ranking[0],
        baseline=baseline,
        default_loss_px=old,
        selected_loss_px=new,
        change_px=new - old,
        relative_gain=(old - new) / old if old else None,
        improved=sum(r["change_px"] < -1e-9 for r in test),
        worse=sum(r["change_px"] > 1e-9 for r in test),
        default_coverage=fmean(r["default_raw_coverage"] for r in test),
        selected_coverage=fmean(r["selected_raw_coverage"] for r in test),
    )
    config = dict(
        source="Synthetic" if synthetic else "Local video",
        **asdict(search),
        estimator_grid=dict(
            ema_tau_ms=list(TAUS),
            measurement_sd_px=list(MEASUREMENT),
            acceleration_sd_px_s2=list(ACCELERATION),
        ),
        development=[v.describe() for v in development],
        held=[v.describe() for v in held],
        hue=hue,
        selection="mean development loss, then candidate order",
        preset=winner.to_dict(),
    )
    settings = [dict(profile=name, **asdict(cfg)) for name, cfg in profiles.items()]
    return Study(
        "tune",
        config,
        summary,
        dict(ranking=ranking, profiles=settings, heldout=test, errors=errors),
        tune_pdf,
        dict(heldout=test, ranking=ranking, profiles=settings),
        dict(
            preset=winner.to_dict(),
            detector=asdict(winner.detector),
            filters=asdict(winner.filters),
        ),
    )
