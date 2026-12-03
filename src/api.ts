// Контракт с бэкендом (ветка backend, после ответа Артаа).
// GET /api/status, GET /api/history?limit=&hours=, GET /api/incidents?limit=, POST /api/config (X-API-Key)
import { z } from 'zod'

export const BASE: string = import.meta.env?.VITE_API_URL ?? ''
// Ключ лучше не держать во фронте: см. API.md (прокси на бэкенде). Здесь только для локальной разработки.
export const API_KEY: string = import.meta.env?.VITE_API_KEY ?? ''
export const MISSING = -50 // датчик ≤ -50 = обрыв; бэкенд теперь отдаёт такие значения как null

const Sev = z.enum(['OK', 'WARNING', 'CRITICAL'])
const N = z.number().nullable()
const B = z.boolean().nullable()

export const Config = z.object({
  send_interval_s: z.number(), ping_target_ip: z.string(),
  max_room_temp: z.number(), max_temp_in: z.number(), max_temp_out: z.number(), max_delta_t: z.number(),
  min_humidity: z.number().nullable().optional(), max_humidity: z.number().nullable().optional(),
})
export const Status = z.object({
  gateway_online: z.boolean(),
  last_seen_sec_ago: z.number().nullable(),
  severity: Sev.default('OK'),
  power_220v: B, battery_v: N.optional(),
  room_temp: N, room_humidity: N,
  rack_node_mac: z.string().nullable().optional(),
  rack_online: B,
  temp_in: N, temp_out: N, delta_t: N,
  ping_router: B, ping_server: B, ping_internet: B,
  active_incidents: z.array(z.string()).default([]),
  config: Config,
})
export const HistoryPt = z.object({
  timestamp: z.string().optional(), time: z.string().optional(),
  temp_in: N, temp_out: N, delta_t: N, room_temp: N,
})
export const Incident = z.object({
  id: z.number(), timestamp: z.string(), severity: Sev, type: z.string(), message: z.string(),
})
// Что можно менять. Диапазоны — защита от опечаток
export const ConfigUpdate = z.object({
  send_interval_s: z.number().int().min(2).max(300),
  ping_target_ip: z.string().regex(/^(25[0-5]|2[0-4]\d|1?\d?\d)(\.(25[0-5]|2[0-4]\d|1?\d?\d)){3}$/, 'Некорректный IPv4'),
  max_room_temp: z.number().min(0).max(100), max_temp_in: z.number().min(0).max(100),
  max_temp_out: z.number().min(0).max(120), max_delta_t: z.number().min(1).max(100),
  min_humidity: z.number().min(0).max(100), max_humidity: z.number().min(0).max(100),
}).partial().strict()

export type Status = z.infer<typeof Status>
export type Config = z.infer<typeof Config>
export type HistoryPt = z.infer<typeof HistoryPt>
export type Incident = z.infer<typeof Incident>
export type ConfigUpdate = z.infer<typeof ConfigUpdate>

export async function req<T>(path: string, schema: z.ZodType<T>, init?: RequestInit): Promise<T> {
  const ctl = new AbortController(); const to = setTimeout(() => ctl.abort(), 4000)
  try {
    const r = await fetch(BASE + path, { ...init, signal: ctl.signal })
    if (!r.ok) throw new Error(`HTTP ${r.status}`)
    return schema.parse(await r.json())
  } finally { clearTimeout(to) }
}
