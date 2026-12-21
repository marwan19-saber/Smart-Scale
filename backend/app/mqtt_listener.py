from collections.abc import Callable
import json
import logging
from typing import Any, Optional
import paho.mqtt.client as mqtt
from pydantic import ValidationError

from .config import MqttConfig
from .schemas import ScaleEventPayload

logger = logging.getLogger("smart_scale.mqtt")


class MqttListener:
    def __init__(self, cfg: MqttConfig, on_event: Callable[[ScaleEventPayload], Any]):
        self._cfg = cfg
        self._on_event = on_event
        self._on_status_change: Optional[Callable[[], None]] = None
        self._connected = False

        self._client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2, # pyright: ignore[reportPrivateImportUsage]
            client_id=cfg.client_id,
        )
        self._client.reconnect_delay_set(min_delay=1, max_delay=10)
        self._client.on_connect = self._handle_connect
        self._client.on_disconnect = self._handle_disconnect
        self._client.on_message = self._handle_message

    def set_on_status_change(self, callback: Callable[[], None]) -> None:
        self._on_status_change = callback

    def _notify_status(self) -> None:
        if self._on_status_change is not None:
            self._on_status_change()

    def start(self) -> None:
        self._client.connect_async(
            self._cfg.broker_host,
            self._cfg.broker_port,
            keepalive=self._cfg.keepalive_sec,
        )
        self._client.loop_start()

    def stop(self) -> None:
        try:
            self._client.disconnect()
        except Exception:
            pass
        self._client.loop_stop()

    def publish_command(self, command: str) -> bool:
        if not self._connected:
            logger.warning("Cannot publish command '%s': MQTT not connected.", command)
            return False
        info = self._client.publish(self._cfg.command_topic, command)
        ok = info.rc == mqtt.MQTT_ERR_SUCCESS
        logger.info("Published command '%s' to '%s' (ok=%s)", command, self._cfg.command_topic, ok)
        return ok

    @property
    def is_connected(self) -> bool:
        return self._connected

    def _handle_connect(self, client, userdata, flags, reason_code, properties) -> None:
        if reason_code == 0:
            self._connected = True
            client.subscribe(self._cfg.event_topic)
            logger.info("Connected to MQTT broker and subscribed to '%s'", self._cfg.event_topic)
            self._notify_status()
        else:
            logger.error("MQTT connection failed with reason_code=%s", reason_code)

    def _handle_disconnect(self, client, userdata, disconnect_flags, reason_code, properties) -> None:
        self._connected = False
        logger.warning("Disconnected from MQTT broker (rc=%s)", reason_code)
        self._notify_status()

    def _handle_message(self, client, userdata, msg: mqtt.MQTTMessage) -> None:
        try:
            raw = json.loads(msg.payload.decode("utf-8"))
            payload = ScaleEventPayload(**raw)
        except (UnicodeDecodeError, json.JSONDecodeError, ValidationError) as exc:
            logger.error("Invalid MQTT payload on %s: %s", msg.topic, exc)
            return

        try:
            self._on_event(payload)
        except Exception:
            logger.exception("Error while handling MQTT event '%s'", payload.event)