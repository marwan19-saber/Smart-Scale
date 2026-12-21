from typing import Literal, Optional
from pydantic import BaseModel


class ScaleEventPayload(BaseModel):
    event: Literal["ITEM_PLACED", "ITEM_REMOVED", "WEIGHT_UPDATE", "MANUAL_CAPTURE"]
    weight_g: float
    ts_ms: int


class PredictionResult(BaseModel):
    label: str
    confidence: float
    weight_g: float
    calories_kcal: Optional[float] = None
    model_name: Optional[str] = None
    inference_ms: float
    source: Literal["mqtt", "manual_ui"]
    captured_at_epoch: float
    saved_frame_path: Optional[str] = None


class AutoDetectRequest(BaseModel):
    enabled: bool


class SelectModelRequest(BaseModel):
    model_name: str


class ScaleStatusResponse(BaseModel):
    item_present: bool
    latest_weight_g: float
    current_calories_kcal: Optional[float] = None
    auto_detect_enabled: bool = True
    active_model: str = ""
    available_models: list[str] = []
    last_event: Optional[str]
    mqtt_connected: bool
    camera_ready: bool
    last_prediction: Optional[PredictionResult]