#include "MqttClient.h"
#include <cstdio>
#include <cstring>

MqttClient* MqttClient::_instance = nullptr;

MqttClient::MqttClient(const char* ssid,
                       const char* password,
                       const char* brokerIp,
                       uint16_t brokerPort,
                       const char* clientId,
                       const char* eventTopic,
                       uint32_t reconnectIntervalMs,
                       const char* commandTopic)
    : _ssid(ssid),
      _password(password),
      _brokerIp(brokerIp),
      _brokerPort(brokerPort),
      _clientId(clientId),
      _eventTopic(eventTopic),
      _commandTopic(commandTopic),
      _reconnectIntervalMs(reconnectIntervalMs),
      _mqttClient(_wifiClient),
      _lastReconnectMs(0),
      _hasAttemptedConnect(false) {
    _instance = this;
}

void MqttClient::setCommandCallback(CommandCallback cb) {
    _commandCallback = cb;
}

void MqttClient::mqttCallbackTrampoline(char* topic, uint8_t* payload, unsigned int length) {
    if (_instance != nullptr) {
        _instance->handleIncomingMessage(topic, payload, length);
    }
}

void MqttClient::handleIncomingMessage(const char* topic, const uint8_t* payload, unsigned int length) {
    if (_commandCallback == nullptr || std::strcmp(topic, _commandTopic) != 0) {
        return;
    }
    char cmd[32];
    unsigned int copyLen = length < (sizeof(cmd) - 1) ? length : (sizeof(cmd) - 1);
    std::memcpy(cmd, payload, copyLen);
    cmd[copyLen] = '\0';
    _commandCallback(cmd);
}

void MqttClient::begin() {
    WiFi.persistent(false);
    WiFi.disconnect(true, true);
    delay(100);
    WiFi.mode(WIFI_STA);
    WiFi.setSleep(false);
    WiFi.setAutoReconnect(true);
    WiFi.begin(_ssid, _password);

    _mqttClient.setServer(_brokerIp, _brokerPort);
    _mqttClient.setSocketTimeout(2);
    _mqttClient.setCallback(MqttClient::mqttCallbackTrampoline);
}

void MqttClient::loop(uint32_t nowMs) {
    if (WiFi.status() != WL_CONNECTED) {
        if ((nowMs - _lastReconnectMs) >= _reconnectIntervalMs) {
            _lastReconnectMs = nowMs;
            Serial.printf("[WIFI] Connecting to '%s'... status=%d\n", _ssid, WiFi.status());
            if (WiFi.status() == WL_IDLE_STATUS || WiFi.status() == WL_CONNECT_FAILED ||
                WiFi.status() == WL_NO_SSID_AVAIL) {
                WiFi.reconnect();
            }
        }
        return;
    }

    if (!_mqttClient.connected()) {
        if (!_hasAttemptedConnect || (nowMs - _lastReconnectMs) >= _reconnectIntervalMs) {
            _lastReconnectMs = nowMs;
            _hasAttemptedConnect = true;
            if (_mqttClient.connect(_clientId)) {
                _mqttClient.subscribe(_commandTopic);
                Serial.printf("[MQTT] Subscribed to %s\n", _commandTopic);
            } else {
                Serial.printf("[MQTT] Connect failed, rc=%d (ESP IP=%s)\n",
                              _mqttClient.state(),
                              WiFi.localIP().toString().c_str());
            }
        }
        return;
    }

    _mqttClient.loop();
}


bool MqttClient::isConnected() {
    return (WiFi.status() == WL_CONNECTED) && _mqttClient.connected();
}

bool MqttClient::publishEvent(Weight_Event event, float weightGrams, uint32_t timestampMs) {
    if (!isConnected() || event == Weight_Event::NONE) {
        return false;
    }

    const char* eventStr = eventToString(event);
    if (eventStr == nullptr) {
        return false;
    }

    char payload[96];
    std::snprintf(payload,
                  sizeof(payload),
                  "{\"event\":\"%s\",\"weight_g\":%.2f,\"ts_ms\":%lu}",
                  eventStr,
                  weightGrams,
                  static_cast<unsigned long>(timestampMs));
    bool success = _mqttClient.publish(_eventTopic, payload);

    Serial.printf("[MQTT] Topic: %s\n", _eventTopic);
    Serial.printf("[MQTT] Payload: %s | Result: %s\n",
                payload,
                success ? "SUCCESS" : "FAILED");

    return success;
}

const char* MqttClient::eventToString(Weight_Event event) {
    switch (event) {
        case Weight_Event::ITEM_PLACED:
            return "ITEM_PLACED";
        case Weight_Event::ITEM_REMOVED:
            return "ITEM_REMOVED";
        case Weight_Event::WEIGHT_UPDATE:
            return "WEIGHT_UPDATE";
        default:
            return nullptr;
    }
}