#include <Arduino.h>
#include "Config.h"
#include "ScaleDriver.h"
#include "ScaleFsm.h"
#include "MqttClient.h"

ScaleDriver scale(
    Config::LOAD_CELL_DOUT,
    Config::LOAD_CELL_SCK,
    Config::CALIBRATION_FACTOR
);

ScaleFsm fsm(
    Config::MIN_WEIGHT_G,
    Config::REMOVE_WEIGHT_G,
    Config::TOLERANCE_G,
    Config::STABILITY_MS,
    Config::STABLE_EXIT_TOL_G,
    Config::REMOVE_DEBOUNCE_MS
);

MqttClient mqtt(
    Config::WIFI_SSID,
    Config::WIFI_PASSWORD,
    Config::BROKER_IP,
    Config::BROKER_PORT,
    Config::CLIENT_ID,
    Config::EVENT_TOPIC,
    Config::RECONNECT_MS,
    Config::COMMAND_TOPIC
);

void handleMqttCommand(const char* cmd) {
    if (strcmp(cmd, "TARE") == 0) {
        Serial.println("[MQTT CMD] Taring scale... Keep pan empty.");
        if (scale.tare(10)) {
            fsm.reset();
            Serial.println("[OK] Tare done.");
        } else {
            Serial.println("[ERR] Tare failed (HX711 not ready).");
        }
    }
}

bool scaleReady = false;
bool lastMqttConnected = false;
uint32_t lastPrintMs = 0;
void handleSerialCommands() {
    while (Serial.available() > 0) {
        char cmd = static_cast<char>(Serial.read());
        if (cmd == 't' || cmd == 'T') {
            Serial.println("[CMD] Taring scale... Keep pan empty.");
            if (scale.tare(10)) {
                fsm.reset();
                Serial.println("[OK] Tare done.");
            } else {
                Serial.println("[ERR] Tare failed (HX711 not ready).");
            }
        } else if (cmd == 'p' || cmd == 'P') {
            bool sent = mqtt.publishEvent(Weight_Event::ITEM_PLACED, 250.0f, millis());
            Serial.printf("[SIM] ITEM_PLACED (250.00 g) | mqtt=%s\n", sent ? "SENT" : "FAILED");
        } else if (cmd == 'r' || cmd == 'R') {
            bool sent = mqtt.publishEvent(Weight_Event::ITEM_REMOVED, 0.0f, millis());
            Serial.printf("[SIM] ITEM_REMOVED | mqtt=%s\n", sent ? "SENT" : "FAILED");
        }
    }
}

void setup() {
    Serial.begin(Config::SERIAL_BAUD);
    delay(200);
    Serial.println("\n=== Smart Scale Booting ===");

    Serial.println("[INIT] Initializing HX711 (keep pan empty)...");
    scaleReady = scale.begin(Config::HX711_TIMEOUT_MS);
    if (scaleReady) {
        Serial.println("[OK] HX711 ready & tared.");
    } else {
        Serial.println("[ERR] HX711 not detected! Check DOUT/SCK wiring and power.");
    }

    Serial.println("[INIT] Starting WiFi & MQTT...");
    mqtt.setCommandCallback(handleMqttCommand);
    mqtt.begin();
}

void loop() {
    uint32_t now = millis();

    mqtt.loop(now);

    bool connected = mqtt.isConnected();
    if (connected != lastMqttConnected) {
        lastMqttConnected = connected;
        Serial.println(connected ? "[MQTT] Connected to broker." : "[MQTT] Disconnected.");
    }

    handleSerialCommands();

    if (!scaleReady) {
        return;
    }

    float grams = 0.0f;
    if (scale.readGramsNonBlocking(grams)) {
        if (Config::PRINT_LIVE_WEIGHT && (now - lastPrintMs) >= Config::PRINT_INTERVAL_MS) {
            lastPrintMs = now;
            Serial.printf("[LIVE] weight: %.2f g (raw: %.2f g)\n", grams, scale.getLastRawGrams());
        }

        Weight_Event ev = fsm.update(grams, now);

        if (ev == Weight_Event::ITEM_PLACED) {
            float stableGrams = fsm.GetWeight();
            bool sent = mqtt.publishEvent(ev, stableGrams, now);
            Serial.printf("[EVENT] ITEM_PLACED | weight=%.2f g | mqtt=%s\n",
                          stableGrams, sent ? "SENT" : "FAILED");
        } else if (ev == Weight_Event::WEIGHT_UPDATE) {
            float stableGrams = fsm.GetWeight();
            bool sent = mqtt.publishEvent(ev, stableGrams, now);
            Serial.printf("[EVENT] WEIGHT_UPDATE | weight=%.2f g | mqtt=%s\n",
                          stableGrams, sent ? "SENT" : "FAILED");
        } else if (ev == Weight_Event::ITEM_REMOVED) {
            bool sent = mqtt.publishEvent(ev, 0.0f, now);
            Serial.printf("[EVENT] ITEM_REMOVED | mqtt=%s\n",
                          sent ? "SENT" : "FAILED");
        }
    }
}