import json
from pathlib import Path

import pandas as pd
import pytest
from pypdf import PdfReader

from vista_lab import benchmark as bench
from vista_lab.association import challenge
from vista_lab.db import Store
from vista_lab.model import DetectionConfig
from vista_lab.study import association_pdf

ROOT = Path(__file__).resolve().parents[1]


def config():
    return json.loads((ROOT / "configs/benchmark.json").read_text())


@pytest.mark.parametrize(
    "override",
    [
        {"development_seeds": [101]},
        {"development_seeds": [False]},
        {"test_seeds": []},
        {"test_seeds": [3, 3]},
        {"scenes": ["demo"]},
        {"scenes": ["turn", "turn"]},
        {"tolerance_ms": float("nan")},
        {"tolerance_ms": 100},
        {"horizons_ms": [100]},
    ],
)
def test_bad_protocol(override):
    with pytest.raises(ValueError):
        bench.validate({**config(), **override})


def test_paired_sampling_checkpoint_and_report(tmp_path, monkeypatch):
    cfg = {**config(), "scenes": ["stationary", "turn"], "test_seeds": [101, 211], "frames": 51}
    original = bench.synthetic_run

    def interrupt(*args, **kwargs):
        if args[1].seed == 211:
            raise KeyboardInterrupt
        return original(*args, **kwargs)

    root = tmp_path / "tests"
    with Store(tmp_path / "runs.sqlite") as db:
        with monkeypatch.context() as m:
            m.setattr(bench, "synthetic_run", interrupt)
            with pytest.raises(KeyboardInterrupt):
                bench.benchmark(db, cfg, root)
        (path,) = root.iterdir()
        saved = json.loads((path / "manifest.json").read_text())
        assert not saved["complete"] and len(saved["runs"]) == 1
        with pytest.raises(ValueError, match="different protocol"):
            bench.benchmark(db, cfg, root, "development", path.name)
        with pytest.raises(ValueError, match="identifier"):
            bench.benchmark(db, cfg, root, resume="../invalid")
        assert bench.benchmark(db, cfg, root, resume=path.name) == path
        manifest = json.loads((path / "manifest.json").read_text())
        assert manifest["complete"] and manifest["runs"][0] == saved["runs"][0]
        assert len(db.runs()) == 4
        df = pd.read_csv(path / "sequences.csv")
        assert len(df) == 12
        summary = pd.read_csv(path / "by-scene.csv")
        pairs = pd.read_csv(path / "paired-summary.csv")
        turn = df[df.scene == "turn"].pivot(
            index="seed", columns="algorithm", values="common_rmse_px"
        )
        paired = turn.kalman - turn.raw
        row = pairs.query(
            "scene=='turn' and algorithm=='kalman' and metric=='common_rmse_px'"
        ).iloc[0]
        assert row.mean_delta == pytest.approx(paired.mean())
        assert row.sd_delta == pytest.approx(paired.std(ddof=1))
        assert row.pairs == 2
        metric = summary.query(
            "scene=='turn' and algorithm=='kalman' and metric=='common_rmse_px'"
        ).iloc[0]
        assert metric.support == sum(
            df.query("scene=='turn' and algorithm=='kalman'").common_rmse_px_n
        )
        pages = PdfReader(path / "benchmark.pdf").pages
        assert len(pages) == 9
        assert f"{metric['mean']:.2f}" in pages[2].extract_text()
        with pytest.raises(ValueError, match="Duplicate"):
            bench.aggregate(pd.concat([df, df]))
        with pytest.raises(ValueError, match="all three"):
            bench.aggregate(df.iloc[1:])
        with db.db:
            db.db.execute("UPDATE metrics SET value=-10 WHERE name='rmse_px'")
        with pytest.raises(ValueError, match="Persisted metrics differ"):
            bench.recompute(db, manifest)


def test_empty_observations_keep_supported_metrics(tmp_path):
    cfg = config()
    cfg.update(test_seeds=[101], scenes=["constant"], frames=30)
    cfg["detector"]["min_area_px2"] = 1e7
    with Store(tmp_path / "db") as db:
        path = bench.benchmark(db, cfg, tmp_path / "all-missing")
        table = pd.read_csv(path / "sequences.csv")
        assert table.coverage.sum() == 0 and table.common_rmse_px.isna().all()
        assert table.cv_250_rmse_px_n.sum() == 0
        assert "N/A" in PdfReader(path / "benchmark.pdf").pages[2].extract_text()


def test_distinct_crossing_sequences_and_old_snapshot(tmp_path):
    cfg = config()
    assert DetectionConfig.from_snapshot(cfg["detector"]).association == "instant"
    assert DetectionConfig().association == "trend"
    extension = json.loads((ROOT / "configs/association-check.json").read_text())
    with pytest.raises(ValueError, match="disjoint"):
        challenge(cfg, {**extension, "test_seeds": [101]})
    with pytest.raises(ValueError, match="terminal"):
        challenge(cfg, {**extension, "trailing_frames": 0})
    extension["test_seeds"] = [601, 691]
    table = challenge(cfg, extension)
    assert list(table.instant_terminal_failure) == [0, 1]
    assert list(table.trend_terminal_failure) == [0, 0]
    assert (table.trend_coverage == table.instant_coverage).all()
    assert table.delta_px.iloc[0] == 0 and table.delta_px.iloc[1] < -200
    association_pdf(table, extension, cfg, tmp_path / "association.pdf")
    assert "691" in PdfReader(tmp_path / "association.pdf").pages[1].extract_text()
