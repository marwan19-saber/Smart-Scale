#include "ScaleFsm.h"
#include <cmath>

ScaleFsm::ScaleFsm(float min_weight,
                   float remove_weight,
                   float tolerance,
                   uint32_t stability_window_ms,
                   float exit_tolerance,
                   uint32_t remove_debounce_ms)
    : min_weight(min_weight),
      remove_weight(remove_weight),
      tolerance(tolerance),
      exit_tolerance(exit_tolerance >= tolerance ? exit_tolerance : tolerance),
      stability_window_ms(stability_window_ms),
      remove_debounce_ms(remove_debounce_ms) {
    reset();
}

void ScaleFsm::reset() {
    currentState = Weight_out::IDLE;
    windowStartMs = 0;
    minWindowWeight = 0.0f;
    maxWindowWeight = 0.0f;
    weightSum = 0.0f;
    sampleCount = 0;
    stableWeight = 0.0f;
    hasActiveItem = false;
    isRemoving = false;
    removeStartMs = 0;
}

float ScaleFsm::GetWeight() const {
    return stableWeight;
}

Weight_Event ScaleFsm::update(float weight, uint32_t time) {
    switch (currentState) {
        case Weight_out::IDLE:
            if (weight >= min_weight) {
                currentState = Weight_out::STABILIZING;
                windowStartMs = time;
                minWindowWeight = weight;
                maxWindowWeight = weight;
                weightSum = weight;
                sampleCount = 1;
                isRemoving = false;
            }
            break;

        case Weight_out::STABILIZING:
            if (weight < remove_weight) {
                if (!isRemoving) {
                    isRemoving = true;
                    removeStartMs = time;
                } else if ((time - removeStartMs) >= remove_debounce_ms) {
                    bool wasActive = hasActiveItem;
                    reset();
                    return wasActive ? Weight_Event::ITEM_REMOVED : Weight_Event::NONE;
                }
                break;
            }
            isRemoving = false;

            if (weight < minWindowWeight) {
                minWindowWeight = weight;
            }
            if (weight > maxWindowWeight) {
                maxWindowWeight = weight;
            }

            if ((maxWindowWeight - minWindowWeight) > tolerance) {
                windowStartMs = time;
                minWindowWeight = weight;
                maxWindowWeight = weight;
                weightSum = weight;
                sampleCount = 1;
            } else {
                weightSum += weight;
                sampleCount++;

                if ((time - windowStartMs) >= stability_window_ms) {
                    float newWeight = weightSum / static_cast<float>(sampleCount);
                    float prevStable = stableWeight;
                    stableWeight = newWeight;
                    currentState = Weight_out::STABLE;
                    if (!hasActiveItem) {
                        hasActiveItem = true;
                        return Weight_Event::ITEM_PLACED;
                    }
                    if (std::fabs(newWeight - prevStable) >= exit_tolerance) {
                        return Weight_Event::WEIGHT_UPDATE;
                    }
                }
            }
            break;

        case Weight_out::STABLE:
            if (weight < remove_weight) {
                if (!isRemoving) {
                    isRemoving = true;
                    removeStartMs = time;
                } else if ((time - removeStartMs) >= remove_debounce_ms) {
                    reset();
                    return Weight_Event::ITEM_REMOVED;
                }
                break;
            }
            isRemoving = false;

            if (std::fabs(weight - stableWeight) > exit_tolerance) {
                currentState = Weight_out::STABILIZING;
                windowStartMs = time;
                minWindowWeight = weight;
                maxWindowWeight = weight;
                weightSum = weight;
                sampleCount = 1;
            }
            break;
    }

    return Weight_Event::NONE;
}