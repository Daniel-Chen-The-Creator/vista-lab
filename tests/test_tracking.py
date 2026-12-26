from dataclasses import replace

import cv2
import numpy as np
import pytest

from vista_lab.clock import Timeline
from vista_lab.detect import Detector, candidates
from vista_lab.engine import Processor
from vista_lab.model import DetectionConfig
from vista_lab.sources import SourceError, capture
from vista_lab.synthetic import Sequence, Synthetic


def disc(x=80, r=16, color=(0, 128, 255)):
    a = np.zeros((160, 320, 3), np.uint8)
    cv2.circle(a, (x, 80), r, color, -1)
    return a


def test_clear_constant_regression():
    stream = Synthetic(Sequence(scene="clean", frames=150, width=640, height=480, radius=15))
    proc = Processor("synthetic", 30)
    sq = []
    for i, (im, t) in enumerate(stream.frames()):
        d = proc.step(im, t).observation.detection
        if d:
            ref = stream.reference(i)
            sq.append((ref.x - d.x) ** 2 + (ref.y - d.y) ** 2)
    assert len(sq) / 150 >= 0.99
    assert np.mean(sq) ** 0.5 <= 2


def test_empty_no_target_and_colour_wrap():
    config = DetectionConfig()
    for im in (
        None,
        np.empty((0, 0, 3), np.uint8),
        np.zeros((50, 50, 3), np.uint8),
        disc(r=4),
        disc(color=(0, 0, 255)),
    ):
        assert candidates(im, config) == []
    assert len(candidates(disc(color=(0, 0, 255)), replace(config, hue_low=173, hue_high=8))) == 1
    with pytest.raises(ValueError):
        candidates(np.ones((32, 32)), config)
    with pytest.raises(ValueError):
        DetectionConfig(hue_high=180)


def test_motion_check_reset_and_loss():
    tracker = Detector()
    time = Timeline("video", 30)
    assert tracker.update(disc(), time.advance(0)).status == "observed"
    miss = tracker.update(disc(260), time.advance(33))
    assert miss.detection is None and miss.status == "missing"
    assert tracker.update(disc(90), time.advance(66)).status == "reacquired"
    assert tracker.update(None, time.advance(500)).status == "lost"
    found = tracker.update(disc(250), time.advance(550))
    assert found.status == "reacquired" and found.detection.vx is None
    tracker.reset()
    assert tracker.update(disc(80), time.advance(600)).status == "observed"


def test_replay_demo_exposure():
    s = Synthetic(Sequence())
    p = Processor("synthetic", 30.0)
    states = [p.step(*frame).observation.status for frame in s.frames()]
    assert states[71:78] == ["missing"] * 7
    assert states[78] == "reacquired"
    assert states.count("reacquired") == 1
    assert states.count("missing") == 7


def test_timeline_handles_bad_clock_and_skips():
    clock = Timeline("video", 25)
    times = [clock.advance(t) for t in (500, 540, 540, 490, None, float("nan"), 900, 935)]
    assert [s.dt_ms for s in times] == [0, 40, 40, 40, 40, 40, 200, 35]
    assert times[2].issue == "duplicate_timestamp"
    assert times[3].issue == "backward_timestamp"
    assert times[4].clock == "fps_fallback" and times[5].source_ms is None
    assert times[6].clock == "video" and times[6].issue is None
    assert Timeline("video", 30, True).advance(-1).issue.endswith("assumed_30fps")


def test_real_file_decoding(tmp_path):
    path = tmp_path / "input.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 25, (320, 160))
    assert writer.isOpened()
    for x in range(50, 110, 4):
        writer.write(disc(x))
    writer.release()
    with capture(path) as cap:
        proc = Processor("video", cap.fps)
        results = [proc.step(im, t).observation for im, t in cap.frames()]
    assert not cap.device.isOpened()
    assert len(results) == 15 and all(o.detection for o in results)
    assert results[-1].stamp.t_ms == pytest.approx(560)
    assert results[-1].detection.x == pytest.approx(106, abs=1.5)


def test_bad_video(tmp_path):
    path = tmp_path / "broken.mp4"
    path.write_bytes(b"not a movie")
    with pytest.raises(SourceError, match="Demo"), capture(path):
        pass


@pytest.mark.parametrize("access", [True, False])
def test_camera_release_without_accessing_hardware(monkeypatch, access):
    class Device:
        released = False

        def isOpened(self):
            return access

        def get(self, _):
            return 0

        def read(self):
            return True, disc()

        def release(self):
            self.released = True

    mock = Device()
    monkeypatch.setattr(cv2, "VideoCapture", lambda _i: mock)
    if access:
        with capture(0) as cap:
            assert cap.assumed_fps
            assert len(list(cap.frames(limit=2))) == 2
    else:
        with pytest.raises(SourceError, match="Camera"), capture(0):
            pass
    assert mock.released


def test_gap_does_not_fabricate_detection():
    p = Processor("test", 30)
    p.step(disc(), 0)
    gap = p.step(None, 50)
    assert gap.observation.detection is None
    assert any(e.status == "predicted" for e in gap.estimates.values())
    assert all(e.x is None for e in p.step(None, 500).estimates.values())
    p.step(disc(), 550)
    p.reset()
    assert all(e.x is None for e in p.step(None, 600).estimates.values())
