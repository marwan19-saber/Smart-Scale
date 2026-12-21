from collections.abc import Callable
import logging
import threading
import time
from pathlib import Path
from typing import Literal, Optional
import cv2

from .camera import WebcamGrabber
from .classifier import BaseClassifier
from .config import CameraConfig, PipelineConfig
from .schemas import PredictionResult, ScaleEventPayload

logger = logging.getLogger("smart_scale.pipeline")

CALORIES_PER_100G: dict[str, float] = {
    "apple": 52.0,
    "banana": 89.0,
    "lemon": 29.0,
    "onion": 40.0,
    "potato": 77.0,
    "tomato": 18.0,
}


def compute_calories(label: Optional[str], weight_g: float) -> Optional[float]:
    if not label:
        return None
    kcal_per_100g = CALORIES_PER_100G.get(label.lower().strip())
    if kcal_per_100g is None:
        return None
    return round((kcal_per_100g * max(weight_g, 0.0)) / 100.0, 1)


class ScalePipeline:
    def __init__(
        self,
        camera: WebcamGrabber,
        classifier: BaseClassifier,
        camera_cfg: CameraConfig,
        pipeline_cfg: PipelineConfig,
    ):
        self._camera = camera
        self._classifier = classifier
        self._camera_cfg = camera_cfg
        self._pipeline_cfg = pipeline_cfg
        self._available_models: list[str] = []

        self._state_lock = threading.Lock()
        self._inference_lock = threading.Lock()
        self._on_update: Optional[Callable[[], None]] = None

        self._item_present: bool = False
        self._latest_weight_g: float = 0.0
        self._auto_detect_enabled: bool = True
        self._last_event: Optional[str] = None
        self._last_prediction: Optional[PredictionResult] = None

        if self._pipeline_cfg.save_debug_frames:
            Path(self._pipeline_cfg.debug_dir).mkdir(parents=True, exist_ok=True)

    def set_on_update(self, callback: Callable[[], None]) -> None:
        self._on_update = callback

    def _notify(self) -> None:
        if self._on_update is not None:
            self._on_update()

    def set_available_models(self, models: list[str]) -> None:
        with self._state_lock:
            self._available_models = list(models)

    def swap_classifier(self, new_classifier: BaseClassifier) -> str:
        with self._inference_lock:
            self._classifier = new_classifier
        name = new_classifier.model_name
        logger.info("Switched active model to '%s'", name)
        self._notify()
        return name

    def get_active_model_name(self) -> str:
        with self._state_lock:
            return self._classifier.model_name

    def set_auto_detect(self, enabled: bool) -> bool:
        with self._state_lock:
            self._auto_detect_enabled = enabled
        logger.info("Auto detection set to %s", enabled)
        self._notify()
        return enabled

    def record_prediction(self, result: PredictionResult) -> None:
        with self._state_lock:
            self._last_prediction = result
            self._last_event = "IMAGE_UPLOAD"
        self._notify()

    def reset_for_tare(self) -> None:
        with self._state_lock:
            self._item_present = False
            self._latest_weight_g = 0.0
            self._last_event = "TARE"
            self._last_prediction = None
        self._notify()

    def handle_scale_event(self, payload: ScaleEventPayload) -> Optional[PredictionResult]:
        if payload.event == "WEIGHT_UPDATE":
            with self._state_lock:
                self._latest_weight_g = payload.weight_g
                self._last_event = payload.event
            self._notify()
            return None

        logger.info("Received event=%s weight=%.2fg ts=%d", payload.event, payload.weight_g, payload.ts_ms)

        if payload.event == "ITEM_REMOVED":
            with self._state_lock:
                self._item_present = False
                self._latest_weight_g = 0.0
                self._last_event = payload.event
                self._last_prediction = None
            self._notify()
            return None

        if payload.event == "MANUAL_CAPTURE":
            with self._state_lock:
                self._last_event = payload.event
            self._notify()
            effective_weight = payload.weight_g if payload.weight_g > 0 else None
            return self.run_inference(weight_g=effective_weight, source="mqtt")

        with self._state_lock:
            self._item_present = True
            self._latest_weight_g = payload.weight_g
            self._last_event = payload.event
            should_detect = self._auto_detect_enabled
        self._notify()

        if not should_detect:
            logger.info("Auto detection disabled; skipping inference for ITEM_PLACED.")
            return None

        return self.run_inference(weight_g=payload.weight_g, source="mqtt")

    def run_inference(
        self,
        weight_g: Optional[float] = None,
        source: Literal["mqtt", "manual_ui"] = "manual_ui",
    ) -> Optional[PredictionResult]:
        if not self._inference_lock.acquire(blocking=False):
            logger.warning("Inference already running; skipping overlapping %s trigger.", source)
            return None

        try:
            frame = self._camera.get_latest_frame(self._camera_cfg.max_frame_age_sec)
            if frame is None:
                logger.warning("No fresh frame available from webcam.")
                return None

            with self._state_lock:
                effective_weight = weight_g if weight_g is not None else self._latest_weight_g

            t0 = time.perf_counter()
            label, confidence = self._classifier.predict(frame, effective_weight)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0

            saved_path = None
            if self._pipeline_cfg.save_debug_frames:
                filename = f"{int(time.time() * 1000)}_{source}_{label}.jpg"
                out_path = Path(self._pipeline_cfg.debug_dir) / filename
                cv2.imwrite(str(out_path), frame)
                saved_path = str(out_path)

            result = PredictionResult(
                label=label,
                confidence=confidence,
                weight_g=effective_weight,
                calories_kcal=compute_calories(label, effective_weight),
                model_name=self._classifier.model_name,
                inference_ms=round(elapsed_ms, 2),
                source=source,
                captured_at_epoch=time.time(),
                saved_frame_path=saved_path,
            )

            with self._state_lock:
                self._last_prediction = result
            self._notify()

            logger.info(
                "Prediction [%s]: label=%s conf=%.2f weight=%.2fg latency=%.1fms",
                source, label, confidence, effective_weight, elapsed_ms,
            )
            return result
        finally:
            self._inference_lock.release()

    def get_snapshot_state(self) -> dict:
        with self._state_lock:
            current_label = self._last_prediction.label if self._last_prediction is not None else None
            return {
                "item_present": self._item_present,
                "latest_weight_g": self._latest_weight_g,
                "current_calories_kcal": compute_calories(current_label, self._latest_weight_g),
                "auto_detect_enabled": self._auto_detect_enabled,
                "active_model": self._classifier.model_name,
                "available_models": list(self._available_models),
                "last_event": self._last_event,
                "last_prediction": self._last_prediction,
            }