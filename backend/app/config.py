from dataclasses import dataclass, field
from pathlib import Path
import yaml

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _resolve_backend_path(raw_path: str) -> str:
    p = Path(raw_path)
    return str(p if p.is_absolute() else (BACKEND_DIR / p))


@dataclass(frozen=True)
class MqttConfig:
    broker_host: str = "localhost"
    broker_port: int = 1883
    client_id: str = "smart-scale"
    event_topic: str = "scale/events"
    command_topic: str = "scale/commands"
    keepalive_sec: int = 60


@dataclass(frozen=True)
class CameraConfig:
    index: int = 2
    width: int = 640
    height: int = 480
    max_frame_age_sec: float = 1.0


@dataclass(frozen=True)
class PipelineConfig:
    save_debug_frames: bool = False
    debug_dir: str = "captures"


@dataclass(frozen=True)
class ModelConfig:
    type: str = "dummy"
    models_dir: str = "models"
    model_path: str = "models/smart_scale_svm_inference.joblib"
    confidence_threshold: float = 0.60


@dataclass(frozen=True)
class AppConfig:
    mqtt: MqttConfig = field(default_factory=MqttConfig)
    camera: CameraConfig = field(default_factory=CameraConfig)
    pipeline: PipelineConfig = field(default_factory=PipelineConfig)
    model: ModelConfig = field(default_factory=ModelConfig)


def load_config(path: str | Path | None = None) -> AppConfig:
    cfg_path = Path(path) if path is not None else (BACKEND_DIR / "config.yaml")
    if not cfg_path.is_absolute():
        cfg_path = BACKEND_DIR / cfg_path

    with open(cfg_path, "r", encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}

    pipeline_raw = dict(raw.get("pipeline", {}) or {})
    if "debug_dir" in pipeline_raw:
        pipeline_raw["debug_dir"] = _resolve_backend_path(pipeline_raw["debug_dir"])

    model_raw = dict(raw.get("model", {}) or {})
    if "models_dir" in model_raw:
        model_raw["models_dir"] = _resolve_backend_path(model_raw["models_dir"])
    else:
        model_raw["models_dir"] = _resolve_backend_path("models")
    if "model_path" in model_raw:
        model_raw["model_path"] = _resolve_backend_path(model_raw["model_path"])

    return AppConfig(
        mqtt=MqttConfig(**(raw.get("mqtt", {}) or {})),
        camera=CameraConfig(**(raw.get("camera", {}) or {})),
        pipeline=PipelineConfig(**pipeline_raw),
        model=ModelConfig(**model_raw),
    )
