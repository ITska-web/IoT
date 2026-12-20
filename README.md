# ServerGuard IoT

🌐 **Language:** Русский | [English version (README.en.md)](./README.en.md)

Автономный программно-аппаратный сторож серверной инфраструктуры (для серверов без аппаратного IPMI: кафедральных стоек, кроссовых и малых ЦОД).

---

## 1. Суть и ценность
При сбое хоста или электропитания комплекс ставит мгновенный триаж-диагноз:
1. **Блэкаут 220В** — отключение сетевого ввода (мгновенный пакет `emergency` с буфера Li-Po).
2. **Локальный перегрев стойки** — рост `ΔT` (вдув/выдув кулера сервера) при исправном кондиционере зала.
3. **Отказ кондиционера зала** — рост комнатной температуры или выход влажности за пороги.
4. **Зависание / падение сервера** — целевой хост не отвечает на пинг при живых 220В и роутере.
5. **Сбой роутера или провайдера** — диагностика через «Тройной пинг» и фоновый `heartbeat_watchdog` (>30 с).

---

## 2. Команда проекта
* **Нгуен Зуй-Ань (Hardware):** схемотехника 2 узлов на `ESP32-C3 SuperMini`, шифрованный радиоканал **ESP-NOW** (`CCMP/AES-128`), термозонды `DS18B20`, `DHT11`, контроль 220В, резерв `Li-Po + TP4056`, 3D-корпуса.
* **Артаа Эртине (Backend):** `FastAPI`, `SQLAlchemy (SQLite)`, движок триажа (`triage.py`), `heartbeat_watchdog`, Telegram-бот и REST API + экспорт Prometheus.
* **Золотухин Андрей (Frontend):** веб-дашборд реального времени на `React 19 + TypeScript + Zod`, графики `ΔT`, журнал инцидентов и редактор порогов.

---

## 3. Структура репозитория (`main`)
* **[IoT-Hardware/](./IoT-Hardware/README.md)** — прошивки `ESP32-C3` (`main_server`, `temp_sens_PC`), схемы подключения, 3D-модели РЭА (`.m3d`, `.a3d`, `.stl`), шаблоны `env.example.h`.
* **`serverguard-backend/`** — сервер `FastAPI` + `SQLite` + Telegram-уведомления.
* **`IoT-frontend/`** — веб-интерфейс на `React + Vite` (включая вкладку привязки Telegram `notify`).
* **[.github/workflows/](./.github/workflows/)** — GitHub Actions CI.
* **[LICENSE](./LICENSE)** — лицензия MIT.

---

## 4. Аппаратная архитектура и пины (`ESP32-C3 SuperMini`)
* **Узел №1 (`temp_sens_PC`, стойка — без IP и паролей Wi-Fi):**
  * Питание: `5V USB Type-C`.
  * `GPIO2` — `DS18B20` #1 (вдув / Intake, с подтяжкой `4,7 кОм`).
  * `GPIO3` — `DS18B20` #2 (выдув / Exhaust, с подтяжкой `4,7 кОм`).
  * Связь: шифрованный **ESP-NOW** (`PMK` + `LMK`) до шлюза, автопоиск канала `1..13`.
* **Узел №2 (`main_server`, MAIN-шлюз — «узкое горлышко»):**
  * Питание: `USB Type-C 5V` → `TP4056` + `Li-Po 3.7V 1100 мАч`.
  * `GPIO0` (`ADC1_CH0`) — делитель напряжения `0–25V DC` (5:1) с входа `IN+` `TP4056` (контроль пропадания 5В / 220В).
  * `GPIO4` — `DHT11` (температура и влажность в помещении).
  * `GPIO8` — встроенный LED статуса (active-LOW).
  * Сеть: Wi-Fi `STA` (или Captive Portal `ServerGuard-Setup`), Тройной пинг (роутер, целевой сервер, `8.8.8.8`), `POST /api/sync` и `POST /api/telemetry`.

---

## 5. Концепция Single Source of Truth
* Все пороги (`max_temp_in`, `max_temp_out`, `max_delta_t`, `max_room_temp`, `min_humidity`, `max_humidity`, `ping_target_ip`, `send_interval_s`) хранятся **только в БД на сервере**.
* Платы отправляют «сырые» метрики, а сервер выполняет триаж, считает `ΔT` и управляет алертами.
* Секреты (`SERVERGUARD_API_KEY`, `TELEGRAM_BOT_TOKEN`, `WIFI_PASS`, `ESPNOW_PMK/LMK`) хранятся локально в `.env` / `env.h` и скрыты через `.gitignore`.

---

## 6. Быстрый запуск
1. **Backend (`serverguard-backend/`):** создайте `.env` из `.env.example`, установите зависимости (`pip install -r requirements.txt greenlet`) и запустите:
   ```bash
   uvicorn app.main:app --host 0.0.0.0 --port 8000
   ```
2. **Frontend (`IoT-frontend/`):** установите пакеты (`npm install`), задайте `VITE_API_KEY` (равный `SERVERGUARD_API_KEY`) и запустите:
   ```bash
   npm run dev
   ```
3. **Hardware (`IoT-Hardware/`):** подробная инструкция по прошивке, библиотекам и `env.h` — в [IoT-Hardware/README.md](./IoT-Hardware/README.md).
