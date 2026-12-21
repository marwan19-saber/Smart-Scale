#include <Arduino.h>
#include <cmath>
#include "ScaleDriver.h"
#include "Config.h"

ScaleDriver::ScaleDriver(uint8_t doutPin, uint8_t sckPin, float calFactor)
    : _doutPin(doutPin),
      _sckPin(sckPin),
      _calFactor(calFactor != 0.0f ? calFactor : 1.0f) {}

void ScaleDriver::resetFilter() {
    for (uint8_t i = 0; i < FILTER_WINDOW; i++) {
        _medianBuf[i] = 0.0f;
    }
    _bufIdx = 0;
    _bufCount = 0;
    _emaValue = 0.0f;
    _emaInitialized = false;
    _lastRawGrams = 0.0f;
}

float ScaleDriver::applyFilter(float rawGrams) {
    _medianBuf[_bufIdx] = rawGrams;
    _bufIdx = static_cast<uint8_t>((_bufIdx + 1) % FILTER_WINDOW);
    if (_bufCount < FILTER_WINDOW) {
        _bufCount++;
    }

    float sorted[FILTER_WINDOW];
    for (uint8_t i = 0; i < _bufCount; i++) {
        sorted[i] = _medianBuf[i];
    }
    for (uint8_t i = 1; i < _bufCount; i++) {
        float key = sorted[i];
        int8_t j = static_cast<int8_t>(i - 1);
        while (j >= 0 && sorted[j] > key) {
            sorted[j + 1] = sorted[j];
            j--;
        }
        sorted[j + 1] = key;
    }
    float median = sorted[_bufCount / 2];

    if (!_emaInitialized) {
        _emaValue = median;
        _emaInitialized = true;
    } else {
        float alpha = (std::fabs(median - _emaValue) > Config::FILTER_FAST_THRESHOLD_G)
                          ? Config::FILTER_EMA_ALPHA_FAST
                          : Config::FILTER_EMA_ALPHA_SLOW;
        _emaValue = alpha * median + (1.0f - alpha) * _emaValue;
    }

    return (std::fabs(_emaValue) < Config::ZERO_DEADBAND_G) ? 0.0f : _emaValue;
}

bool ScaleDriver::begin(uint32_t timeoutMs) {
    _scale.begin(_doutPin, _sckPin);

    if (!_scale.wait_ready_timeout(timeoutMs, 10)) {
        _isInitialized = false;
        return false;
    }

    _scale.set_scale(_calFactor);
    _scale.tare(10);
    resetFilter();
    _isInitialized = true;
    return true;
}

bool ScaleDriver::tare(uint8_t samples) {
    if (!_isInitialized || samples == 0) {
        return false;
    }
    if (!_scale.wait_ready_timeout(1000, 10)) {
        return false;
    }
    _scale.tare(samples);
    resetFilter();
    return true;
}

bool ScaleDriver::readGramsNonBlocking(float& outGrams) {
    if (!_isInitialized || !_scale.is_ready()) {
        return false;
    }
    _lastRawGrams = _scale.get_units(1);
    outGrams = applyFilter(_lastRawGrams);
    return true;
}

bool ScaleDriver::readRawNonBlocking(int32_t& outRaw) {
    if (!_isInitialized || !_scale.is_ready()) {
        return false;
    }
    outRaw = static_cast<int32_t>(_scale.read());
    return true;
}