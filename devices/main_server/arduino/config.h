#pragma once

// =============================================================================
// ServerGuard IoT — Shared Firmware Configuration (ESP32-C3 SuperMini)
// =============================================================================
// Локальные пароли, IP и MAC-адреса хранятся в env.h (скрыт в .gitignore).
// Скопируйте env.example.h -> env.h и впишите свои данные перед прошивкой.

#if __has_include("env.h")
#include "env.h"
#endif

// --- Network & Backend -------------------------------------------------------
// Set to false to enable Wi-Fi Captive Portal ("ServerGuard-Setup") on boot
#ifndef USE_HARDCODED_WIFI
#define USE_HARDCODED_WIFI       true
#endif
#ifndef WIFI_SSID
#define WIFI_SSID                "YOUR_WIFI_SSID"
#endif
#ifndef WIFI_PASS
#define WIFI_PASS                "YOUR_WIFI_PASSWORD"
#endif
#ifndef BACKEND_URL
#define BACKEND_URL              "http://192.168.1.100:8000"
#endif

#define PORTAL_AP_SSID           "ServerGuard-Setup"

// --- ESP-NOW -----------------------------------------------------------------
// MAC address of Main Gateway (ESP32-C3 #2). Printed to Serial on boot.
#ifndef GATEWAY_MAC
#define GATEWAY_MAC              {0x34, 0x85, 0x18, 0xA1, 0xB2, 0xC3}
#endif

// --- Pinout: Rack Node (ESP32-C3 #1) -----------------------------------------
#define PIN_DS18B20              2    // 1-Wire bus for intake DS18B20 (legacy alias)
#define PIN_DS18B20_IN           2    // GPIO2 — DS18B20 #1 (вдув / intake)
#define PIN_DS18B20_OUT          3    // GPIO3 — DS18B20 #2 (выдув / exhaust)

// --- Pinout: Main Gateway (ESP32-C3 #2) --------------------------------------
#define PIN_VOLTAGE_SENSOR       0    // GPIO0 (ADC1_CH0) — 0-25V DC divider
#define PIN_DHT11                4    // GPIO4 — DHT11 room temp & humidity
#define PIN_LED                  8    // GPIO8 — Built-in LED (active-LOW)

// --- Voltage Divider Calibration ---------------------------------------------
// Standard 0-25V DC divider module (30k / 7.5k -> ratio 5.0)
#define VOLTAGE_DIVIDER_RATIO    5.0f
#define VOLTAGE_220V_THRESHOLD   1.0f // Below 1.0V = 220V mains outage

// --- Timings (ms) ------------------------------------------------------------
#define DEFAULT_SEND_INTERVAL_MS 10000
#define ESPNOW_SEND_INTERVAL_MS  5000
#define ESPNOW_TIMEOUT_MS        15000
#define WIFI_CONNECT_TIMEOUT_MS  15000
#define PING_TIMEOUT_MS          2000
#define DHT_READ_INTERVAL_MS     2000 // DHT11 hardware minimum: 2.0s
#define EMERGENCY_DEBOUNCE_MS    500  // Debounce for 220V drop detection

// --- NVS Storage Keys (Preferences) ------------------------------------------
#define NVS_NAMESPACE            "serverguard"
#define NVS_SSID_KEY             "sg_ssid"
#define NVS_PASS_KEY             "sg_pass"
#define NVS_BACKEND_KEY          "sg_backend"
