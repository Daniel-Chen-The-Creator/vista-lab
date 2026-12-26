"""A bounded, in-memory camera session with explicit start, stop and idle timeout."""

from __future__ import annotations

from contextlib import ExitStack
from secrets import token_hex
from threading import Lock, Thread
from time import monotonic

from .engine import Processor
from .model import DetectionConfig
from .replay import NAMES, frame_record, picture
from .sources import SourceError, capture


class LiveCamera:
    def __init__(self, idle_seconds: float = 5.0):
        self.lock = Lock()
        self.session = None
        self.stack = ExitStack()
        self.idle_seconds = idle_seconds

    def start(self, index: int, config: DetectionConfig) -> dict:
        with self.lock:
            if self.session:
                raise SourceError("Another live view is using the camera. Stop it first.")
            if type(index) is not int or not 0 <= index <= 20:
                raise SourceError("Invalid camera index")
            try:
                device = self.stack.enter_context(capture(index))
                self.processor = Processor("monotonic", device.fps, config, device.assumed_fps)
                self.frames = device.frames()
                self.session = token_hex(16)
                self.generation = 0
                first = self._frame()
                meta = {
                    "source": "camera",
                    "width": self.width,
                    "height": self.height,
                    "fps": device.fps,
                    "seed": None,
                    "run_id": "memory",
                    "scene": "camera",
                    "status": "live",
                }
                names = {a: name for a, name in NAMES.items() if a in first["alg"]}
                Thread(target=self._monitor, args=(self.session,), daemon=True).start()
                return {
                    "token": self.session,
                    "meta": meta,
                    "names": names,
                    "frames": [first],
                    "metrics": {},
                    "failures": {},
                    "recoveries": [],
                }
            except BaseException:
                self._release()
                raise

    def _frame(self):
        image, t = next(self.frames)
        self.height, self.width = image.shape[:2]
        result = frame_record(self.processor.step(image, t))
        result["image"] = picture(image)
        result["generation"] = self.generation
        self.last = monotonic()
        return result

    def frame(self, session):
        with self.lock:
            if not self.session or session != self.session:
                raise SourceError("Camera session expired. Start another live view.")
            try:
                return {"frame": self._frame()}
            except BaseException:
                self._release()
                raise

    def reset(self, session: str) -> dict:
        """Discard target history and retain the live device and monotonic clock."""
        with self.lock:
            if not session or session != self.session:
                raise SourceError("Camera session expired. Start another live view.")
            self.processor.reset()
            self.generation += 1
            return {"generation": self.generation}

    def _monitor(self, session):
        from time import sleep

        while True:
            sleep(max(0.04, min(1.0, self.idle_seconds / 2)))
            with self.lock:
                if self.session != session:
                    return
                if monotonic() - self.last > self.idle_seconds:
                    self._release()
                    return

    def _release(self):
        self.stack.close()
        self.frames = None
        self.session = None

    def stop(self, session):
        with self.lock:
            if self.session and session == self.session:
                self._release()

    def close(self):
        with self.lock:
            self._release()
