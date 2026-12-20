#pragma once

// =============================================================================
// wifi_manager.h — Wi-Fi Station + Captive Portal ("ServerGuard-Setup")
// =============================================================================

#include <Arduino.h>
#include <WiFi.h>
#include <WebServer.h>
#include <DNSServer.h>
#include <Preferences.h>
#include "config.h"

static Preferences   _prefs;
static WebServer     _portalServer(80);
static DNSServer     _dnsServer;
static bool          _portalActive       = false;
static String        _activeSsid         = WIFI_SSID;
static String        _activePass         = WIFI_PASS;
static String        _activeBackendUrl   = BACKEND_URL;
static unsigned long _lastReconnectTryMs = 0;

inline String getBackendUrl() {
    return _activeBackendUrl;
}

inline bool isWifiPortalActive() {
    return _portalActive;
}

inline bool wifiIsConnected() {
    return WiFi.status() == WL_CONNECTED;
}

static String _buildPortalHtml() {
    String html = F(
        "<!DOCTYPE html><html lang='ru'><head><meta charset='UTF-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        "<title>ServerGuard Setup</title>"
        "<style>"
        "body{font-family:sans-serif;background:#111827;color:#f3f4f6;margin:0;padding:24px}"
        ".card{max-width:420px;margin:0 auto;background:#1f2937;padding:20px;border-radius:12px}"
        "h2{margin-top:0;color:#60a5fa}label{display:block;margin:12px 0 4px;font-size:14px}"
        "input{width:100%;padding:10px;border:1px solid #374151;border-radius:8px;"
        "background:#111827;color:#fff;box-sizing:border-box}"
        "button{margin-top:18px;width:100%;padding:12px;border:0;border-radius:8px;"
        "background:#2563eb;color:#fff;font-size:16px;cursor:pointer}"
        "</style></head><body><div class='card'>"
        "<h2>ServerGuard IoT Setup</h2>"
        "<form method='POST' action='/save'>"
        "<label>Wi-Fi SSID</label><input name='ssid' required value='"
    );
    html += _activeSsid;
    html += F("'><label>Wi-Fi Password</label><input name='pass' type='password' value='");
    html += _activePass;
    html += F("'><label>Backend URL</label><input name='backend' required value='");
    html += _activeBackendUrl;
    html += F("'><button type='submit'>Сохранить и перезагрузить</button></form></div></body></html>");
    return html;
}

static void _startCaptivePortal() {
    _portalActive = true;
    WiFi.disconnect(true);
    WiFi.mode(WIFI_AP);
    WiFi.softAP(PORTAL_AP_SSID);

    IPAddress apIp = WiFi.softAPIP();
    _dnsServer.start(53, "*", apIp);

    _portalServer.on("/", HTTP_GET, []() {
        _portalServer.send(200, "text/html; charset=utf-8", _buildPortalHtml());
    });

    _portalServer.on("/save", HTTP_POST, []() {
        String ssid    = _portalServer.arg("ssid");
        String pass    = _portalServer.arg("pass");
        String backend = _portalServer.arg("backend");

        ssid.trim();
        backend.trim();

        if (ssid.length() == 0 || backend.length() == 0) {
            _portalServer.send(400, "text/plain; charset=utf-8", "SSID and Backend URL are required.");
            return;
        }

        _prefs.begin(NVS_NAMESPACE, false);
        _prefs.putString(NVS_SSID_KEY, ssid);
        _prefs.putString(NVS_PASS_KEY, pass);
        _prefs.putString(NVS_BACKEND_KEY, backend);
        _prefs.end();

        _portalServer.send(200, "text/html; charset=utf-8",
                           "<h3>Saved! Rebooting gateway...</h3>");
        delay(1000);
        ESP.restart();
    });

    _portalServer.onNotFound([]() {
        _portalServer.sendHeader("Location", String("http://") + WiFi.softAPIP().toString(), true);
        _portalServer.send(302, "text/plain", "");
    });

    _portalServer.begin();
    Serial.printf("[WIFI] Captive Portal started. SSID: %s, IP: %s\n",
                  PORTAL_AP_SSID, apIp.toString().c_str());
}

inline void wifiSetup() {
    WiFi.mode(WIFI_STA);
    WiFi.setAutoReconnect(true);

    if (USE_HARDCODED_WIFI) {
        _activeSsid       = WIFI_SSID;
        _activePass       = WIFI_PASS;
        _activeBackendUrl = BACKEND_URL;
        Serial.println("[WIFI] Using hardcoded credentials from config.h");
    } else {
        _prefs.begin(NVS_NAMESPACE, true);
        _activeSsid       = _prefs.getString(NVS_SSID_KEY, "");
        _activePass       = _prefs.getString(NVS_PASS_KEY, "");
        _activeBackendUrl = _prefs.getString(NVS_BACKEND_KEY, BACKEND_URL);
        _prefs.end();

        if (_activeSsid.length() == 0) {
            Serial.println("[WIFI] No saved Wi-Fi credentials in NVS. Launching portal...");
            _startCaptivePortal();
            return;
        }
        Serial.printf("[WIFI] Loaded credentials from NVS for SSID: %s\n", _activeSsid.c_str());
    }

    Serial.printf("[WIFI] Connecting to %s", _activeSsid.c_str());
    WiFi.begin(_activeSsid.c_str(), _activePass.c_str());

    unsigned long startMs = millis();
    while (WiFi.status() != WL_CONNECTED && (millis() - startMs < WIFI_CONNECT_TIMEOUT_MS)) {
        delay(250);
        Serial.print(".");
    }
    Serial.println();

    if (WiFi.status() == WL_CONNECTED) {
        Serial.printf("[WIFI] Connected! IP: %s | Gateway: %s | MAC: %s | CH: %d\n",
                      WiFi.localIP().toString().c_str(),
                      WiFi.gatewayIP().toString().c_str(),
                      WiFi.macAddress().c_str(),
                      WiFi.channel());
    } else if (!USE_HARDCODED_WIFI) {
        Serial.println("[WIFI] Connection timeout. Falling back to Captive Portal...");
        _startCaptivePortal();
    } else {
        Serial.println("[WIFI] Connection timeout. Will keep retrying in loop().");
    }
}

inline void wifiHandlePortal() {
    if (_portalActive) {
        _dnsServer.processNextRequest();
        _portalServer.handleClient();
    }
}

inline void wifiEnsureConnected() {
    if (_portalActive || WiFi.status() == WL_CONNECTED) {
        return;
    }

    unsigned long now = millis();
    if (now - _lastReconnectTryMs >= 10000) {
        _lastReconnectTryMs = now;
        Serial.println("[WIFI] Connection lost. Attempting reconnect...");
        WiFi.disconnect();
        WiFi.begin(_activeSsid.c_str(), _activePass.c_str());
    }
}
