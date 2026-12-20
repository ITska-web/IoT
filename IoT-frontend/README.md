# ClimatGuard — фронтенд (Vite + React + TypeScript)

Работает с бэкендом ветки `backend` (FastAPI): `GET /api/status` (3 с), `GET /api/history` (10 с), `GET /api/incidents` (10 с), `POST /api/config`. Пороги и логика тревог живут на сервере.

## Запуск
```
cp .env.example .env     # указать VITE_PROXY и SERVERGUARD_API_KEY
npm i
npm run dev              # /api проксируется на VITE_PROXY, ключ добавляется на сервере dev
```
Без бэкенда: `npm run sim` (мок на :8000, принимает ключ `SERVERGUARD_API_KEY` или `serverguard_secret_key_2026`).

Ключ X-API-Key добавляет прокси (vite.config.ts), в браузер он не попадает. В проде то же должен делать reverse-proxy.

## Структура
- `src/api.ts` — zod-схемы и `req()` с таймаутом.
- `src/store.ts` — опрос, хранилище, `saveConfig()`.
- `src/App.tsx` — экраны: Главная, Правила, Узлы, ЧП (журнал событий).
- `sim/sim.mjs` — мок бэкенда.
- `API.md` — контракт и известные проблемы бэкенда.
