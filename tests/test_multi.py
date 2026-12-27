"""Global assignment, track lifecycle, independent labels and counterfactual identity."""

import itertools
import json
import random
from pathlib import Path

import pytest

from vista_lab.model import Detection, DetectionConfig
from vista_lab.research.assignment import assignment, match
from vista_lab.research.mot_scores import evaluate_tracks, read_targets
from vista_lab.research.multi import TrackConfig, Tracker, run_multi
from vista_lab.research.review import demo_clip


def test_assignment_global_optimum():
    rng = random.Random(42)
    for n in range(1, 5):
        for m in range(n, 7):
            for _ in range(10):
                weights = [[rng.randrange(-8, 12) for _ in range(m)] for _ in range(n)]

                def value(sel, weights=weights):
                    return sum(weights[i][j] for i, j in enumerate(sel))

                result = assignment(weights)
                assert len(set(result)) == n
                assert value(result) == min(map(value, itertools.permutations(range(m), n)))
    assert assignment([]) == []
    assert match([[1, 1.5], [1.3, None]], miss=5) == {0: 1, 1: 0}
    assert match([[2, 3], [None, None]], miss=1) == {}
    for matrix in [[[1], [1]], [[2, 3], [float("nan"), 3]], [[1, 2], [2]]]:
        with pytest.raises(ValueError):
            assignment(matrix)


def test_identity_lifetime_and_gates():
    tr = Tracker(TrackConfig(coast_ms=150), DetectionConfig())

    def dot(x):
        return Detection(x, 25, 10, 0.9)

    assert tr.update(0, 0, [dot(20)])[0]["track_id"] == 1
    tr.update(1, 50, [dot(25)])
    assert tr.update(2, 100, [])[0]["x_px"] == pytest.approx(30)
    assert tr.update(3, 200, [dot(40)])[0]["state"] == "recovered"
    assert tr.update(4, 351, [dot(40)])[0]["track_id"] == 2
    assert [r["state"] for r in tr.update(5, 390, [dot(530)])] == ["coast", "new"]
    with pytest.raises(ValueError):
        tr.update(6, 390, [])
    with pytest.raises(ValueError):
        TrackConfig(max_tracks=0)
    low = Tracker(TrackConfig(coast_ms=0), DetectionConfig(), fps=2)
    low.update(0, 0, [dot(100)])
    assert low.update(1, 500, [dot(101)])[0]["track_id"] == 1
    assert not low.update(2, 1000, [])
    assert low.update(3, 1500, [dot(100)])[0]["track_id"] == 2


def test_crossing_is_ambiguous():
    s = run_multi()
    m = s.summary
    assert m["track_count"] == 3 and m["ambiguous"] > 0
    a, b, c = m["scores"]
    assert [a["switches"], b["switches"], c["switches"]] == [0, 2, 2]
    assert a["idf1"] > b["idf1"] and a["recall"] == b["recall"]
    assert len({(t["track_id"], t["frame_index"]) for t in s.tables["tracks"]}) == len(
        s.tables["tracks"]
    )
    assert a["matches"] + a["misses"] == a["visible"]
    assert a["matches"] + a["false_positives"] == m["measured"]
    assert m["coasts"] + m["measured"] == len(s.tables["tracks"])
    saved = json.loads(
        (Path(__file__).parents[1] / "examples/research/multi/results.json").read_text()
    )
    assert saved["summary"] == m


def test_scoring_known_switches_and_sparse_frames():
    header = "frame_index,target_id,x_px,y_px,visible\n"
    text = "0,1,2,3,1\n1,1,,,0\n2,1,3,3,1\n"
    refs = read_targets(header + text, 20, 20, 4)
    track = [
        dict(track_id=t, frame_index=i, x_px=x, y_px=3, state=state)
        for i, t, x, state in [
            (0, 5, 2, "new"),
            (1, 5, 3, "coast"),
            (2, 6, 3, "new"),
            (2, 7, 18, "new"),
            (3, 7, 4, "measured"),
        ]
    ]
    m, ev = evaluate_tracks(track, refs, 5)
    assert [r["event"] for r in ev] == ["hit", "switch", "extra"]
    assert m["observations"] == 3 and m["idf1"] == pytest.approx(2 / 5) and m["mota"] == 0
    assert evaluate_tracks([], refs, 5)[0]["recall"] == 0
    for row in ["0,1,2,3,1", "2,1,2,3,1", "2,-1,2,3,1", "0,3,2,,1", "3,5,nan,2,1", "4,6,1,1,1"]:
        with pytest.raises(ValueError):
            read_targets(header + text + row, 20, 20, 4)


def test_video_labels_cannot_influence_tracking(tmp_path):
    source = tmp_path / "marker.avi"
    demo_clip(source)
    plain = run_multi(source)
    assert not plain.summary["scores"]
    plain.save(tmp_path)
    labelled = run_multi(source, labels="frame_index,target_id,x_px,y_px,visible\n0,21,5,9,1\n")
    assert labelled.summary["scores"][0]["misses"] == 1
    assert labelled.tables["tracks"] == plain.tables["tracks"]
    with pytest.raises(ValueError, match="No targets"):
        run_multi(source, detector=DetectionConfig(min_area_px2=600000))


def test_occlusions_with_partial_visibility_missing_boundaries_and_sparse_labels():
    from vista_lab.research.mot_scores import interruptions

    header = "frame_index,target_id,x_px,y_px,visible,occluded\n"
    labels = read_targets(
        header + "0,1,10,10,1,0\n1,1,11,10,1,1\n2,1,,,0,1\n3,1,13,10,1,0\n"
        "4,1,14,10,1,1\n5,1,15,10,1,0\n6,1,,,0,0\n7,1,17,10,1,0\n9,1,18,10,1,1\n",
        50,
        50,
        10,
    )
    events = [
        dict(frame_index=i, target_id=1, track_id=j) for i, j in [(0, 4), (3, 4), (5, 7), (7, None)]
    ]
    stats, gaps = interruptions(labels, events)
    assert stats == dict(
        episodes=4, retained=1, changed=1, missed_boundary=1, unlabelled_boundary=1
    )
    assert [r["duration_frames"] for r in gaps] == [2, 1, 1, 1]
    with pytest.raises(ValueError, match="Occlusion"):
        read_targets(header + "1,1,10,10,1,2\n", 50, 50, 10)


def test_elongated_profile_and_real_gap_export(tmp_path):
    import cv2
    import numpy as np

    from vista_lab.detect import candidates

    a = np.zeros((140, 220, 3), np.uint8)
    cv2.ellipse(a, (100, 80), (42, 7), 25, 0, 360, (12, 122, 245), -1)
    assert candidates(a, DetectionConfig()) == []
    (d,) = candidates(a, DetectionConfig(shape="elongated"))
    assert (d.x, d.y) == pytest.approx((100, 80), abs=1.0)
    path = tmp_path / "session.avi"
    demo_clip(path)
    labels = "frame_index,target_id,x_px,y_px,visible,occluded\n0,1,60,180,1,0\n1,1,64,185,1,1\n2,1,68,190,1,0\n"
    result = run_multi(path, labels=labels)
    assert all(r["retained"] == 1 for r in result.summary["scores"])
    assert (result.save(tmp_path) / "interruptions.csv").is_file()


def test_real_occlusion_denominators():
    held = Path(__file__).parents[1] / "examples/validation/occlusion.json"
    clips = json.loads(held.read_text())["clips"]
    assert [r["sequence"] for r in clips] == [3, 4]
    assert sum(r["motion"]["visible"] for r in clips) == 8150
    for r in clips:
        for method in ("motion", "last"):
            m = r[method]
            assert m["matches"] + m["misses"] == m["visible"]
            assert m["matches"] + m["false_positives"] == m["observations"]
            assert m["episodes"] == sum(
                m[k] for k in ("retained", "changed", "unlabelled_boundary", "missed_boundary")
            )
            assert m["retained"] == sum(v["retained"] for v in m["by_duration"].values())
            assert m["idf1"] == pytest.approx(2 * m["idtp"] / (m["visible"] + m["observations"]))
