"""Independent time origins, explicit anchor fits, inclusive gates and uncertainty."""

import json
import os
from pathlib import Path

import pytest
from pypdf import PdfReader

from vista_lab.db import Store
from vista_lab.hand.files import Pair, read_pair
from vista_lab.hand.importer import import_pair
from vista_lab.research.sync import Clock, catalog, nearest, synchronize
from vista_lab.run import synthetic_run


@pytest.fixture
def source(tmp_path):
    with Store(tmp_path / "sync.sqlite3") as store:
        run = store.load(synthetic_run(store))
        yield store, run


def test_time_boundaries():
    assert nearest([1, 8, 12], 10, 2) == (1, -2, "matched")
    assert nearest([1, 8, 12], 10, 1) == (None, -2, "tolerance")
    assert nearest([1, 8, 12], 12, 0) == (2, 0, "matched")
    assert nearest([1, 8, 12], 0.9, 1) == (None, None, "outside")
    assert nearest([1, 8, 12], 12.01, 1) == (None, None, "outside")
    assert nearest([], 0, 1)[2] == "outside"
    assert Clock(second_frame=2, second_ms=50).fit([0, 10, 30], [1]) == (1, 2.5)
    assert Clock().fit([0, 10, 30], []) == (0, 1)
    for c in [
        Clock(anchor_frame=-1),
        Clock(rate=0),
        Clock(offset_ms=float("nan")),
        Clock(second_frame=1),
        Clock(second_ms=10),
        Clock(second_frame=0, second_ms=1),
        Clock(tolerance_ms=-1),
        Clock(rate=2, second_frame=1, second_ms=2),
    ]:
        with pytest.raises(ValueError):
            c.fit([0, 5, 10], [])
    with pytest.raises(ValueError):
        Clock().fit([0, 0], [])


def test_known_pairing_and_cycle_isolation(source):
    store, run = source
    src = catalog(store)
    assert src["default"] == run.meta["run_id"]
    assert len(catalog(store)["batches"]) == 1
    s = synchronize(store, run)
    default = s.summary
    saved = json.loads(
        (Path(__file__).parents[1] / "examples/research/sync/results.json").read_text()
    )
    assert default == saved["summary"]
    assert default["intents"] == [99] and default["all_fingers"] == 90
    assert default["contacts"] == default["mapped_contacts"] == 5
    assert default["requests"] == 1050 and default["matched"] == 450
    assert s.tables["contacts"][0]["frame_index"] == 119
    cycle2 = synchronize(store, run, cycle=2)
    assert cycle2.tables["alignment"][99]["hand_original_ms"] == 3000
    assert cycle2.tables["alignment"][99]["sample_ms"] == 0
    assert cycle2.tables["contacts"][0]["contact_ms"] == 720
    no_feedback = synchronize(store, run, cycle=2, mode="M0")
    assert no_feedback.summary["contacts"] == 0
    assert all(
        r["first_hold_ms"] is not None and r["contact_ms"] is None
        for r in no_feedback.tables["contacts"]
    )
    assert all(r["mode"] == "M0" and r["cycle"] == 2 for r in no_feedback.tables["alignment"])
    with pytest.raises(ValueError):
        synchronize(store, run, cycle=92)
    with pytest.raises(ValueError):
        synchronize(store, run, mode="M2")


def test_rate_fit_and_total_mismatch(source, tmp_path):
    store, run = source
    s = synchronize(store, run, clock=Clock(99, 100, 1, 0, 129, 600))
    assert s.configuration["rate"] == pytest.approx(0.5)
    assert s.tables["vision"][129]["target_ms"] == pytest.approx(600)
    assert s.summary["tolerance"] > 0
    assert sum(r["matched_frames"] for r in s.tables["sample_usage"]) == s.summary["matched"]
    for row in s.tables["alignment"]:
        assert (row["command_permille"] is None) == (row["status"] != "matched")
        if row["status"] == "matched":
            assert abs(row["residual_ms"]) < 1e-7
    empty = synchronize(store, run, clock=Clock(0, 1e6))
    assert empty.summary["matched"] == 0 and empty.summary["p95_abs_ms"] is None
    assert "No comparable" in PdfReader(empty.save(tmp_path) / "report.pdf").pages[0].extract_text()


def test_asynchronous_fingers_and_missing_sample(source):
    store, exp = source
    pair = read_pair()
    filtered = b"".join(
        r for r in pair.traces.splitlines(keepends=True) if b",M1,1,100,thumb," not in r
    )
    batch = import_pair(store, Pair(pair.summary, filtered))
    data = synchronize(store, exp, batch_id=batch["batch_id"], clock=Clock(tolerance_ms=10))
    assert data.tables["vision"][102]["matched_fingers"] == 4
    assert data.summary["some_fingers"] == 1
    assert data.tables["alignment"][102]["status"] == "tolerance"


@pytest.mark.reference
def test_full_hand_sync(source):
    root = os.environ.get("VISTA_HANDSIM")
    if not root:
        pytest.skip("Set VISTA_HANDSIM for the read-only reference")
    store, exp = source
    batch = import_pair(store, read_pair(Path(root)), reference=True)
    linked = synchronize(store, exp, batch_id=batch["batch_id"], cycle=20)
    assert linked.configuration["hand"]["origin_ms"] == 247000
    thumb = linked.tables["contacts"][0]
    assert thumb["contact_ms"] == 720 and thumb["first_hold_ms"] == 740
    assert thumb["frame_index"] == 121
    assert linked.summary["samples"] == 3250


def test_checks_never_fit_the_map(source, tmp_path):
    store, exp = source
    cfg = Clock(99, 0, 1, 17, 186, 2900)
    events = (Path(__file__).parents[1] / "examples/validation/synthetic-events.csv").read_text()
    before = synchronize(store, exp, clock=cfg)
    after = synchronize(store, exp, clock=cfg, checkpoints=events)
    assert before.tables["alignment"] == after.tables["alignment"]
    assert before.configuration == after.configuration
    assert after.summary["checkpoints"]["within"] == 5
    assert after.summary["checkpoints"]["p95_abs_ms"] == pytest.approx(40 / 3)
    assert len(PdfReader(after.save(tmp_path) / "report.pdf").pages) == 3
    modified = synchronize(store, exp, clock=cfg, checkpoints=events.replace(",680", ",780"))
    assert modified.summary["checkpoints"]["within"] == 4
    assert modified.tables["alignment"] == before.tables["alignment"]
    for corrupt in [
        events.replace("119,", "99,"),
        events.replace("119,", "186,"),
        events.replace("M1", "M0"),
        events.replace("M1,1", "M1,2"),
        events.replace("thumb", "no"),
        events.replace(",680", ",nan"),
        events.replace(",680", ",4000"),
        events + "119,M1,1,thumb,680\n",
        events + "130,M1,1,thumb,670\n",
        events.splitlines()[0],
    ]:
        with pytest.raises(ValueError):
            synchronize(store, exp, clock=cfg, checkpoints=corrupt)


def test_real_timestamp_denominators():
    data = json.loads((Path(__file__).parents[1] / "examples/validation/clock.json").read_text())
    for comparison in ("camera_to_scan", "left_to_right"):
        d = data[comparison]
        assert d["anchors"] == [0, 107]
        assert d["count"] == len(d["errors_ms"]) == 106
        assert d["max_abs_ms"] == pytest.approx(max(map(abs, d["errors_ms"])))
        assert d["bias_ms"] == pytest.approx(sum(d["errors_ms"]) / 106)
