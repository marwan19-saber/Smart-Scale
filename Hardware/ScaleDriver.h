#pragma once
#include <stdint.h>
#include "HX711.h"
#include "Config.h"

class ScaleDriver {
public:
    ScaleDriver(uint8_t doutPin, uint8_t sckPin, float calFactor);

    bool begin(uint32_t timeoutMs = 1000);
    bool tare(uint8_t samples = 10);
    bool readGramsNonBlocking(float& outGrams);
    bool readRawNonBlocking(int32_t& outRaw);
    float getLastRawGrams() const { return _lastRawGrams; }
    void resetFilter();

private:
    float applyFilter(float rawGrams);

    static constexpr uint8_t FILTER_WINDOW = Config::FILTER_WINDOW_SIZE;
    HX711 _scale;
    const uint8_t _doutPin;
    const uint8_t _sckPin;
    const float _calFactor;
    bool _isInitialized = false;

    float _medianBuf[FILTER_WINDOW] = {0.0f};
    uint8_t _bufIdx = 0;
    uint8_t _bufCount = 0;
    float _emaValue = 0.0f;
    bool _emaInitialized = false;
    float _lastRawGrams = 0.0f;
};