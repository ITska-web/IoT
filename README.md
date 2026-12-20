# ServerGuard IoT — Hardware & Embedded Firmware

🌐 **Language:** Русский | [English version (README.en.md)](./README.en.md)

**Ветка разработки аппаратной части (Hardware & Circuit Design)**  
**Разработчик:** Нгуен Зуй-Ань  
**Команда проекта:** Нгуен Зуй-Ань (Hardware), Артаа Эртине (Backend), Золотухин Андрей (Frontend)

---

## О модуле Hardware

Аппаратный комплекс **ServerGuard IoT** — это энергонезависимый внешний сторож для серверных стоек без аппаратного интерфейса IPMI. Комплекс решает проблему «слепых» инцидентов (падение сервера, отключение фазы 220В, зависание сетевого шлюза или локальный перегрев внутри шкафа).

### Ключевые архитектурные принципы:
1. **Двухуровневая топология с «узким горлышком» (Choke Point):**
   - **Узел №1 (`temp_sens_PC`, локальный датчик стойки):** работает в закрытом радиоконтуре **ESP-NOW** без IP-адреса и без подключения к корпоративному Wi-Fi.
   - **Узел №2 (`main_server`, MAIN-шлюз):** единственная точка выхода в сеть, оснащённая резервным `Li-Po` питанием, контролем 220В, датчиком климата зала (`DHT11`) и модулем «Тройного пинга».
2. **Принцип Single Source of Truth (Единый источник истины):**
   - Аппаратные узлы отвечают **строго за сбор и доставку «сырых» физических метрик** (`Data Plane`).
   - Все пороговые значения (`maxIn`, `maxOut`, `maxDelta`) и правила триггеров хранятся и обрабатываются **исключительно на стороне Backend-сервера (`Control Plane`)**.

---

## Спецификация компонентов

| № | Компонент | Кол-во | Назначение и пин |
| :-: | :--- | :-: | :--- |
| 1 | **ESP32-C3 SuperMini (`ESP32C3FH4`, 4MB)** | 2 шт. | Микроконтроллеры Узла стойки и MAIN-шлюза |
| 2 | **Термозонд `DS18B20` IP67 + адаптер 4,7 кОм** | 2 компл. | Узел стойки: **`GPIO2`** (вдув `temp_in`), **`GPIO3`** (выдув `temp_out`) |
| 3 | **Модуль `DHT11` (`KY-015`, 3 пина)** | 1 шт. | MAIN-шлюз: **`GPIO4`** — температура и влажность помещения |
| 4 | **Датчик напряжения `0–25V DC` (делитель 1:5)** | 1 шт. | MAIN-шлюз: **`GPIO0` (`ADC1_CH0`)** — контроль наличия 220В через 5В БП |
| 5 | **Модуль заряда и защиты `TP4056 Type-C`** | 1 шт. | Контроллер заряда резервного АКБ и бесперебойного питания |
| 6 | **Аккумулятор `Li-Po 3.7V` (`603450`, 1100 мАч)** | 1 шт. | Резервный буфер питания MAIN-шлюза (до 2–4 ч работы при блэкауте) |
| 7 | **Корпус РЭА (`75 × 50 × 25 мм`, PETG)** | 2 шт. | Защитные боксы на неодимовых магнитах (без сверления стоек) |

---

## Скрытие паролей, ключей и MAC-адресов (`.env` / `env.h`)

Реальные Wi-Fi пароли, IP сервера и MAC-адреса **не хранятся в Git** — файлы `.env` и `env.h` добавлены в `.gitignore`:

1. Скопируйте шаблоны:
   - в корне репозитория: `.env.example` → `.env`
   - в скетче шлюза: `devices/main_server/arduino/env.example.h` → `devices/main_server/arduino/env.h`
   - в скетче узла стойки: `devices/temp_sens_PC/arduino/env.example.h` → `devices/temp_sens_PC/arduino/env.h`
2. Впишите туда свои `WIFI_SSID`, `WIFI_PASS` (сеть **2.4 ГГц**), `BACKEND_URL`, `GATEWAY_MAC`, `RACK_NODE_MAC` и 16-байтные ключи шифрования ESP-NOW (`ESPNOW_PMK`, `ESPNOW_LMK` — должны совпадать на обеих платах).
3. `config.h` автоматически подхватывает `env.h` через `#if __has_include("env.h")`.

---

## Что нужно для прошивки (Arduino IDE 2.x)

### 1. Платформа и настройки платы
* **URL менеджера плат:** `https://espressif.github.io/arduino-esp32/package_esp32_index.json`
* **Ядро:** `esp32` by Espressif Systems (проверено на **4.0.0**)
* **Плата:** `ESP32C3 Dev Module`
* **Обязательные параметры в меню `Tools`:**
  * `USB CDC On Boot`: **`Enabled`** *(иначе Serial Monitor будет пустым)*
  * `Flash Mode`: **`DIO`**
  * Скорость Serial Monitor: **`115200 baud`**

### 2. Необходимые библиотеки (Library Manager)
* `ArduinoJson` (`>= 7.4.3`) — Benoit Blanchon
* `OneWire` (`>= 2.3.8`) — Jim Studt / Paul Stoffregen
* `DallasTemperature` (`>= 4.0.6`) — Miles Burton
* `DHT sensor library` (`>= 1.4.7`) — Adafruit
* `Adafruit Unified Sensor` (`>= 1.1.15`) — Adafruit *(зависимость для DHT)*
* `ESP32Ping` (`1.7`) — Marian Craciunescu ([GitHub](https://github.com/marian-craciunescu/ESP32Ping))

### 3. Порядок прошивки
> [!NOTE]
> Arduino IDE требует, чтобы имя папки совпадало с именем главного `.ino`-файла (`main_gateway/main_gateway.ino` и `rack_node/rack_node.ino`).

1. Прошейте `devices/main_server/arduino/main_gateway.ino` (предварительно заполнив `env.h`).
2. Откройте Serial Monitor (`115200` baud) и скопируйте выведенный **`Gateway MAC`**.
3. Впишите этот MAC в `GATEWAY_MAC` внутри `devices/temp_sens_PC/arduino/env.h` и прошейте `devices/temp_sens_PC/arduino/rack_node.ino`.

---

## Физическая схема подключения (Pinout)

### Main_server (`iot_main`)
![Main server wiring](images/1.png)

### Temp_sens_PC (`iot_temp`)
![Rack node wiring](images/2.png)

---

## Сетевой цикл, DHCP и JSON-контракты

### Этап 1. Первичная настройка
1. **Узел стойки $\leftrightarrow$ MAIN-шлюз:** работает поверх **ESP-NOW** на уровне MAC-адресов. Узел стойки сам сканирует каналы `1..13` и находит MAIN-шлюз.
2. **Смартфон $\leftrightarrow$ MAIN-шлюз (Captive Portal):** если `USE_HARDCODED_WIFI = false`, при отсутствии сохранённых настроек шлюз поднимает точку **`ServerGuard-Setup`** (`192.168.4.1`) для ввода `ssid`, `pass` и `backend_url`.

### Этап 2. Вход в сеть по DHCP роутера
При подключении к Wi-Fi роутеру шлюз получает свой `gateway_ip` и IP роутера (`WiFi.gatewayIP()`), который используется первой точкой в «Тройном пинге».

### Этап 3. Синхронизация (`POST /api/sync`)
```json
{
  "event": "gateway_sync",
  "gateway_mac": "34:85:18:A1:B2:C3",
  "gateway_ip": "192.168.1.45",
  "gateway_rssi": -55
}
```
Ответ (`200 OK`):
```json
{
  "status": "synced",
  "interval_s": 10,
  "ping_target_ip": "192.168.1.50"
}
```

### Этап 4. Отправка телеметрии (`POST /api/telemetry`)
Отправляется каждые `interval_s` секунд (по умолчанию `10 с`) или **мгновенно ($\le 100$ мс)** при пропадании 220В (`emergency: true`). Отсутствующие датчики передаются как `-127.0` (температура) или `-1.0` (влажность).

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
