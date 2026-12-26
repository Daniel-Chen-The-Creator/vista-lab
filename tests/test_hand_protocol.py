import json
from dataclasses import asdict, replace
from pathlib import Path

import pytest

from vista_lab.calibration import fit_plane
from vista_lab.cli import main
from vista_lab.db import Store, encode
from vista_lab.hand.protocol import TARGET_ID, VERSION, MockHandAdapter, Reading, ZoneConfig
from vista_lab.hand.validation import EXPECTED, validate_events, validate_file
from vista_lab.model import Detection, Estimate, Observation, Stamp

ROOT = Path(__file__).resolve().parents[1]


def reading(index, **kwargs):
    sample = Reading(
        index,
        index * 20.0,
        "synthetic",
        None,
        "image",
        "px",
        TARGET_ID,
        "observed",
        "observed",
        (400, 200),
        (400, 200),
        (0, 0),
        250,
        (400, 200),
    )
    return replace(sample, **kwargs)


def emit(adapter, index, *, delay=0, **kwargs):
    data = reading(index, **kwargs)
    return adapter.process(data, now_ms=data.timestamp_ms + delay)


def test_latch_cooldown_and_measured_reentry():
    policy = ZoneConfig(stable_frames=3, cooldown_ms=60)
    a = MockHandAdapter("two-visits", policy)
    outside = {"raw_position": (300, 200), "position": (300, 200)}
    events = [emit(a, i) for i in range(3)]
    assert events[2]["kind"] == "mock_intent" and events[2]["stable_count"] == 3
    # Early exit and a later prediction cannot rearm the gate.
    events += [
        emit(a, 3, **outside),
        emit(a, 4),
        emit(a, 5, estimate_status="predicted", **outside),
    ]
    events += [emit(a, i) for i in range(6, 16)]
    assert events[3]["zone_state"] == "cooldown"
    assert events[5]["reason"] == "prediction_only"
    assert events[15]["reason"] == "awaiting_exit"
    events.append(emit(a, 16, **outside))
    assert events[16]["reason"] == "observed_exit"
    events += [emit(a, i) for i in range(17, 21)]
    summary = validate_events(map(encode, events))
    assert summary["intent_frames"] == [2, 19]
    assert all("command" not in str(event) for event in events)


@pytest.mark.parametrize(
    ("args", "reason"),
    [
        ({"delay": 81}, "stale"),
        ({"delay": -1}, "clock_anomaly"),
        ({"clock_issue": "duplicate_timestamp"}, "clock_anomaly"),
        ({"clock_source": "fps_fallback"}, "clock_anomaly"),
        ({"timestamp_ms": 60}, "out_of_order"),
        ({"timestamp_ms": 20, "delay": 42}, "out_of_order"),
        ({"timestamp_ms": 200}, "interrupted_sequence"),
        ({"coordinate_frame": "plane"}, "coordinate_mismatch"),
        ({"units": "mm"}, "coordinate_mismatch"),
        ({"target_id": "target-02"}, "target_mismatch"),
        ({"forecast_horizon_ms": 500}, "horizon_mismatch"),
        ({"estimate_status": "predicted"}, "prediction_only"),
        ({"observation_status": "missing"}, "no_detection"),
        ({"observation_status": "lost"}, "no_detection"),
        ({"velocity": None}, "incomplete_measurement"),
        ({"position": None}, "incomplete_measurement"),
        ({"raw_position": None}, "incomplete_measurement"),
        ({"velocity": (181, 0)}, "excess_motion"),
        ({"position": (500, 220)}, "excess_motion"),
        ({"raw_position": (200, 200)}, "centres_disagree"),
    ],
)
def test_no_trigger_on_last_invalid_frame(args, reason):
    a = MockHandAdapter("forbidden")
    for i in range(4):
        assert emit(a, i)["kind"] == "zone_state"
    final = emit(a, 4, **args)
    assert final["reason"] == reason
    assert final["kind"] == "zone_state" and a.streak == 0


def test_gap_duplicate_and_malformed_do_not_complete_streak():
    a = MockHandAdapter("clock", ZoneConfig(stable_frames=2))
    emit(a, 0)
    assert emit(a, 2)["reason"] == "interrupted_sequence"
    emit(a, 3)
    assert emit(a, 3)["reason"] == "out_of_order"
    assert emit(a, 4)["stable_count"] == 1
    with pytest.raises(ValueError):
        emit(a, 5, velocity=(0, float("nan")))
    assert emit(a, 6)["kind"] == "zone_state"
    with pytest.raises(ValueError):
        a.process(reading(7), now_ms=float("inf"))


def test_millimetres_require_calibration_and_supported_region():
    z = ZoneConfig(units="mm", x=80, y=80, w=50, h=40, stable_frames=2)
    obs = Observation(Stamp(0, 0, 0, 0, "synthetic"), "observed", Detection(240, 240, 12, 1), 0.1)
    estimate = Estimate("kalman", "observed", 240, 240, 20, -10)
    uncalibrated = Reading.from_estimate(obs, estimate, z)
    a = MockHandAdapter("uncalibrated", z)
    for i in range(7):
        event = a.process(replace(uncalibrated, frame_index=i, timestamp_ms=i * 20), now_ms=i * 20)
        assert event["reason"] == "missing_calibration"
    plane = fit_plane(**json.loads((ROOT / "examples/control-points.json").read_text()))
    metric = Reading.from_estimate(obs, estimate, z, plane)
    assert metric.coordinate_frame == "plane"
    assert metric.position == pytest.approx([100, 100]) and metric.velocity == pytest.approx(
        [10, -5]
    )
    adapter = MockHandAdapter("plane", z, calibration=plane)
    log = [
        adapter.process(replace(metric, frame_index=i, timestamp_ms=i * 20), now_ms=i * 20)
        for i in range(6)
    ]
    assert log[1]["kind"] == "mock_intent"
    assert validate_events(map(encode, log), calibration=plane)["intents"] == 1
    with pytest.raises(ValueError):
        validate_events(map(encode, log))
    edge = Reading.from_estimate(obs, replace(estimate, x=0, y=0), z, plane)
    assert edge.position is None
    assert (
        MockHandAdapter("outside", z, calibration=plane).process(edge, now_ms=0)["reason"]
        == "incomplete_measurement"
    )


@pytest.mark.parametrize(
    "bad",
    [
        {"w": -2},
        {"x": float("inf")},
        {"stable_frames": True},
        {"ttl_ms": 0},
        {"horizon_ms": 1000},
        {"units": "m"},
    ],
)
def test_configuration(bad):
    with pytest.raises(ValueError):
        ZoneConfig(**bad)


def test_stateful_validation_and_strict_fields():
    a = MockHandAdapter("same")
    records = [emit(a, i) for i in range(9)]
    lines = list(map(encode, records))
    assert validate_events(lines)["intent_frames"] == [4]
    malformed = [
        [],
        [""],
        ["{}"],
        ["{bad"],
        [lines[0].replace('"kind":', '"kind":"mock_intent","kind":')],
        [lines[0].replace("400", "Infinity")],
        lines[1:],
        lines[:6] + lines[5:],
    ]
    for override in (
        {"kind": "mock_intent"},
        {"run_id": "different"},
        {"schema_version": "2"},
        {"motor": 0},
        {"zone_state": "intent"},
        {"stable_count": 7},
        {"zone": {"units": "px"}},
    ):
        malformed.append([*lines[:3], encode({**records[3], **override})])
    for data in malformed:
        with pytest.raises(ValueError):
            validate_events(data)
    assert set(records[0]) == EXPECTED and records[0]["schema_version"] == VERSION


def test_cli_mock_provenance_and_repetition(tmp_path, capsys):
    default = json.loads((ROOT / "configs/zone.json").read_text())
    assert default == asdict(ZoneConfig())
    home = ["--home", str(tmp_path)]
    assert main([*home, "hand-demo", "--mock", "--zone", str(ROOT / "configs/zone.json")]) == 0
    (config_path,) = (tmp_path / "runs").glob("*/config.json")
    assert main([*home, "repeat", "--config", str(config_path)]) == 0
    files = list((tmp_path / "runs").glob("*/hand-events.jsonl"))
    assert len(files) == 2

    def normalise(path):
        return [
            {k: v for k, v in json.loads(line).items() if k != "run_id"}
            for line in path.read_text().splitlines()
        ]

    assert normalise(files[0]) == normalise(files[1])
    assert main(["validate-events", str(files[0])]) == 0
    info = validate_file(files[0])
    assert info["intent_frames"] == [99] and info["events"] == 210
    assert info["reasons"]["prediction_only"] == 7
    with Store(tmp_path / "vista.sqlite3") as store:
        rows = store.db.execute(
            "SELECT frame_index FROM events WHERE run_id=? AND kind='mock_intent'",
            (info["run_id"],),
        ).fetchall()
        assert [r[0] for r in rows] == [99]
    assert main([*home, "hand-import", "--fixture"]) == 0
    assert main([*home, "hand-import", "--fixture"]) == 0
    assert '"imported": false' in capsys.readouterr().out
