«Андрей, всё поправил:
Формат плоский: POST /api/telemetry и /api/sync принимают плоские данные, 422 ушла.
В /api/status добавлено поле severity ("OK", "WARNING", "CRITICAL"), а пустые датчики отдаются как null, а не 0.0.
В /api/history время теперь в полном формате ISO-8601 (timestamp.isoformat()) + есть параметр ?hours=.
Добавлен журнал событий: GET /api/incidents?limit=50.
В POST /api/config передавай заголовок X-API-Key: serverguard_secret_key_2026, добавлены поля min_humidity и max_humidity.
Округление delta_t теперь строго до 1 знака на сервере».