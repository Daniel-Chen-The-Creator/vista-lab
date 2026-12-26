import io
import os
import warnings
from dataclasses import replace
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import pytest

from vista_lab.db import Store
from vista_lab.hand import FINGERS, MODES
from vista_lab.hand.files import read_pair, read_zip
from vista_lab.hand.fixture import fixture
from vista_lab.hand.importer import batches, get_cycle, import_pair


@pytest.fixture
def db(tmp_path):
    with Store(tmp_path / "hand.sqlite") as store:
        yield store


@pytest.fixture
def pair():
    return read_pair()


def archive(pair, prefix="HandSim-Codex-v1/evidence/reference", duplicate=False):
    data = io.BytesIO()
    with ZipFile(data, "w", ZIP_DEFLATED) as z:
        z.writestr("not-allowed.sh", "exit 55")
        z.writestr("unrelated/traces.csv", "wrong path")
        z.writestr(prefix + "/traces.csv", pair.traces)
        z.writestr(prefix + "/summary.csv", pair.summary)
        if duplicate:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", UserWarning)
                z.writestr(prefix + "/summary.csv", pair.summary)
    return data


def test_published_example_has_only_the_two_synthetic_csvs(pair):
    path = Path(__file__).resolve().parents[1] / "examples/VISTA-Lab-Synthetic-Hand.zip"
    with ZipFile(path) as z:
        assert z.namelist() == [
            "synthetic_fixture/results/simulation/summary.csv",
            "synthetic_fixture/results/simulation/traces.csv",
        ]
    assert read_pair(path) == pair


def test_bounded_folder_archive_and_idempotence(pair, db, tmp_path, monkeypatch):
    root = tmp_path / "root"
    directory = root / "results" / "simulation"
    directory.mkdir(parents=True)
    (directory / "summary.csv").write_bytes(pair.summary)
    (directory / "traces.csv").write_bytes(pair.traces)
    (root / "invalid.csv").write_bytes(b"other")
    file = tmp_path / "demo.zip"
    file.write_bytes(archive(pair).getvalue())
    original = ZipFile.open
    seen = []

    def watch(archive, file, *args, **kwargs):
        seen.append(file.filename)
        return original(archive, file, *args, **kwargs)

    monkeypatch.setattr(ZipFile, "open", watch)
    zipped = read_pair(file)
    assert zipped == read_pair(root) == read_pair(directory) == pair
    assert sorted(seen) == [
        "HandSim-Codex-v1/evidence/reference/summary.csv",
        "HandSim-Codex-v1/evidence/reference/traces.csv",
    ]
    first = import_pair(db, pair)
    assert first["imported"] and first["trace_rows"] == 3000 and first["summary_rows"] == 20
    assert first["cycles"] == {"M0": [1, 2], "M1": [1, 2]}
    assert first["source"] == "synthetic_fixture"
    assert not import_pair(db, zipped)["imported"]
    assert len(batches(db)) == 1
    assert db.db.execute("SELECT count(*) FROM hand_traces").fetchone()[0] == 3000
    assert (
        db.db.execute(
            "SELECT count(*) FROM hand_summary WHERE mode='M0' AND contact_confirm_ms IS NOT NULL"
        ).fetchone()[0]
        == 0
    )
    assert not db.db.execute("PRAGMA foreign_key_check").fetchall()


def test_time_domains_and_order(db, pair):
    info = import_pair(db, pair)
    data = get_cycle(db, info["batch_id"], 2)
    assert data["cycles"]["2"] == fixture()["cycles"]["2"]
    assert data["cycle_ids"] == [1, 2]
    assert list(FINGERS) == data["fingers"]
    for mode in MODES:
        results = db.db.execute(
            "SELECT cycle,min(t_ms),max(t_ms),min(local_ms),max(local_ms),count(DISTINCT finger) FROM hand_relative WHERE mode=? GROUP BY cycle ORDER BY cycle",
            (mode,),
        )
        assert [tuple(r) for r in results] == [
            (1, 0, 2980, 0, 2980, 5),
            (2, 3000, 5980, 0, 2980, 5),
        ]
    assert data["cycles"]["2"]["contacts"]["M1"]["index"] == 800
    assert data["cycles"]["2"]["contacts"]["M0"]["thumb"] is None
    with pytest.raises(ValueError):
        get_cycle(db, info["batch_id"], 3)
    assert data["cycles"]["2"]["traces"]["M0"]["thumb"][0][:3] == [0, 10, 0]


@pytest.mark.parametrize(
    "prefix",
    [
        "..",
        "../results/simulation",
        "/results/simulation",
        "other",
        "evidence/fake",
        "a/b/results/simulation",
    ],
)
def test_unsafe_and_unsupported_archives(pair, prefix):
    with pytest.raises(ValueError, match="No permitted"):
        read_zip(archive(pair, prefix))


def test_archive_limits_and_reference_rollback(pair, db, monkeypatch):
    with pytest.raises(ValueError, match="Duplicate"):
        read_zip(archive(pair, duplicate=True))
    with pytest.raises(ValueError, match="Unreadable"):
        read_zip(io.BytesIO(b"not a ZIP"))
    monkeypatch.setattr("vista_lab.hand.files.LIMITS", (3000, 120))
    with pytest.raises(ValueError, match="exceeds"):
        read_zip(archive(pair))
    with pytest.raises(ValueError, match="full reference"):
        import_pair(db, pair, reference=True)
    assert batches(db) == []


@pytest.mark.parametrize(
    "mutate",
    [
        lambda p: replace(p, summary=b""),
        lambda p: replace(p, traces=b""),
        lambda p: replace(p, traces=p.traces.splitlines()[0]),
        lambda p: replace(p, traces=p.traces.replace(b"t_ms,", b"milliseconds,", 1)),
        lambda p: replace(p, summary=p.summary.replace(b"mean_hold_adc", b"peak_adc", 1)),
        lambda p: replace(p, summary=p.summary + p.summary.splitlines()[-1]),
        lambda p: replace(p, traces=p.traces + p.traces.splitlines()[-1]),
        lambda p: replace(p, traces=p.traces.replace(b"M0,2,3000", b"M0,2,0")),
        lambda p: replace(p, traces=p.traces.replace(b"M0,1,0", b"M2,1,0", 1)),
        lambda p: replace(p, traces=p.traces.replace(b"synthetic_fixture", b"other", 1)),
        lambda p: replace(p, summary=p.summary.replace(b"thumb,,600", b"thumb,800,600", 1)),
        lambda p: replace(p, summary=p.summary.replace(b"thumb,680", b"thumb,9800", 1)),
        lambda p: replace(p, summary=p.summary.replace(b"index", b"pointer", 1)),
        lambda p: replace(p, summary=p.summary.replace(b"652.194", b"nan")),
        lambda p: replace(p, traces=p.traces.replace(b"APPROACH,10,", b"APPROACH,1001,", 1)),
        lambda p: replace(p, traces=p.traces.replace(b"APPROACH,10,", b"APPROACH,-1,", 1)),
    ],
)
def test_malformed_batch_atomicity(db, pair, mutate):
    broken = mutate(pair)
    assert broken != pair
    with pytest.raises(ValueError):
        import_pair(db, broken)
    for table in ("hand_batches", "hand_summary", "hand_cycles", "hand_traces"):
        assert db.db.execute("SELECT count(*) FROM " + table).fetchone()[0] == 0


@pytest.mark.reference
def test_optional_full_hand_reference(db):
    root = os.environ.get("VISTA_HANDSIM")
    if not root:
        pytest.skip("Set VISTA_HANDSIM to check the optional full CSV pair")
    pair = read_pair(Path(root))
    info = import_pair(db, pair, reference=True)
    assert not import_pair(db, pair, reference=True)["imported"]
    assert info["summary_rows"] == 200 and info["trace_rows"] == 130000
    assert all(len(cycles) == 20 for cycles in info["cycles"].values())
    assert db.db.execute("SELECT count(*) FROM hand_traces").fetchone()[0] == 130000
    ends = get_cycle(db, pair.identity, 20)["cycles"]["20"]
    assert ends["origins"] == {"M0": 247000, "M1": 247000}
    assert ends["times"][0] == 0 and ends["times"][-1] == 12980
    assert all(v is None for v in ends["contacts"]["M0"].values())
    assert all(set(ends["traces"][mode]) == set(FINGERS) for mode in MODES)
