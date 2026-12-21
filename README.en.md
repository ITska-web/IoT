<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./assets/logo-dark.png" />
  <source media="(prefers-color-scheme: light)" srcset="./assets/logo.png" />
  <img src="./assets/logo.png" alt="ServerGuard IoT Emblem" width="140" />
</picture>

# ServerGuard IoT

**Autonomous hardware-software watchdog for server infrastructure without hardware IPMI**

**Siberian State University of Telecommunications and Information Sciences (SibSUTIS)**  
Department of Computer Science & Engineering (IVT) · Team **IKS-433**

[![Hardware CI (ESP32-C3)](https://github.com/ITska-web/IoT/actions/workflows/hardware-ci.yml/badge.svg)](https://github.com/ITska-web/IoT/actions/workflows/hardware-ci.yml)
[![MCU](https://img.shields.io/badge/MCU-ESP32--C3_SuperMini-0F766E?logo=espressif&logoColor=white)](./IoT-Hardware/README.en.md)
[![Protocol](https://img.shields.io/badge/Radio-ESP--NOW_AES--128-1D4ED8)](./IoT-Hardware/README.en.md)
[![Backend](https://img.shields.io/badge/Backend-FastAPI_%2B_SQLite-059669?logo=fastapi&logoColor=white)](./serverguard-backend/app/main.py)
[![Frontend](https://img.shields.io/badge/Frontend-React_19_%2B_TS_%2B_Zod_4-2563EB?logo=react&logoColor=white)](./IoT-frontend/README.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-F59E0B.svg)](./LICENSE)

🌐 **Language:** [Русская версия (README.md)](./README.md) | **English**

</div>

---

**ServerGuard IoT** is an external, OS-independent monitoring perimeter for university server racks, wiring closets, and micro-DCs lacking IPMI/iLO/iDRAC. On failure, it isolates **220V mains blackouts**, **local rack overheating (`ΔT`)**, **room AC failures**, **server OS hangs**, and **router/gateway outages**.

> **Naming note:** the unified hardware-software platform name is **ServerGuard IoT**. **ClimatGuard** (shown in the `IoT-frontend` dashboard header) refers specifically to the client web UI subsystem.

---

## Table of Contents

- [1. Features & Triage Matrix](#1-features--triage-matrix)
- [2. Architecture & Single Source of Truth](#2-architecture--single-source-of-truth)
- [3. Hardware & Pinout](#3-hardware--pinout)
- [4. Quick Start](#4-quick-start)
- [5. REST API & Repository Structure](#5-rest-api--repository-structure)
- [6. Organization & Project Team](#6-organization--project-team)
- [7. License](#7-license)

---

## 1. Features & Triage Matrix

| Failure Mode | Detection Mechanism | Severity | System Behavior |
|---|---|---|---|
| **220V Mains Blackout** | `0–25V` divider on `TP4056 IN+` (`< 1.0 V` ADC) | `CRITICAL` | Instant `emergency=true` push powered by `Li-Po 1100 mAh` backup |
| **Local Rack Overheat** | Exhaust − Intake `ΔT > max_delta_t` or exhaust `> max_temp_out` (2× `DS18B20`) | `CRITICAL` | Detects fan/cooler failure even when room temperature is normal |
| **Room Cooling / Humidity Fault** | Room temp `> max_room_temp` or humidity outside `[min_humidity; max_humidity]` (`DHT11`) | `WARNING` | Early alert on HVAC failure, condensation risk, or ESD risk |
| **Server OS / Disk Hang** | Triple Ping: router responds while target host (`ping_target_ip`) is silent | `CRITICAL` | Separates host crash from power and LAN failures |
| **Router / Gateway Loss** | Router ping fails or background `heartbeat_watchdog` triggers (`> 30 s`) | `WARNING` / `CRITICAL` | Isolates network link faults; sends auto-recovery notice in Telegram |

- **Zero Alert Spam:** incidents are logged and pushed to Telegram only on state transitions, followed by an automatic recovery message once stabilized.
- **QR Telegram Binding:** one-time QR codes (`segno`, 600 s window) to link personal chats or groups without copying `chat_id` manually.

---

## 2. Architecture & Single Source of Truth

```mermaid
flowchart LR
    RN["Rack Node (ESP32-C3 #1)<br/>2× DS18B20 · No Wi-Fi creds"] -->|"ESP-NOW CCMP/AES-128<br/>27 B every 5 s"| GW["Main Gateway (ESP32-C3 #2)<br/>DHT11 · 220V · Li-Po · Triple Ping"]
    GW -->|"HTTP Push JSON<br/>10 s / emergency"| API["FastAPI Backend (:8000)<br/>Triage · Watchdog · SQLite"]
    API -->|"QR Binding / Alerts"| TG["Telegram Bot API"]
    API -->|"HTTP + Cookie cg_session"| UI["React Dashboard (:5173)<br/>Gate.tsx · 5 Tabs · Zod 4"]
    API -->|"GET /api/metrics"| PROM["Prometheus"]
```

- **Single Source of Truth:** all thresholds (`max_temp_in`, `max_temp_out`, `max_delta_t`, `max_room_temp`, `min_humidity`, `max_humidity`, `ping_target_ip`, `send_interval_s`) reside **exclusively in the backend SQLite database**. The gateway syncs `interval_s` and `ping_target_ip` via `POST /api/sync` and every `POST /api/telemetry` response.
- **Security:** the rack node holds zero Wi-Fi credentials and no IP stack; admin access to the web UI is protected by a password (**PBKDF2-HMAC-SHA256**, 200,000 iterations) and `HttpOnly` cookie `cg_session` (plus `X-API-Key` for Vite dev proxy and scripts). Local secrets (`.env`, `env.h`, `admin.json`) are excluded via `.gitignore`.

---

## 3. Hardware & Pinout

<table>
  <tr>
    <td align="center" width="38%">
      <img src="./assets/stand_hardware.jpg" alt="Assembled PETG enclosures with ServerGuard IoT emblem" width="100%" /><br/>
      <sub>Assembled PETG enclosures featuring the ServerGuard IoT emblem</sub>
    </td>
    <td align="center" width="31%">
      <img src="./IoT-Hardware/images/1.png" alt="Rack Node wiring diagram" width="100%" /><br/>
      <sub>Rack Node: ESP32-C3 + 2× DS18B20</sub>
    </td>
    <td align="center" width="31%">
      <img src="./IoT-Hardware/images/2.png" alt="Main Gateway wiring diagram" width="100%" /><br/>
      <sub>Main Gateway: TP4056 + Li-Po + 0–25V + DHT11</sub>
    </td>
  </tr>
</table>

| Node | MCU & Power | GPIO Pinout | Interfaces & Role |
|---|---|---|---|
| **Rack Node** (`temp_sens_PC`) | `ESP32-C3 SuperMini`, `5V USB Type-C` | `GPIO2` (Intake `DS18B20`), `GPIO3` (Exhaust `DS18B20`), `GPIO8` (`LED`) | Encrypted **ESP-NOW** (`PMK` + `LMK`), channel auto-scan `1..13`, `4.7 kΩ` pull-ups |
| **Main Gateway** (`main_server`) | `ESP32-C3 SuperMini`, `5V` → `TP4056` + `Li-Po 3.7V 1100 mAh` | `GPIO0` (`ADC1_CH0`, `0–25V` divider on `TP4056 IN+`), `GPIO4` (`DHT11`), `GPIO8` (`LED`) | Wi-Fi `STA` / Captive Portal `ServerGuard-Setup`, Triple Ping (router → server → `8.8.8.8`), `POST /api/sync` & `/api/telemetry` |

Full flashing, library, and `env.h` instructions are in [IoT-Hardware/README.en.md](./IoT-Hardware/README.en.md).

---

## 4. Quick Start

### Option A — Unified Launcher (Windows / Ubuntu)

Requires **Python 3.10+** and **Node.js 18+ (LTS)**.

- **Windows:** double-click [`start.bat`](./start.bat) (or run `py -3 start.py`).
- **Linux / macOS:** run `./start.sh` (or `python3 start.py`).

[`start.py`](./start.py) automatically creates the root `.env` from [`.env.example`](./.env.example), generates `SERVERGUARD_API_KEY`, provisions `serverguard-backend/.venv`, runs `npm install`, and launches:
- **Backend API:** `http://localhost:8000` (the LAN `BACKEND_URL` for ESP32 firmware is printed in console)
- **Web UI:** `http://localhost:5173`

On first open, set the admin password in `Gate.tsx` (optionally entering `TELEGRAM_BOT_TOKEN`), then bind Telegram chats via QR code in the **Telegram** tab.

### Option B — Mock Simulator Without Hardware

```bash
cd IoT-frontend
npm install
npm run sim   # starts mock backend on :8000 (hotkeys: b/h/p/x/o)
npm run dev   # starts dashboard on :5173
```

---

## 5. REST API & Repository Structure

<details>
<summary><b>Core Backend Endpoints (:8000)</b></summary>

| Method & Path | Access | Purpose |
|---|---|---|
| `GET /health` | Public | Health check |
| `GET /api/auth/state` | Public | Password initialization & session state |
| `POST /api/auth/setup`, `/login`, `/logout` | Public | First-run PBKDF2 password setup, login, logout (`cg_session`) |
| `POST /api/sync` | ESP32 Gateway | Initial gateway handshake returning `interval_s` and `ping_target_ip` |
| `POST /api/telemetry` | ESP32 Gateway | Telemetry ingest, `ΔT` calculation, triage, and live `interval_s` sync |
| `GET /api/status`, `/history`, `/incidents` | Public | Live status summary, time-series history, and incident log |
| `POST /api/config` | `cg_session` / `X-API-Key` | Threshold/config update (`extra="forbid"`, strict `422` validation) |
| `GET /api/telegram/status`, `POST /bind`, `DELETE /subscribers/{id}` | `status` public; writes protected | Telegram subscriber management & QR binding |
| `GET /api/metrics` | Public | Prometheus metrics export |

</details>

```text
IoT/
├── assets/                   # Project emblem (logo.png / logo-dark.png) and hardware stand photo
├── IoT-Hardware/             # ESP32-C3 firmware (main_server, temp_sens_PC), STL models & wiring
├── serverguard-backend/      # FastAPI + SQLite + Triage + PBKDF2 Auth + Telegram QR (notify.py)
├── IoT-frontend/             # React 19 + TypeScript + Vite + Zod 4 + sim/sim.mjs simulator
├── .github/workflows/        # GitHub Actions CI (ESP32-C3 sketch compilation & secret guard)
├── start.py / start.bat / .sh# Cross-platform single-command launcher
├── .env.example              # Unified root environment template
└── LICENSE                   # MIT License
```

---

## 6. Organization & Project Team

- **Organization:** Siberian State University of Telecommunications and Information Sciences (**SibSUTIS**), Department of Computer Science & Engineering (IVT), Group **IKS-433** (Novosibirsk, Russia).

| Member | Group | Role | Responsibilities |
|---|---|---|---|
| **Nguyen Zuy-An** | IKS-433 | Team Lead / Hardware & Firmware | Dual `ESP32-C3 SuperMini` hardware, encrypted **ESP-NOW**, `DS18B20`/`DHT11`/`220V`, `Li-Po`, PETG 3D enclosures |
| **Artaa Ertine** | IKS-433 | Backend & DevOps | `FastAPI`, `SQLAlchemy (SQLite)`, triage engine, `heartbeat_watchdog`, Prometheus `/api/metrics` |
| **Zolotukhin Andrey** | IKS-433 | Frontend Web UI | `React 19 + TypeScript + Zod 4` dashboard, `ΔT` charts, threshold editor, `sim.mjs` |

---

## 7. License

Released under the **MIT License** — see [LICENSE](./LICENSE).
Open-source dependencies (`Arduino Core for ESP32` — `LGPL-2.1`, `FastAPI`/`React`/`Zod` — `MIT`, `segno`/`httpx` — `BSD-3`) are compatible with project distribution terms.
