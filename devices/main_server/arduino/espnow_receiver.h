#pragma once

// =============================================================================
// espnow_receiver.h — ESP-NOW Receiver for Rack Node Telemetry
// =============================================================================

#include <Arduino.h>
#include <WiFi.h>
#include <esp_now.h>
#include <string.h>
#include "config.h"

// Must match RackNodeData in rack_node.ino byte-for-byte (27 bytes packed)
typedef struct __attribute__((packed)) {
    float temp_in;
    float temp_out;
    bool  online;
    char  node_mac[18];
} RackNodeData;

static RackNodeData          _espnowLatestData = { -127.0f, -127.0f, false, "00:00:00:00:00:00" };
static volatile unsigned long _espnowLastRecvMs = 0;
static volatile bool          _espnowHasPacket  = false;
static volatile bool          _espnowNewLogPending = false;
static portMUX_TYPE           _espnowMux        = portMUX_INITIALIZER_UNLOCKED;

#if defined(ESP_ARDUINO_VERSION_MAJOR) && ESP_ARDUINO_VERSION_MAJOR >= 3
static void _onEspNowRecv(const esp_now_recv_info_t *info, const uint8_t *data, int len)
#else
static void _onEspNowRecv(const uint8_t *mac, const uint8_t *data, int len)
#endif
{
    (void)
#if defined(ESP_ARDUINO_VERSION_MAJOR) && ESP_ARDUINO_VERSION_MAJOR >= 3
        info;
#else
        mac;
#endif

    if (len != (int)sizeof(RackNodeData)) {
        return;
    }

    portENTER_CRITICAL(&_espnowMux);
    memcpy(&_espnowLatestData, data, sizeof(RackNodeData));
    _espnowLatestData.node_mac[sizeof(_espnowLatestData.node_mac) - 1] = '\0';
    _espnowLastRecvMs   = millis();
    _espnowHasPacket    = true;
    _espnowNewLogPending = true;
    portEXIT_CRITICAL(&_espnowMux);
}

inline bool espnowReceiverInit() {
    if (esp_now_init() != ESP_OK) {
        Serial.println("[ESP-NOW] ERROR: esp_now_init() failed!");
        return false;
    }

    esp_err_t cbStatus = esp_now_register_recv_cb(_onEspNowRecv);
    if (cbStatus != ESP_OK) {
        Serial.printf("[ESP-NOW] ERROR: esp_now_register_recv_cb() failed (0x%X)\n", cbStatus);
        return false;
    }

    Serial.printf("[ESP-NOW] Receiver initialized. Gateway MAC: %s | Wi-Fi CH: %d\n",
                  WiFi.macAddress().c_str(), WiFi.channel());
    return true;
}

inline void getLatestRackNodeData(RackNodeData &outData) {
    unsigned long lastRecvMs;
    bool hasPacket;
    bool logPending;

    portENTER_CRITICAL(&_espnowMux);
    memcpy(&outData, &_espnowLatestData, sizeof(RackNodeData));
    lastRecvMs          = _espnowLastRecvMs;
    hasPacket           = _espnowHasPacket;
    logPending          = _espnowNewLogPending;
    _espnowNewLogPending = false;
    portEXIT_CRITICAL(&_espnowMux);

    if (logPending) {
        Serial.printf("[ESP-NOW] RX from %s | temp_in=%.2f C | temp_out=%.2f C\n",
                      outData.node_mac, outData.temp_in, outData.temp_out);
    }

    bool timedOut = !hasPacket || ((millis() - lastRecvMs) > ESPNOW_TIMEOUT_MS);
    if (timedOut) {
        outData.online   = false;
        outData.temp_in  = -127.0f;
        outData.temp_out = -127.0f;
    }
}
