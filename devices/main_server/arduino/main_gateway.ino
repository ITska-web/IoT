#include <Arduino.h>
#include <WiFi.h>
#include <esp_now.h>

#include "config.h"
#include "led_status.h"
#include "wifi_manager.h"
#include "espnow_receiver.h"
#include "sensors.h"
#include "pinger.h"
#include "http_client.h"

// Telemetry scheduling
static unsigned long lastTelemetrySendTime = 0;
static TriplePingResults latestPingResults = { false, false, false };

void setup() {
    Serial.begin(115200);
    delay(1000); // Wait for Serial monitor attachment

    Serial.println("\n==================================================");
    Serial.println("  ServerGuard IoT — Main Gateway (ESP32-C3 #2)  ");
    Serial.println("==================================================");

    // 1. Initialize Status LED
    ledInit();
    ledSetMode(LED_MODE_FAST_BLINK);

    // 2. Initialize Hardware Sensors
    sensorsInit();

    // 3. Setup Wi-Fi / Captive Portal
    wifiSetup();

    // If Captive Portal mode is active, do not proceed with normal networking
    if (isWifiPortalActive()) {
        Serial.println("[SETUP] Portal active. Connect to SSID 'ServerGuard-Setup' to configure Wi-Fi.");
        return;
    }

    // 4. Initialize ESP-NOW Receiver
    espnowReceiverInit();

    // 5. Initial Synchronization with Backend
    Serial.println("[SETUP] Performing initial /api/sync with Backend...");
    bool syncOk = sendApiSync();
    if (syncOk) {
        ledSetMode(LED_MODE_SLOW_BLINK);
        Serial.println("[SETUP] Gateway successfully synchronized with Backend.");
    } else {
        ledSetMode(LED_MODE_SOLID);
        Serial.println("[SETUP] WARNING: Initial sync failed. Will retry during operation.");
    }

    Serial.println("[SETUP] Setup complete. Entering operational loop.");
    Serial.println("==================================================\n");
}

void loop() {
    // 1. Maintain Status LED animation
    ledUpdate();

    // 2. If in Captive Portal mode, handle DNS and HTTP requests
    if (isWifiPortalActive()) {
        wifiHandlePortal();
        return;
    }

    // 3. Keep Wi-Fi connection alive
    wifiEnsureConnected();

    // 4. Update Sensors (DHT11 and Voltage reading + emergency debounce)
    sensorsUpdate();

    // 5. Emergency Outage Check: Instant Telemetry Trigger
    // If 220V power drops from true -> false, report immediately with emergency=true
    if (checkAndClearEmergency()) {
        Serial.println("\n[MAIN] >>> CRITICAL: 220V POWER FAILURE DETECTED! TRIGGERING INSTANT EMERGENCY TELEMETRY <<<");
        ledSetMode(LED_MODE_SOLID);

        RackNodeData rackData;
        getLatestRackNodeData(rackData);

        // Instant ping check or use last known results
        latestPingResults = runTriplePing(getPingTargetIp());

        bool sent = sendApiTelemetry(
            true,                       // emergency = true
            rackData,
            getRoomTemp(),
            getRoomHumidity(),
            isPower220v(),              // false
            latestPingResults
        );

        if (sent) {
            Serial.println("[MAIN] Emergency telemetry sent successfully.");
        } else {
            Serial.println("[MAIN] ERROR: Failed to send emergency telemetry!");
        }
        lastTelemetrySendTime = millis();
    }

    // 6. Periodic Telemetry Transmission
    unsigned long now = millis();
    unsigned long currentInterval = getSendIntervalMs();

    if (now - lastTelemetrySendTime >= currentInterval || lastTelemetrySendTime == 0) {
        lastTelemetrySendTime = now;

        Serial.println("\n[MAIN] --- Starting Periodic Telemetry Cycle ---");

        // Retry /api/sync if not yet synced
        if (!isBackendSynced() && wifiIsConnected()) {
            Serial.println("[MAIN] Retrying initial /api/sync...");
            if (sendApiSync()) {
                ledSetMode(LED_MODE_SLOW_BLINK);
            }
        }

        // Perform Triple ICMP Ping
        latestPingResults = runTriplePing(getPingTargetIp());

        // Gather latest Rack Node data
        RackNodeData rackData;
        getLatestRackNodeData(rackData);

        // Send Flat JSON Telemetry
        bool ok = sendApiTelemetry(
            false,                      // emergency = false
            rackData,
            getRoomTemp(),
            getRoomHumidity(),
            isPower220v(),
            latestPingResults
        );

        if (ok) {
            if (isPower220v()) {
                ledSetMode(LED_MODE_SLOW_BLINK);
            } else {
                ledSetMode(LED_MODE_SOLID);
            }
        } else {
            ledSetMode(LED_MODE_SOLID);
        }

        Serial.printf("[MAIN] --- Periodic Cycle Done. Next in %lu ms ---\n\n", getSendIntervalMs());
    }

    // Small yield to allow background Wi-Fi and RTOS housekeeping
    delay(10);
}
