<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./assets/logo-dark.png" />
  <source media="(prefers-color-scheme: light)" srcset="./assets/logo.png" />
  <img src="./assets/logo.png" alt="ServerGuard IoT Emblem" width="140" />
</picture>

# ServerGuard IoT

**Автономный программно-аппаратный сторож серверной инфраструктуры без аппаратного IPMI**

**ФГБОУ ВО «Сибирский государственный университет телекоммуникаций и информатики» (СибГУТИ)**  
Кафедра информатики и вычислительной техники (ИВТ) · Команда **ИКС-433**

[![Hardware CI (ESP32-C3)](https://github.com/ITska-web/IoT/actions/workflows/hardware-ci.yml/badge.svg)](https://github.com/ITska-web/IoT/actions/workflows/hardware-ci.yml)
[![MCU](https://img.shields.io/badge/MCU-ESP32--C3_SuperMini-0F766E?logo=espressif&logoColor=white)](./IoT-Hardware/README.md)
[![Protocol](https://img.shields.io/badge/Radio-ESP--NOW_AES--128-1D4ED8)](./IoT-Hardware/README.md)
[![Backend](https://img.shields.io/badge/Backend-FastAPI_%2B_SQLite-059669?logo=fastapi&logoColor=white)](./serverguard-backend/app/main.py)
[![Frontend](https://img.shields.io/badge/Frontend-React_19_%2B_TS_%2B_Zod_4-2563EB?logo=react&logoColor=white)](./IoT-frontend/README.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-F59E0B.svg)](./LICENSE)

🌐 **Язык:** **Русский** | [English version (README.en.md)](./README.en.md)

</div>

---

**ServerGuard IoT** — внешний независимый контур мониторинга для кафедральных стоек, кроссовых и малых серверных без IPMI/iLO/iDRAC. Комплекс не зависит от ОС контролируемого сервера и при инциденте точно разделяет **блэкаут 220 В**, **локальный перегрев стойки (`ΔT`)**, **отказ кондиционера зала**, **зависание хоста** и **обрыв сети/роутера**.

> **О наименовании:** единое название аппаратно-программного комплекса — **ServerGuard IoT**. Название **ClimatGuard**, используемое в заголовке веб-дашборда (`IoT-frontend`), относится к клиентской веб-подсистеме интерфейса.

---

## Содержание

- [1. Возможности и матрица триажа](#1-возможности-и-матрица-триажа)
- [2. Архитектура и Single Source of Truth](#2-архитектура-и-single-source-of-truth)
- [3. Аппаратная часть и распиновка](#3-аппаратная-часть-и-распиновка)
- [4. Быстрый старт](#4-быстрый-старт)
- [5. REST API и структура репозитория](#5-rest-api-и-структура-репозитория)
- [6. Организация и команда проекта](#6-организация-и-команда-проекта)
- [7. Лицензия](#7-лицензия)

---

## 1. Возможности и матрица триажа

| Сценарий сбоя | Как определяется | Уровень | Поведение системы |
|---|---|---|---|
| **Блэкаут 220 В** | Делитель `0–25V` на входе `IN+` `TP4056` (`< 1.0 В` на АЦП) | `CRITICAL` | Мгновенный внеочередной пакет `emergency=true` от буфера `Li-Po 1100 мАч` |
| **Локальный перегрев стойки** | Разница выдув − вдув `ΔT > max_delta_t` или выдув `> max_temp_out` (2× `DS18B20`) | `CRITICAL` | Авария даже при холодном воздухе в зале (признак отказа кулера) |
| **Сбой охлаждения зала** | Температура `> max_room_temp` или влажность вне `[min_humidity; max_humidity]` (`DHT11`) | `WARNING` | Предупреждение о перегреве помещения, риске конденсата или статики |
| **Зависание / падение сервера** | «Тройной пинг»: роутер отвечает, целевой сервер (`ping_target_ip`) молчит | `CRITICAL` | Отделение сбоя хоста от проблем электропитания и локальной сети |
| **Сбой роутера или пропадание шлюза** | Пинг роутера не проходит либо сработал фоновый `heartbeat_watchdog` (`> 30 с`) | `WARNING` / `CRITICAL` | Автодиагноз сетевого сегмента; при восстановлении — авто-отбой в Telegram |

- **Ноль спама:** инциденты пишутся в БД и отправляются в Telegram только при смене состояния (с автоматическим отбоем *«Все системы в норме»* после стабилизации).
- **Привязка Telegram без ручного `chat_id`:** генерация одноразового QR-кода (`segno`, окно 600 с) для личных чатов и групп.

---

## 2. Архитектура и Single Source of Truth

```mermaid
flowchart LR
    RN["Узел стойки (ESP32-C3 #1)<br/>2× DS18B20 · без Wi-Fi паролей"] -->|"ESP-NOW CCMP/AES-128<br/>27 Б каждые 5 с"| GW["Главный шлюз (ESP32-C3 #2)<br/>DHT11 · 220В · Li-Po · 3× Ping"]
    GW -->|"HTTP Push JSON<br/>10 с / emergency"| API["Backend FastAPI (:8000)<br/>Triage · Watchdog · SQLite"]
    API -->|"QR-подписка / Push"| TG["Telegram Bot API"]
    API -->|"HTTP + Cookie cg_session"| UI["Веб-дашборд React (:5173)<br/>Gate.tsx · 5 вкладок · Zod 4"]
    API -->|"GET /api/metrics"| PROM["Prometheus"]
```

- **Single Source of Truth:** все пороги (`max_temp_in`, `max_temp_out`, `max_delta_t`, `max_room_temp`, `min_humidity`, `max_humidity`, `ping_target_ip`, `send_interval_s`) хранятся **только в SQLite на сервере**. Шлюз получает актуальный интервал и целевой IP при `POST /api/sync` и в каждом ответе `POST /api/telemetry`.
- **Безопасность:** узел стойки не хранит Wi-Fi учётных данных и не имеет IP-адреса; админ-вход в веб-интерфейсе защищён паролем (**PBKDF2-HMAC-SHA256**, 200 000 итераций) и `HttpOnly` cookie `cg_session` (для dev-прокси и скриптов поддерживается `X-API-Key`). Секреты (`.env`, `env.h`, `admin.json`) исключены из Git через `.gitignore`.

---

## 3. Аппаратная часть и распиновка

<table>
  <tr>
    <td align="center" width="38%">
      <img src="./assets/stand_hardware.jpg" alt="Собранные 3D-корпуса PETG ServerGuard IoT" width="100%" /><br/>
      <sub>Собранные модули в корпусах PETG с эмблемой ServerGuard IoT</sub>
    </td>
    <td align="center" width="31%">
      <img src="./IoT-Hardware/images/1.png" alt="Схема узла стойки DS18B20" width="100%" /><br/>
      <sub>Узел стойки: ESP32-C3 + 2× DS18B20</sub>
    </td>
    <td align="center" width="31%">
      <img src="./IoT-Hardware/images/2.png" alt="Схема главного шлюза" width="100%" /><br/>
      <sub>Шлюз: TP4056 + Li-Po + 0–25V + DHT11</sub>
    </td>
  </tr>
</table>

| Узел | Контроллер и питание | Пины | Интерфейсы и назначение |
|---|---|---|---|
| **Узел стойки** (`temp_sens_PC`) | `ESP32-C3 SuperMini`, `5V USB Type-C` | `GPIO2` (вдув `DS18B20`), `GPIO3` (выдув `DS18B20`), `GPIO8` (`LED`) | Шифрованный **ESP-NOW** (`PMK` + `LMK`), автоскан каналов `1..13`, подтяжка `4,7 кОм` |
| **Главный шлюз** (`main_server`) | `ESP32-C3 SuperMini`, `5V` → `TP4056` + `Li-Po 3.7V 1100 мАч` | `GPIO0` (`ADC1_CH0`, делитель `0–25V` с `IN+` `TP4056`), `GPIO4` (`DHT11`), `GPIO8` (`LED`) | Wi-Fi `STA` / Captive Portal `ServerGuard-Setup`, «Тройной пинг» (роутер → сервер → `8.8.8.8`), `POST /api/sync` и `/api/telemetry` |

Подробная инструкция по прошивке, библиотекам и `env.h` — в [IoT-Hardware/README.md](./IoT-Hardware/README.md).

---

## 4. Быстрый старт

### Вариант А — Единый запуск (Windows / Ubuntu)

Требуются **Python 3.10+** и **Node.js 18+ (LTS)**.

- **Windows:** запустите двойным кликом [`start.bat`](./start.bat) (или `py -3 start.py`).
- **Linux / macOS:** `./start.sh` (или `python3 start.py`).

Скрипт [`start.py`](./start.py) автоматически:
1. Создаст корневой `.env` из [`.env.example`](./.env.example) и сгенерирует `SERVERGUARD_API_KEY`.
2. Развернёт виртуальное окружение `serverguard-backend/.venv` и установит зависимости из `requirements.txt`.
3. Установит пакеты фронтенда (`npm install`) и поднимет оба сервиса:
   - **Backend API:** `http://localhost:8000` (адрес для `BACKEND_URL` в прошивке шлюза выводится в консоль).
   - **Web UI:** `http://localhost:5173`.
4. При первом открытии в браузере задайте пароль администратора (и при желании вставьте `TELEGRAM_BOT_TOKEN` прямо в форме первого запуска), затем подключите чат во вкладке **Telegram** по QR-коду.

### Вариант Б — Запуск с мок-симулятором без плат

```bash
cd IoT-frontend
npm install
npm run sim   # поднимет локальный мок-бэкенд :8000 с горячими клавишами b/h/p/x/o
npm run dev   # дашборд на :5173
```

---

## 5. REST API и структура репозитория

<details>
<summary><b>Основные эндпоинты Backend API (:8000)</b></summary>

| Метод и путь | Доступ | Назначение |
|---|---|---|
| `GET /health` | Открыт | Проверка состояния сервера |
| `GET /api/auth/state` | Открыт | Статус инициализации пароля и текущей сессии |
| `POST /api/auth/setup`, `/login`, `/logout` | Открыт | Первичная настройка пароля PBKDF2, вход и выход (`cg_session`) |
| `POST /api/sync` | Шлюз ESP32 | Первичное рукопожатие шлюза и выдача `interval_s` / `ping_target_ip` |
| `POST /api/telemetry` | Шлюз ESP32 | Приём телеметрии, расчёт `ΔT`, триаж и возврат актуального `interval_s` |
| `GET /api/status`, `/history`, `/incidents` | Открыт | Текущая сводка, временные ряды и журнал инцидентов |
| `POST /api/config` | `cg_session` / `X-API-Key` | Обновление порогов и параметров (строгая валидация `extra="forbid"`, `422`) |
| `GET /api/telegram/status`, `POST /bind`, `DELETE /subscribers/{id}` | `status` открыт; изменения под защитой | Управление подписками Telegram и QR-привязка |
| `GET /api/metrics` | Открыт | Экспорт метрик в формате Prometheus |

</details>

```text
IoT/
├── assets/                   # Эмблема проекта (logo.png / logo-dark.png) и фото стенда
├── IoT-Hardware/             # Прошивки ESP32-C3 (main_server, temp_sens_PC), 3D-модели STL и схемы
├── serverguard-backend/      # FastAPI + SQLite + Triage + PBKDF2 Auth + Telegram QR (notify.py)
├── IoT-frontend/             # React 19 + TypeScript + Vite + Zod 4 + симулятор sim/sim.mjs
├── .github/workflows/        # GitHub Actions CI (компиляция скетчей ESP32-C3 и проверка секретов)
├── start.py / start.bat / .sh# Кроссплатформенный единый запуск проекта
├── .env.example              # Шаблон корневого файла конфигурации
└── LICENSE                   # Лицензия MIT
```

---

## 6. Организация и команда проекта

- **Организация:** ФГБОУ ВО «Сибирский государственный университет телекоммуникаций и информатики» (**СибГУТИ**), кафедра ИВТ, учебная группа **ИКС-433** (г. Новосибирск).

| Участник | Группа | Роль | Зона ответственности |
|---|---|---|---|
| **Нгуен Зуй-Ань** | ИКС-433 | Team Lead / Hardware & Firmware | Схемотехника 2× `ESP32-C3 SuperMini`, шифрованный **ESP-NOW**, `DS18B20`/`DHT11`/`220В`, `Li-Po`, 3D-корпуса PETG |
| **Артаа Эртине** | ИКС-433 | Backend & DevOps | `FastAPI`, `SQLAlchemy (SQLite)`, движок триажа, `heartbeat_watchdog`, Prometheus `/api/metrics` |
| **Золотухин Андрей** | ИКС-433 | Frontend Web UI | Веб-дашборд `React 19 + TypeScript + Zod 4`, графики `ΔT`, редактор порогов, симулятор `sim.mjs` |

---

## 7. Лицензия

Проект распространяется под лицензией **MIT** — подробности в файле [LICENSE](./LICENSE).
Используемые open-source компоненты (`Arduino Core for ESP32` — `LGPL-2.1`, `FastAPI`/`React`/`Zod` — `MIT`, `segno`/`httpx` — `BSD-3`) совместимы с условиями распространения проекта.
