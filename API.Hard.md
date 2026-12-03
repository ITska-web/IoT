Что уже хорошо
Сервер реально запускается (import app.main проходит без ошибок).
/api/sync отдаёт interval_s: 10 — плата теперь понимает интервал.
/api/telemetry принимает все 12 полей от ESP32 без ошибок (battery_v опционален).
Добавлены /api/metrics (Prometheus), фоновый heartbeat_watchdog (> 30 с) и нормальный CORS.
Что всё ещё сломано в 1c0028c (проверено тестом)

Сайт НЕ увидит ни одной аварии (severity: "OK" при блэкауте!):

В main.py написано from app.triage import _previous_active_incidents, а в triage.py эта переменная переприсваивается (_previous_active_incidents = incidents).
Из-за этого в main.py навсегда остаётся старый пустой список [].
Проверил тестом при power_220v: false: POST /api/telemetry отвечает CRITICAL, а GET /api/status сразу же отдаёт {'severity': 'OK', 'active_incidents': []}.

Спам одинаковых аварий в журнал (GET /api/incidents):

После 2 одинаковых пакетов в БД записалось 2 одинаковых инцидента (POWER_LOSS). За час простоя таблица забьётся сотнями копий — нужно писать Incident только при переходе в аварию, а не каждые 10 секунд.

В Git случайно залили .venv/, .env и базу данных:

В коммит 1c0028c попала вся папка serverguard-backend/.venv/ (сотни мегабайт Linux-пакетов), __pycache__/, serverguard.db* и файл .env с токеном/ID. Их нужно удалить из репозитория и добавить в .gitignore.

.env не читается при запуске:

В app/config.py у Settings(BaseSettings) нет model_config = SettingsConfigDict(env_file=".env"), поэтому настройки из файла .env при обычном запуске uvicorn не подхватываются. А при пустом SERVERGUARD_API_KEY запрос POST /api/config пускает вообще без ключа.

Мелочи для ESP32:

POST /api/telemetry не возвращает interval_s (смена интервала с сайта доедет до платы только после перезагрузки).
В triage.py при rack_online=false стоит явно пропускать расчёт перегрева/delta_t.
Что передать бэкендеру (в 3 строчки)
В main.py брать активные инциденты через модуль (import app.triage as triage -> triage._previous_active_incidents), иначе сайт всегда видит OK и [].
Убрать из Git .venv/, .env, serverguard.db* и __pycache__/.
Подключить чтение .env в config.py и не плодить дубли в Incident на каждом пакете.