#pragma once
#include <stdint.h>
#include "Weight_Event.h"
#include "Weight_out.h"

class ScaleFsm{
  public:
  ScaleFsm(float min_weight,
           float remove_weight,
           float tolerance,
           uint32_t stability_window_ms,
           float exit_tolerance = 4.0f,
           uint32_t remove_debounce_ms = 300);
  Weight_Event update(float weight , uint32_t time );
  void reset();
  float GetWeight() const;
  

  private:
  const float min_weight;
  const float remove_weight ; 
  const float tolerance ;
  const float exit_tolerance;
  const uint32_t stability_window_ms ;
  const uint32_t remove_debounce_ms;
  float minWindowWeight;
  float maxWindowWeight;
  float weightSum ;
  uint16_t sampleCount;
  float stableWeight;
  bool hasActiveItem;
  bool isRemoving;
  uint32_t removeStartMs;
  Weight_out currentState;
  uint32_t windowStartMs;

};