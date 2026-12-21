#pragma once
#include <stdint.h>
#include <WiFi.h>
#include <PubSubClient.h>
#include "Weight_Event.h"

class MqttClient {
public:
    using CommandCallback = void (*)(const char* cmd);

    MqttClient(const char* ssid,
               const char* password,
               const char* brokerIp,
               uint16_t brokerPort,
               const char* clientId,
               const char* eventTopic,
               uint32_t reconnectIntervalMs = 5000,
               const char* commandTopic = "scale/commands");

    void begin();
    void loop(uint32_t nowMs);
    bool isConnected();
    bool publishEvent(Weight_Event event, float weightGrams, uint32_t timestampMs);
    void setCommandCallback(CommandCallback cb);

private:
    const char* _ssid;
    const char* _password;
    const char* _brokerIp;
    const uint16_t _brokerPort;
    const char* _clientId;
    const char* _eventTopic;
    const char* _commandTopic;
    const uint32_t _reconnectIntervalMs;

    WiFiClient _wifiClient;
    PubSubClient _mqttClient;

    uint32_t _lastReconnectMs;
    bool _hasAttemptedConnect;
    CommandCallback _commandCallback = nullptr;

    static MqttClient* _instance;
    static void mqttCallbackTrampoline(char* topic, uint8_t* payload, unsigned int length);
    void handleIncomingMessage(const char* topic, const uint8_t* payload, unsigned int length);
    static const char* eventToString(Weight_Event event);
};