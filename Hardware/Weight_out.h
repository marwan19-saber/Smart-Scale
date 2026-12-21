#pragma once
#include <stdint.h>
enum class Weight_out : uint8_t {
    IDLE,
    STABILIZING,
    STABLE
};