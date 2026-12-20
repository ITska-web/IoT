#pragma once

// =============================================================================
// sensors.h — Room DHT11 + 220V Mains Voltage Detection with Debounce
// =============================================================================

#include <Arduino.h>
#include <DHT.h>
#include "config.h"

static DHT           _dht(PIN_DHT11, DHT11);
static float         _roomTemp              = -127.0f;
static float         _roomHumidity          = -1.0f;
static unsigned long _lastDhtReadMs         = 0;

static bool          _power220v             = true;
static bool          _rawPowerLast          = true;
static unsigned long _powerChangeStartMs    = 0;
static bool          _emergencyPending      = false;

static inline bool _readPowerStateOnce() {
    // Use eFuse-calibrated millivolt ADC reading on ESP32-C3
    uint32_t adcMv = analogReadMilliVolts(PIN_VOLTAGE_SENSOR);
    float voltage  = (adcMv / 1000.0f) * VOLTAGE_DIVIDER_RATIO;
    return voltage >= VOLTAGE_220V_THRESHOLD;
}

inline void sensorsInit() {
    _dht.begin();
    pinMode(PIN_VOLTAGE_SENSOR, INPUT);
    analogReadResolution(12);

    _power220v    = _readPowerStateOnce();
    _rawPowerLast = _power220v;

    Serial.printf("[SENSORS] DHT11 on GPIO%d | Voltage ADC on GPIO%d (initial 220V=%s)\n",
                  PIN_DHT11, PIN_VOLTAGE_SENSOR, _power220v ? "ON" : "OFF");
}

inline void sensorsUpdate() {
    unsigned long now = millis();

    // 1. DHT11 polling (strictly >= 2000 ms interval)
    if (now - _lastDhtReadMs >= DHT_READ_INTERVAL_MS || _lastDhtReadMs == 0) {
        _lastDhtReadMs = now;
        float t = _dht.readTemperature();
        float h = _dht.readHumidity();

        if (!isnan(t) && !isinf(t)) {
            _roomTemp = t;
        }
        if (!isnan(h) && !isinf(h)) {
            _roomHumidity = h;
        }
        if (isnan(t) || isnan(h)) {
            Serial.println("[SENSORS] WARNING: DHT11 read failed (keeping last valid reading)");
        }
    }

    // 2. 220V voltage sensor with 500 ms debounce
    bool rawPower = _readPowerStateOnce();
    if (rawPower != _rawPowerLast) {
        _rawPowerLast       = rawPower;
        _powerChangeStartMs = now;
    } else if (rawPower != _power220v && (now - _powerChangeStartMs >= EMERGENCY_DEBOUNCE_MS)) {
        bool prevPower = _power220v;
        _power220v     = rawPower;
        Serial.printf("[SENSORS] 220V power state changed: %s -> %s\n",
                      prevPower ? "ON" : "OFF", _power220v ? "ON" : "OFF");

        if (prevPower && !_power220v) {
            _emergencyPending = true;
        }
    }
}

inline bool checkAndClearEmergency() {
    if (_emergencyPending) {
        _emergencyPending = false;
        return true;
    }
    return false;
}

inline float getRoomTemp() {
    return _roomTemp;
}

inline float getRoomHumidity() {
    return _roomHumidity;
}

inline bool isPower220v() {
    return _power220v;
}
