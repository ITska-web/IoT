#pragma once

// =============================================================================
// ServerGuard IoT — Rack Node Configuration (ESP32-C3 SuperMini)
// =============================================================================
// Локальные MAC-адреса и настройки хранятся в env.h (скрыт в .gitignore).
// Скопируйте env.example.h -> env.h и впишите MAC-адрес вашего MAIN-шлюза.

#if __has_include("env.h")
#include "env.h"
#endif

// --- ESP-NOW -----------------------------------------------------------------
// MAC address of Main Gateway (ESP32-C3 #2) and AES-128 keys (PMK/LMK).
// Real values live in env.h (gitignored).
#ifndef GATEWAY_MAC
#define GATEWAY_MAC              {0x34, 0x85, 0x18, 0xA1, 0xB2, 0xC3}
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
#define PIN_LED                  8    // GPIO8 — Built-in LED (active-LOW)

// --- Timings (ms) ------------------------------------------------------------
#define ESPNOW_SEND_INTERVAL_MS  5000
