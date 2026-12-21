import threading
import time
from typing import Optional
import cv2
import numpy as np


class WebcamGrabber:
    def __init__(self, camera_index: int = 0, width: int = 640, height: int = 480):
        self._camera_index = camera_index
        self._width = width
        self._height = height

        self._cap: Optional[cv2.VideoCapture] = None
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None

        self._latest_frame: Optional[np.ndarray] = None
        self._last_frame_ts: float = 0.0

    def start(self) -> None:
        self._cap = cv2.VideoCapture(self._camera_index, cv2.CAP_MSMF)
        if not self._cap.isOpened():
            self._cap.release()
            self._cap = cv2.VideoCapture(self._camera_index, cv2.CAP_DSHOW)
        if not self._cap.isOpened():
            self._cap.release()
            self._cap = None
            raise RuntimeError(f"Cannot open webcam at index {self._camera_index}")

        self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, self._width)
        self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self._height)
        self._cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        self._stop_event.clear()
        self._thread = threading.Thread(target=self._capture_loop, daemon=True)
        self._thread.start()

    def _capture_loop(self) -> None:
        while not self._stop_event.is_set():
            ret, frame = self._cap.read() # type: ignore
            if ret:
                with self._lock:
                    self._latest_frame = frame
                    self._last_frame_ts = time.monotonic()
            else:
                time.sleep(0.01)

    def get_latest_frame(self, max_age_sec: float = 1.0) -> Optional[np.ndarray]:
        with self._lock:
            if self._latest_frame is None:
                return None
            if (time.monotonic() - self._last_frame_ts) > max_age_sec:
                return None
            return self._latest_frame.copy()

    def is_ready(self, max_age_sec: float = 1.0) -> bool:
        with self._lock:
            return (
                self._latest_frame is not None
                and (time.monotonic() - self._last_frame_ts) <= max_age_sec
            )

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
        if self._cap is not None:
            self._cap.release()