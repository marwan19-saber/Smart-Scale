#pragma once
#include <stdint.h>

namespace Config {
    constexpr uint8_t  LOAD_CELL_DOUT     = 14;
    constexpr uint8_t  LOAD_CELL_SCK      = 13;
    constexpr uint32_t SERIAL_BAUD        = 115200;
    constexpr uint32_t HX711_TIMEOUT_MS   = 1000;
    constexpr float    CALIBRATION_FACTOR = 211.07f; 

    constexpr float    MIN_WEIGHT_G       = 20.0f;
    constexpr float    REMOVE_WEIGHT_G    = 10.0f;
    constexpr float    TOLERANCE_G        = 2.0f;
    constexpr float    STABLE_EXIT_TOL_G  = 4.0f;
    constexpr uint32_t STABILITY_MS       = 800;
    constexpr uint32_t REMOVE_DEBOUNCE_MS = 300;
    constexpr float    ZERO_DEADBAND_G    = 1.5f;

    // Signal filter (Median + Adaptive EMA)
    constexpr uint8_t  FILTER_WINDOW_SIZE      = 5;
    constexpr float    FILTER_EMA_ALPHA_SLOW   = 0.15f;
    constexpr float    FILTER_EMA_ALPHA_FAST   = 0.55f;
    constexpr float    FILTER_FAST_THRESHOLD_G = 5.0f;

    constexpr const char* WIFI_SSID       = "Galaxy A05s 0454";
    constexpr const char* WIFI_PASSWORD   = "00000000";
    constexpr const char* BROKER_IP       = "10.61.33.232";
    constexpr uint16_t    BROKER_PORT     = 1883;
    constexpr const char* CLIENT_ID       = "esp32-smart-scale-01";
    constexpr const char* EVENT_TOPIC     = "scale/events";
    constexpr const char* COMMAND_TOPIC   = "scale/commands";
    constexpr uint32_t    RECONNECT_MS    = 5000;

    // Debug
    constexpr bool     PRINT_LIVE_WEIGHT  = true;
    constexpr uint32_t PRINT_INTERVAL_MS  = 500;
}