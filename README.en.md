# ServerGuard IoT

🌐 **Language:** [Русская версия (README.md)](./README.md) | English

Autonomous hardware-software watchdog for server infrastructure without hardware IPMI (university racks, wiring closets, and micro-DCs).

---

## 1. Purpose & Value
On host failure or power outage, the system provides an instant triage diagnosis:
1. **220V Mains Blackout** — immediate `emergency` packet sent while running on the Li-Po backup buffer.
2. **Local Rack Overheating** — `ΔT` rise (intake vs. server exhaust) even when room AC is healthy.
3. **Room AC Failure** — ambient temperature spike or humidity out of bounds.
4. **Server OS / Disk Hang** — target host stops responding to ping while mains power and router are alive.
5. **Router / ISP Outage** — isolated via Triple Ping and background `heartbeat_watchdog` (>30 s).

---

## 2. Project Team
* **Nguyen Zuy-An (Hardware):** dual-node `ESP32-C3 SuperMini` hardware design, encrypted **ESP-NOW** (`CCMP/AES-128`), `DS18B20` probes, `DHT11`, 220V detection, `Li-Po + TP4056` backup, 3D-printed enclosures.
* **Artaa Ertine (Backend):** `FastAPI`, `SQLAlchemy (SQLite)`, triage engine (`triage.py`), `heartbeat_watchdog`, Telegram alert bot, REST API + Prometheus metrics.
* **Zolotukhin Andrey (Frontend):** real-time `React 19 + TypeScript + Zod` dashboard, `ΔT` charts, incident log, and threshold editor.

---

## 3. Repository Structure (`main`)
* **[IoT-Hardware/](./IoT-Hardware/README.en.md)** — `ESP32-C3` firmware (`main_server`, `temp_sens_PC`), wiring diagrams, 3D CAD enclosures (`.m3d`, `.a3d`, `.stl`), `env.example.h` templates.
* **`serverguard-backend/`** — `FastAPI` + `SQLite` backend and Telegram notifications.
* **`IoT-frontend/`** — `React + Vite` web dashboard (including the Telegram QR binding tab `notify`).
* **[.github/workflows/](./.github/workflows/)** — GitHub Actions CI.
* **[LICENSE](./LICENSE)** — MIT License.

---

## 4. Hardware Architecture & Pinout (`ESP32-C3 SuperMini`)
* **Node #1 (`temp_sens_PC`, Rack Node — no IP, no Wi-Fi credentials):**
  * Power: `5V USB Type-C`.
  * `GPIO2` — `DS18B20` #1 (Intake, with `4.7 kΩ` pull-up).
  * `GPIO3` — `DS18B20` #2 (Exhaust, with `4.7 kΩ` pull-up).
  * Link: encrypted **ESP-NOW** (`PMK` + `LMK`) to Main Gateway, auto-scanning channels `1..13`.
* **Node #2 (`main_server`, Main Gateway — Choke Point):**
  * Power: `USB Type-C 5V` → `TP4056` + `Li-Po 3.7V 1100 mAh`.
  * `GPIO0` (`ADC1_CH0`) — `0–25V DC` voltage divider (5:1) wired to `TP4056 IN+` (5V / 220V outage detection).
  * `GPIO4` — `DHT11` (room temperature & humidity).
  * `GPIO8` — onboard status LED (active-LOW).
  * Network: Wi-Fi `STA` (or Captive Portal `ServerGuard-Setup`), Triple Ping (router, target server, `8.8.8.8`), `POST /api/sync` & `POST /api/telemetry`.

---

## 5. Single Source of Truth
* All thresholds (`max_temp_in`, `max_temp_out`, `max_delta_t`, `max_room_temp`, `min_humidity`, `max_humidity`, `ping_target_ip`, `send_interval_s`) live **exclusively in the backend database**.
* Hardware nodes push raw telemetry; the backend performs triage, computes `ΔT`, and dispatches alerts.
* Secrets (`SERVERGUARD_API_KEY`, `TELEGRAM_BOT_TOKEN`, `WIFI_PASS`, `ESPNOW_PMK/LMK`) stay locally in `.env` / `env.h` and are excluded via `.gitignore`.

---

## 6. Quick Start
1. **Backend (`serverguard-backend/`):** copy `.env.example` → `.env`, install dependencies (`pip install -r requirements.txt greenlet`), and run:
   ```bash
   uvicorn app.main:app --host 0.0.0.0 --port 8000
   ```
2. **Frontend (`IoT-frontend/`):** install packages (`npm install`), set `VITE_API_KEY` (matching `SERVERGUARD_API_KEY`), and run:
   ```bash
   npm run dev
   ```
3. **Hardware (`IoT-Hardware/`):** full flashing steps, libraries, and `env.h` setup are in [IoT-Hardware/README.en.md](./IoT-Hardware/README.en.md).
