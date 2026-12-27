"""Device-contract tests with an in-memory stub. No camera access is needed."""

from pathlib import Path

import numpy as np
import pytest

from vista_lab.sources import SourceError


@pytest.mark.parametrize("case", ["success", "denied", "interrupted"])
def test_camera_probe_opt_in_and_release(case, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import check_platform as probe

    calls = []

    class Stub:
        released = False

        def __init__(self, index):
            calls.append(("open", index))

        def isOpened(self):
            return case != "denied" and not self.released

        def get(self, _):
            return 30.0

        def read(self):
            calls.append("read")
            if case == "interrupted":
                return False, None
            return True, np.zeros((48, 64, 3), np.uint8)

        def getBackendName(self):
            return "stub"

        def release(self):
            calls.append("release")
            self.released = True

    monkeypatch.setattr(probe.cv2, "VideoCapture", Stub)
    assert probe.check_camera(None) == {"status": "not requested"}
    with pytest.raises(SourceError):
        probe.check_camera(-1)
    assert not calls
    if case == "success":
        assert probe.check_camera(2) == dict(
            status="read and released", width=64, height=48, backend="stub"
        )
    else:
        with pytest.raises(SourceError):
            probe.check_camera(2)
    assert calls == [("open", 2), *([] if case == "denied" else ["read"]), "release"]
