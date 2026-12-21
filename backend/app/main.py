import asyncio
from contextlib import asynccontextmanager
import logging
from pathlib import Path
import time
import cv2
import numpy as np
from fastapi import FastAPI, File, HTTPException, Request, Response, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from .camera import WebcamGrabber
from .classifier import create_classifier
from .config import ModelConfig, load_config
from .mqtt_listener import MqttListener
from .pipeline import ScalePipeline, compute_calories
from .realtime import ConnectionManager
from .schemas import AutoDetectRequest, PredictionResult, ScaleStatusResponse, SelectModelRequest

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)

logger = logging.getLogger("smart_scale.main")

cfg = load_config()
camera = WebcamGrabber(
    camera_index=cfg.camera.index,
    width=cfg.camera.width,
    height=cfg.camera.height,
    
)
classifier = create_classifier(cfg.model)
pipeline = ScalePipeline(
    camera=camera,
    classifier=classifier,
    camera_cfg=cfg.camera,
    pipeline_cfg=cfg.pipeline,
)
mqtt_listener = MqttListener(cfg.mqtt, on_event=pipeline.handle_scale_event)
ws_manager = ConnectionManager()


def build_status_payload() -> dict:
    state = pipeline.get_snapshot_state()
    status = ScaleStatusResponse(
        **state,
        mqtt_connected=mqtt_listener.is_connected,
        camera_ready=camera.is_ready(cfg.camera.max_frame_age_sec),
    )
    return status.model_dump()


def broadcast_status() -> None:
    ws_manager.broadcast_threadsafe(build_status_payload())


def list_available_models() -> list[str]:
    models_dir = Path(cfg.model.models_dir)
    if not models_dir.exists():
        return []
    return sorted(p.name for p in models_dir.glob("*.joblib") if p.is_file())


pipeline.set_available_models(list_available_models())
pipeline.set_on_update(broadcast_status)
mqtt_listener.set_on_status_change(broadcast_status)


@asynccontextmanager
async def lifespan(app: FastAPI):
    ws_manager.bind_loop(asyncio.get_running_loop())
    classifier.warmup()
    try:
        camera.start()
    except RuntimeError as exc:
        logger.error("Camera failed to start: %s (continuing without live camera)", exc)
    mqtt_listener.start()
    try:
        yield
    finally:
        mqtt_listener.stop()
        camera.stop()


app = FastAPI(title="Smart Scale Backend", lifespan=lifespan)

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
def serve_frontend():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/status", response_model=ScaleStatusResponse)
def get_status():
    return build_status_payload()


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws_manager.connect(ws)
    try:
        await ws.send_json(build_status_payload())
        while True:
            await ws.receive_text()
    except (WebSocketDisconnect, Exception):
        ws_manager.disconnect(ws)


@app.post("/capture/manual", response_model=PredictionResult)
def manual_capture():
    result = pipeline.run_inference(source="manual_ui")
    if result is None:
        raise HTTPException(
            status_code=503,
            detail="Camera not ready or inference already in progress.",
        )
    return result


@app.post("/scale/tare")
def tare_scale():
    mqtt_sent = mqtt_listener.publish_command("TARE")
    pipeline.reset_for_tare()
    return {
        "ok": True,
        "mqtt_sent": mqtt_sent,
        "detail": "Tare command sent to scale." if mqtt_sent else "Local state zeroed (MQTT offline).",
    }


@app.post("/settings/auto-detect")
def set_auto_detect(body: AutoDetectRequest):
    enabled = pipeline.set_auto_detect(body.enabled)
    return {"auto_detect_enabled": enabled}


@app.get("/models")
def get_models():
    models = list_available_models()
    pipeline.set_available_models(models)
    return {
        "active_model": pipeline.get_active_model_name(),
        "models": models,
    }


@app.post("/models/select")
def select_model(body: SelectModelRequest):
    models = list_available_models()
    pipeline.set_available_models(models)
    if body.model_name not in models:
        raise HTTPException(status_code=404, detail=f"Model '{body.model_name}' not found.")

    target_path = Path(cfg.model.models_dir) / body.model_name
    new_cfg = ModelConfig(
        type="sklearn",
        models_dir=cfg.model.models_dir,
        model_path=str(target_path),
        confidence_threshold=cfg.model.confidence_threshold,
    )
    try:
        new_classifier = create_classifier(new_cfg)
        new_classifier.warmup()
    except Exception as exc:
        logger.error("Could not load model '%s': %s", body.model_name, exc)
        raise HTTPException(status_code=400, detail=str(exc))

    active_name = pipeline.swap_classifier(new_classifier)
    return {
        "ok": True,
        "active_model": active_name,
        "models": models,
    }


@app.post("/predict/image")
async def predict_image(file: UploadFile = File(...), weight_g: float = 0.0):
    data = await file.read()
    arr = np.frombuffer(data, dtype=np.uint8)
    frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if frame is None:
        raise HTTPException(status_code=400, detail="Invalid image file.")

    t0 = time.perf_counter()
    label, confidence = await asyncio.to_thread(classifier.predict, frame, weight_g)
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    calories = compute_calories(label, weight_g)
    model_name = pipeline.get_active_model_name()
    result = PredictionResult(
        label=label,
        confidence=confidence,
        weight_g=weight_g,
        calories_kcal=calories,
        model_name=model_name,
        inference_ms=elapsed_ms,
        source="manual_ui",
        captured_at_epoch=time.time(),
    )
    pipeline.record_prediction(result)

    return {
        "label": label,
        "confidence": confidence,
        "weight_g": weight_g,
        "calories_kcal": calories,
        "model_name": model_name,
        "inference_ms": elapsed_ms,
        "captured_at_epoch": result.captured_at_epoch,
    }


@app.get("/camera/snapshot")
def camera_snapshot():
    frame = camera.get_latest_frame(cfg.camera.max_frame_age_sec)
    if frame is None:
        raise HTTPException(status_code=503, detail="No fresh frame available.")
    ok, encoded = cv2.imencode(".jpg", frame)
    if not ok:
        raise HTTPException(status_code=500, detail="Failed to encode frame.")
    return Response(content=encoded.tobytes(), media_type="image/jpeg")


async def _mjpeg_generator(request: Request, fps: int = 20):
    delay = 1.0 / max(fps, 1)
    while True:
        if await request.is_disconnected():
            break
        frame = camera.get_latest_frame(cfg.camera.max_frame_age_sec)
        if frame is not None:
            ok, encoded = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
            if ok:
                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n\r\n" + encoded.tobytes() + b"\r\n"
                )
        await asyncio.sleep(delay)


@app.get("/camera/stream")
async def camera_stream(request: Request):
    return StreamingResponse(
        _mjpeg_generator(request, fps=20),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )