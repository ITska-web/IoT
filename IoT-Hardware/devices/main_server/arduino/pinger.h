#pragma once

// =============================================================================
// pinger.h — Triple ICMP Ping Diagnostics (Router, Target Server, Internet)
// =============================================================================

#include <Arduino.h>
#include <WiFi.h>
#include <ESP32Ping.h>
#include "config.h"

struct TriplePingResults {
    bool router;
    bool server;
    bool internet;
};

inline TriplePingResults runTriplePing(const String &targetIp) {
    TriplePingResults res = { false, false, false };

    if (WiFi.status() != WL_CONNECTED) {
        Serial.println("[PING] Wi-Fi not connected — skipping triple ping.");
        return res;
    }

    // 1. Local router (DHCP gateway)
    IPAddress gw = WiFi.gatewayIP();
    if (gw != IPAddress(0, 0, 0, 0)) {
        res.router = Ping.ping(gw, 1);
    }
    Serial.printf("[PING] Router (%s): %s\n", gw.toString().c_str(), res.router ? "OK" : "FAIL");

    // 2. Target server (e.g. PWS IP received from /api/sync)
    IPAddress srvIp;
    if (targetIp.length() > 0 && srvIp.fromString(targetIp)) {
        res.server = Ping.ping(srvIp, 1);
        Serial.printf("[PING] Server (%s): %s\n", targetIp.c_str(), res.server ? "OK" : "FAIL");
    } else {
        Serial.println("[PING] Server: SKIP (no valid ping_target_ip)");
    }

    // 3. External internet (8.8.8.8)
    IPAddress dnsIp(8, 8, 8, 8);
    res.internet = Ping.ping(dnsIp, 1);
    Serial.printf("[PING] Internet (8.8.8.8): %s\n", res.internet ? "OK" : "FAIL");

    return res;
}
