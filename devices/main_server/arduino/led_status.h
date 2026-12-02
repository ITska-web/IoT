#pragma once

// =============================================================================
// led_status.h — Non-blocking status LED controller (GPIO8, active-LOW)
// =============================================================================

#include <Arduino.h>
#include "config.h"

enum LedMode {
    LED_MODE_OFF = 0,
    LED_MODE_FAST_BLINK,   // Connecting / Captive Portal / Syncing
    LED_MODE_SLOW_BLINK,   // Normal operation
    LED_MODE_SOLID,        // Error or 220V power outage
    LED_MODE_DOUBLE_FLASH  // One-shot double flash (returns to previous mode)
};

static LedMode       _ledMode         = LED_MODE_OFF;
static LedMode       _ledPrevMode     = LED_MODE_SLOW_BLINK;
static bool          _ledIsOn         = false;
static unsigned long _ledLastToggleMs = 0;
static uint8_t       _ledFlashStep    = 0;

static inline void _ledWrite(bool on) {
    // ESP32-C3 SuperMini onboard LED is active-LOW
    digitalWrite(PIN_LED, on ? LOW : HIGH);
    _ledIsOn = on;
}

inline void ledInit() {
    pinMode(PIN_LED, OUTPUT);
    _ledWrite(false);
    Serial.printf("[LED] Initialized on GPIO%d (active-LOW)\n", PIN_LED);
}

inline void ledSetMode(LedMode mode) {
    if (mode == LED_MODE_DOUBLE_FLASH) {
        if (_ledMode != LED_MODE_DOUBLE_FLASH) {
            _ledPrevMode = _ledMode;
        }
        _ledMode         = LED_MODE_DOUBLE_FLASH;
        _ledFlashStep    = 0;
        _ledLastToggleMs = millis();
        _ledWrite(true);
        return;
    }

    if (_ledMode == mode) {
        return;
    }

    _ledMode         = mode;
    _ledLastToggleMs = millis();

    switch (mode) {
        case LED_MODE_OFF:
            _ledWrite(false);
            break;
        case LED_MODE_SOLID:
            _ledWrite(true);
            break;
        case LED_MODE_FAST_BLINK:
        case LED_MODE_SLOW_BLINK:
            _ledWrite(true);
            break;
        default:
            break;
    }
}

inline void ledUpdate() {
    unsigned long now = millis();

    switch (_ledMode) {
        case LED_MODE_OFF:
        case LED_MODE_SOLID:
            break;

        case LED_MODE_FAST_BLINK:
            if (now - _ledLastToggleMs >= 150) {
                _ledLastToggleMs = now;
                _ledWrite(!_ledIsOn);
            }
            break;

        case LED_MODE_SLOW_BLINK:
            if (now - _ledLastToggleMs >= 1000) {
                _ledLastToggleMs = now;
                _ledWrite(!_ledIsOn);
            }
            break;

        case LED_MODE_DOUBLE_FLASH:
            if (now - _ledLastToggleMs >= 90) {
                _ledLastToggleMs = now;
                _ledFlashStep++;
                if (_ledFlashStep == 1 || _ledFlashStep == 3) {
                    _ledWrite(false);
                } else if (_ledFlashStep == 2) {
                    _ledWrite(true);
                } else {
                    ledSetMode(_ledPrevMode);
                }
            }
            break;
    }
}
