#pragma once

// =============================================================================
// http_client.h — Backend REST Client (POST /api/sync & POST /api/telemetry)
// =============================================================================

#include <Arduino.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <math.h>
#include "config.h"
#include "wifi_manager.h"
#include "espnow_receiver.h"
#include "pinger.h"

static bool          _backendSynced  = false;
static unsigned long _sendIntervalMs = DEFAULT_SEND_INTERVAL_MS;
static String        _pingTargetIp   = "";

inline bool isBackendSynced() {
    return _backendSynced;
}

inline unsigned long getSendIntervalMs() {
    return _sendIntervalMs;
}

inline String getPingTargetIp() {
    return _pingTargetIp;
}

static inline float _sanitizeFloat(float val, float fallback) {
    return (isnan(val) || isinf(val)) ? fallback : val;
}

inline bool sendApiSync() {
    if (!wifiIsConnected()) {
        Serial.println("[HTTP] /api/sync skipped: Wi-Fi disconnected.");
        return false;
    }

    String url = getBackendUrl() + "/api/sync";

    JsonDocument reqDoc;
    reqDoc["event"]        = "gateway_sync";
    reqDoc["gateway_mac"]  = WiFi.macAddress();
    reqDoc["gateway_ip"]   = WiFi.localIP().toString();
    reqDoc["gateway_rssi"] = WiFi.RSSI();

    String body;
    serializeJson(reqDoc, body);

    HTTPClient http;
    http.setTimeout(5000);
    if (!http.begin(url)) {
        Serial.printf("[HTTP] Failed to initialize client for %s\n", url.c_str());
        return false;
    }
    http.addHeader("Content-Type", "application/json");

    Serial.printf("[HTTP] POST %s -> %s\n", url.c_str(), body.c_str());
    int code = http.POST(body);
    String resp = http.getString();
    http.end();

    if (code < 200 || code >= 300) {
        Serial.printf("[HTTP] /api/sync failed with code %d: %s\n", code, resp.c_str());
        return false;
    }

    JsonDocument respDoc;
    DeserializationError err = deserializeJson(respDoc, resp);
    if (err) {
        Serial.printf("[HTTP] JSON parse error on /api/sync: %s\n", err.c_str());
        return false;
    }

    int intervalS = respDoc["interval_s"] | 10;
    if (intervalS >= 2 && intervalS <= 300) {
        _sendIntervalMs = (unsigned long)intervalS * 1000UL;
    }

    const char *target = respDoc["ping_target_ip"] | "";
    _pingTargetIp = String(target);
    _backendSynced = true;

    Serial.printf("[HTTP] Synced! interval_s=%lu ms | ping_target_ip=%s\n",
                  _sendIntervalMs, _pingTargetIp.c_str());
    return true;
}

inline bool sendApiTelemetry(
    bool emergency,
    const RackNodeData &rackData,
    float roomTemp,
    float roomHumidity,
    bool power220v,
    const TriplePingResults &pings
) {
    if (!wifiIsConnected()) {
        Serial.println("[HTTP] /api/telemetry skipped: Wi-Fi disconnected.");
        return false;
    }

    String url = getBackendUrl() + "/api/telemetry";

    JsonDocument reqDoc;
    reqDoc["gateway_mac"]   = WiFi.macAddress();
    reqDoc["rack_node_mac"] = rackData.node_mac;
    reqDoc["emergency"]     = emergency;
    reqDoc["power_220v"]    = power220v;
    reqDoc["room_temp"]     = _sanitizeFloat(roomTemp, -127.0f);
    reqDoc["room_humidity"] = _sanitizeFloat(roomHumidity, -1.0f);
    reqDoc["rack_online"]   = rackData.online;
    reqDoc["temp_in"]       = _sanitizeFloat(rackData.temp_in, -127.0f);
    reqDoc["temp_out"]      = _sanitizeFloat(rackData.temp_out, -127.0f);
    reqDoc["ping_router"]   = pings.router;
    reqDoc["ping_server"]   = pings.server;
    reqDoc["ping_internet"] = pings.internet;

    String body;
    serializeJson(reqDoc, body);

    HTTPClient http;
    http.setTimeout(5000);
    if (!http.begin(url)) {
        Serial.printf("[HTTP] Failed to initialize client for %s\n", url.c_str());
        return false;
    }
    http.addHeader("Content-Type", "application/json");

    Serial.printf("[HTTP] POST %s -> %s\n", url.c_str(), body.c_str());
    int code = http.POST(body);
    String resp = http.getString();
    http.end();

    if (code < 200 || code >= 300) {
        Serial.printf("[HTTP] /api/telemetry failed with code %d: %s\n", code, resp.c_str());
        return false;
    }

    JsonDocument respDoc;
    if (!deserializeJson(respDoc, resp)) {
        int intervalS = respDoc["interval_s"] | 0;
        if (intervalS >= 2 && intervalS <= 300) {
            _sendIntervalMs = (unsigned long)intervalS * 1000UL;
        }
        const char *severity = respDoc["severity"] | "OK";
        Serial.printf("[HTTP] Telemetry OK (severity=%s, next_interval=%lu ms)\n",
                      severity, _sendIntervalMs);
    }

    return true;
}
