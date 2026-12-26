from dataclasses import replace
from math import sqrt

import cv2
import numpy as np
import pytest

from vista_lab.engine import Processor
from vista_lab.filters import ConstantVelocity, Estimators, FilterConfig, forecasts
from vista_lab.model import Detection, Estimate, Observation, Reference, Sample, Stamp
from vista_lab.scoring import match_future, score
from vista_lab.synthetic import Sequence, Synthetic


def make_obs(i, t, x, y, dt=50):
    hit = Detection(x, y, 15, 0.9) if x is not None else None
    return Observation(Stamp(i, t, dt, t, "manual"), "observed" if hit else "missing", hit, 0.2)


def test_scoring_by_hand():
    # Raw errors 0 and 5 give sqrt(12.5). A third unobserved frame is still visible.
    samples = []
    for i, (x, y) in enumerate([(0.0, 0.0), (3.0, 4.0), (None, None)]):
        o = make_obs(i, i * 50.0, x, y)
        raw = Estimate("raw", o.status, x, y)
        other = Estimate("other", "observed", 0.0, float(i))
        samples.append(Sample(o, {"raw": raw, "other": other}, Reference(i, 0.0, 0.0, True)))
    m = score(samples)
    assert m["raw"]["rmse_px"].value == pytest.approx(sqrt(12.5))
    assert m["raw"]["rmse_px"].n == 2
    assert m["raw"]["coverage"].value == pytest.approx(2 / 3)
    assert m["other"]["rmse_px"].value == pytest.approx(sqrt(5 / 3))
    assert m["other"]["common_rmse_px"].value == pytest.approx(sqrt(0.5))
    assert m["other"]["visible_miss_rate"].value == pytest.approx(1 / 3)
    assert m["other"]["p95_ms"].value == pytest.approx(0.2)


def test_forecast_timestamps_and_hold():
    times = [0.0, 90.0, 110.0, 208.0, 301.0, 465.0]
    assert match_future(times, 0, 100, 10) == 1
    assert match_future(times, 0, 100, 9) is None
    assert match_future(times, 2, 100, 5) == 3
    assert match_future(times, 0, 500, 100) is None
    assert match_future(times, 4, 100, 25) is None
    assert match_future(times, 5, 100, 100) is None
    samples = []
    for i, t in enumerate(times):
        e = Estimate("raw", "observed", t * 0.1, 0, 100.0, 0.0)
        e = replace(e, forecasts=forecasts(e))
        samples.append(
            Sample(make_obs(i, t, t * 0.1, 0), {"raw": e}, Reference(i, t * 0.1, 0, True))
        )
    m = score(samples, tolerance_ms=10)["raw"]
    assert m["cv_100_rmse_px"].n == 3
    assert m["cv_100_rmse_px"].value == pytest.approx(sqrt((1 + 0.04 + 0.49) / 3))
    assert m["hold_100_rmse_px"].value == pytest.approx(sqrt((81 + 9.8**2 + 9.3**2) / 3))
    assert m["cv_500_rmse_px"].value is None


def test_ema_and_irregular_intervals():
    e = Estimators(350, FilterConfig(ema_tau_ms=100))
    e.update(make_obs(0, 0.0, 0.0, 5.0))
    state = e.update(make_obs(1, 100.0, 100.0, 5.0, 100))["ema"]
    assert state.x == pytest.approx(100 * (1 - np.exp(-1)))
    assert state.vx == pytest.approx(state.x * 10)
    assert state.y == 5.0
    gap = e.update(make_obs(2, 230.0, None, None, 130))
    assert gap["raw"].x is None and gap["ema"].status == "predicted"
    assert gap["kalman"].x > 100
    reset = e.update(make_obs(3, 500.0, 20.0, 10.0, 270))
    assert reset["kalman"].vx == 0 and reset["kalman"].x == 20
    assert reset["ema"].x == 20


def test_covariance_and_constant_velocity():
    k = ConstantVelocity(FilterConfig())
    with pytest.raises(ValueError):
        k.predict(0.03)
    k.initialize(Detection(0.0, 0.0, 10.0, 1.0))
    for i in range(1, 501):
        dt = 0.021 if i % 2 else 0.041
        t = (i // 2) * 0.062 + (i % 2) * 0.021
        k.predict(dt)
        k.correct(Detection(80 * t, -20 * t, 10.0, 1.0))
        assert np.min(np.linalg.eigvalsh(k.p)) >= -1e-12
    assert k.x[2:] == pytest.approx([80, -20], abs=0.001)
    with pytest.raises(ValueError):
        k.predict(0.0)
    with pytest.raises(ValueError):
        FilterConfig(measurement_sd_px=0)


def test_no_future_or_truth_leakage():
    stream = Synthetic(Sequence(scene="turn", frames=86, seed=3))
    inputs = list(stream.frames())

    def run(changed):
        p = Processor("clock", 30)
        recorded = []
        for i, (im, t) in enumerate(inputs):
            if changed and i >= 44:
                im = cv2.flip(im, 0)
                t += 222.0
            s = p.step(im, t)
            recorded.append(
                (
                    replace(s.observation, elapsed_ms=0.0),
                    {k: replace(v, elapsed_ms=0.0) for k, v in s.estimates.items()},
                )
            )
        return recorded

    first, second = run(False), run(True)
    assert first[:44] == second[:44]
    assert first[44:] != second[44:]


def test_hidden_gap_and_reacquisition():
    stream = Synthetic(Sequence(scene="long_occlusion", frames=151, seed=11))
    p = Processor("synthetic", 30)
    output = [p.step(*frame) for frame in stream.frames()]
    assert all(s.estimates["kalman"].status == "predicted" for s in output[57:67])
    assert all(s.estimates["kalman"].x is None for s in output[67:87])
    assert output[87].estimates["kalman"].status == "reacquired"
    assert output[87].estimates["kalman"].vx == 0
