# ServerGuard IoT — Hardware & Embedded Firmware

🌐 **Language:** [Русская версия (README.md)](./README.md) | English

**Hardware & Circuit Design Branch**  
**Hardware Lead:** Nguyen Zuy-An  
**Project Team:** Nguyen Zuy-An (Hardware), Artaa Ertine (Backend), Zolotukhin Andrey (Frontend)

---

## About the Hardware Module

**ServerGuard IoT** is an autonomous external watchdog for server racks without hardware IPMI. It solves "blind" outages (server OS hang, 220V mains loss, router freeze, or local rack overheating inside a cold room).

### Key Architectural Principles:
1. **Two-Tier Choke-Point Topology:**
   - **Node #1 (`temp_sens_PC`, Rack Node):** operates in an isolated **ESP-NOW** radio link with no IP address and no corporate Wi-Fi credentials.
   - **Node #2 (`main_server`, Main Gateway):** the single network egress point equipped with `Li-Po` backup power, 220V loss detection, room climate sensor (`DHT11`), and Triple ICMP Ping diagnostics.
2. **Single Source of Truth:**
   - Hardware nodes are strictly responsible for collecting and pushing raw sensor metrics (`Data Plane`).
   - All temperature thresholds (`maxIn`, `maxOut`, `maxDelta`) and alert rules live **exclusively on the Backend server (`Control Plane`)**.

---

## Bill of Materials & Pinout

| # | Component | Qty | Role & Pin |
| :-: | :--- | :-: | :--- |
| 1 | **ESP32-C3 SuperMini (`ESP32C3FH4`, 4MB)** | 2 | Microcontrollers for Rack Node and Main Gateway |
| 2 | **`DS18B20` IP67 Probe + 4.7 kΩ Adapter** | 2 sets | Rack Node: **`GPIO2`** (intake `temp_in`), **`GPIO3`** (exhaust `temp_out`) |
| 3 | **`DHT11` Module (`KY-015`, 3-pin)** | 1 | Main Gateway: **`GPIO4`** — room temperature & humidity |
| 4 | **`0–25V DC` Voltage Sensor (5:1 divider)** | 1 | Main Gateway: **`GPIO0` (`ADC1_CH0`)** — 220V detection via 5V PSU |
| 5 | **`TP4056 Type-C` Charger + Protection** | 1 | Li-Po charge controller and backup power switching |
| 6 | **`Li-Po 3.7V` Battery (`603450`, 1100 mAh)** | 1 | Backup power buffer for Main Gateway (2–4 h runtime on blackout) |
| 7 | **PETG Enclosures (`75 × 50 × 25 mm`)** | 2 | Magnetic-mount cases (no rack drilling required) |

---

## Hiding Passwords, Keys, and MAC Addresses (`.env` / `env.h`)

Real Wi-Fi credentials, server IPs, and MAC addresses are **never committed to Git** — `.env` and `env.h` are ignored via `.gitignore`:

1. Copy the example templates:
   - Repository root: `.env.example` → `.env`
   - Main Gateway sketch: `devices/main_server/arduino/env.example.h` → `devices/main_server/arduino/env.h`
   - Rack Node sketch: `devices/temp_sens_PC/arduino/env.example.h` → `devices/temp_sens_PC/arduino/env.h`
2. Fill in your `WIFI_SSID`, `WIFI_PASS` (**2.4 GHz** Wi-Fi), `BACKEND_URL`, `GATEWAY_MAC`, `RACK_NODE_MAC`, and 16-byte ESP-NOW CCMP/AES-128 keys (`ESPNOW_PMK`, `ESPNOW_LMK` — must match on both boards).
3. `config.h` automatically loads `env.h` via `#if __has_include("env.h")`.

---

## Flashing Requirements (Arduino IDE 2.x)

### 1. Board Support & Settings
* **Board Manager URL:** `https://espressif.github.io/arduino-esp32/package_esp32_index.json`
* **Core:** `esp32` by Espressif Systems (verified on **4.0.0**)
* **Board:** `ESP32C3 Dev Module`
* **Required `Tools` options:**
  * `USB CDC On Boot`: **`Enabled`** *(required for Serial Monitor output)*
  * `Flash Mode`: **`DIO`**
  * Serial Monitor baud rate: **`115200`**

### 2. Required Libraries (Library Manager)
* `ArduinoJson` (`>= 7.4.3`) — Benoit Blanchon
* `OneWire` (`>= 2.3.8`) — Jim Studt / Paul Stoffregen
* `DallasTemperature` (`>= 4.0.6`) — Miles Burton
* `DHT sensor library` (`>= 1.4.7`) — Adafruit
* `Adafruit Unified Sensor` (`>= 1.1.15`) — Adafruit *(dependency for DHT)*
* `ESP32Ping` (`1.7`) — Marian Craciunescu ([GitHub](https://github.com/marian-craciunescu/ESP32Ping))

### 3. Flashing Order
> [!NOTE]
> Arduino IDE requires the parent folder name to match the main `.ino` filename (`main_gateway/main_gateway.ino` and `rack_node/rack_node.ino`).

1. Flash `devices/main_server/arduino/main_gateway.ino` (after filling `env.h`).
2. Open Serial Monitor (`115200` baud) and note the printed **`Gateway MAC`**.
3. Put that MAC into `GATEWAY_MAC` inside `devices/temp_sens_PC/arduino/env.h` and flash `devices/temp_sens_PC/arduino/rack_node.ino`.

---

## Wiring Diagrams

### Main_server (`iot_main`)
![Main server wiring](images/1.png)

### Temp_sens_PC (`iot_temp`)
![Rack node wiring](images/2.png)

---

## Network Lifecycle & JSON Contracts

### Stage 1. Initial Setup
1. **Rack Node $\leftrightarrow$ Main Gateway:** communicates over **ESP-NOW** using MAC addresses. The Rack Node scans Wi-Fi channels `1..13` to locate the Main Gateway automatically.
2. **Phone $\leftrightarrow$ Main Gateway (Captive Portal):** when `USE_HARDCODED_WIFI = false` and NVS is empty, the gateway starts **`ServerGuard-Setup`** (`192.168.4.1`) to configure `ssid`, `pass`, and `backend_url`.

### Stage 2. Router DHCP
On Wi-Fi connect, the gateway acquires its `gateway_ip` and router address (`WiFi.gatewayIP()`), used as the first hop in Triple Ping.

### Stage 3. Synchronization (`POST /api/sync`)
```json
{
  "event": "gateway_sync",
  "gateway_mac": "34:85:18:A1:B2:C3",
  "gateway_ip": "192.168.1.45",
  "gateway_rssi": -55
}
```
Response (`200 OK`):
```json
{
  "status": "synced",
  "interval_s": 10,
  "ping_target_ip": "192.168.1.50"
}
```

### Stage 4. Telemetry (`POST /api/telemetry`)
Sent every `interval_s` seconds (default `10 s`) or **immediately ($\le 100$ ms)** when 220V power drops (`emergency: true`). Missing sensors are reported as `-127.0` (temperature) or `-1.0` (humidity).

```json
{
  "gateway_mac": "34:85:18:A1:B2:C3",
  "rack_node_mac": "A0:B1:C2:D3:E4:F5",
  "emergency": false,
  "power_220v": true,
  "room_temp": 21.5,
  "room_humidity": 42.0,
  "rack_online": true,
  "temp_in": 22.4,
  "temp_out": 35.1,
  "ping_router": true,
  "ping_server": true,
  "ping_internet": true
}
```
