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
// MAC address of Main Gateway (ESP32-C3 #2). Printed to Serial on boot.
#ifndef GATEWAY_MAC
#define GATEWAY_MAC              {0x34, 0x85, 0x18, 0xA1, 0xB2, 0xC3}
#endif

// --- Pinout: Rack Node (ESP32-C3 #1) -----------------------------------------
#define PIN_DS18B20              2    // 1-Wire bus for intake DS18B20 (legacy alias)
#define PIN_DS18B20_IN           2    // GPIO2 — DS18B20 #1 (вдув / intake)
#define PIN_DS18B20_OUT          3    // GPIO3 — DS18B20 #2 (выдув / exhaust)
#define PIN_LED                  8    // GPIO8 — Built-in LED (active-LOW)

// --- Timings (ms) ------------------------------------------------------------
#define ESPNOW_SEND_INTERVAL_MS  5000
