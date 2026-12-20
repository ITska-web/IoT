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
// MAC address of Main Gateway (ESP32-C3 #2) and Rack Node (ESP32-C3 #1).
// Real MACs and AES-128 keys (PMK/LMK) live in env.h (gitignored).
#ifndef GATEWAY_MAC
#define GATEWAY_MAC              {0x34, 0x85, 0x18, 0xA1, 0xB2, 0xC3}
#endif
#ifndef RACK_NODE_MAC
#define RACK_NODE_MAC            {0xA0, 0xB1, 0xC2, 0xD3, 0xE4, 0xF5}
#endif
#ifndef ESPNOW_PMK
#define ESPNOW_PMK               {0x00, 0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07, 0x08, 0x09, 0x0A, 0x0B, 0x0C, 0x0D, 0x0E, 0x0F}
#endif
#ifndef ESPNOW_LMK
#define ESPNOW_LMK               {0x10, 0x11, 0x12, 0x13, 0x14, 0x15, 0x16, 0x17, 0x18, 0x19, 0x1A, 0x1B, 0x1C, 0x1D, 0x1E, 0x1F}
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
