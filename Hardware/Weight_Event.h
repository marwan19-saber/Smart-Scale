#pragma once
#include <stdint.h>
enum class Weight_Event : uint8_t {
    NONE,
    ITEM_PLACED,
    ITEM_REMOVED,
    WEIGHT_UPDATE
};