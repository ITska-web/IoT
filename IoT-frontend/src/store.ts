import { useEffect, useState, useSyncExternalStore } from 'react'
import { z } from 'zod'
import { ConfigUpdate, HistoryPt, Incident, Status, TgStatus, BindStart, req } from './api'

type State = { status?: Status; hist: HistoryPt[]; incidents: Incident[]; okAt: number; tg?: TgStatus }
let s: State = { hist: [], incidents: [], okAt: 0 }
const subs = new Set<() => void>()
const set = (p: Partial<State>) => { s = { ...s, ...p }; subs.forEach(f => f()) }

export async function pollStatus() {
  try { set({ status: await req('/api/status', Status), okAt: Date.now() }) } catch { /* okAt не обновляется → баннер */ }
}
async function pollHistory() {
  try { set({ hist: await req('/api/history?limit=60', z.array(HistoryPt)) }) } catch { /* ignore */ }
}
export async function pollTelegram() {
  try { set({ tg: await req('/api/telegram/status', TgStatus) }) } catch { /* ignore */ }
}
export async function startBind(): Promise<BindStart> {
  return req('/api/telegram/bind', BindStart, { method: 'POST' })
}
export async function cancelBind() {
  await req('/api/telegram/bind/cancel', z.object({ status: z.string() }).passthrough(), { method: 'POST' })
  await pollTelegram()
}
export async function removeSubscriber(id: number) {
  await req(`/api/telegram/subscribers/${id}`, z.object({ status: z.string() }).passthrough(), { method: 'DELETE' })
  await pollTelegram()
}
async function pollIncidents() {
  try { set({ incidents: await req('/api/incidents?limit=50', z.array(Incident)) }) } catch { /* ignore */ }
}
pollStatus(); pollHistory(); pollIncidents(); pollTelegram()
setInterval(pollTelegram, 2000)
setInterval(pollStatus, 3000)
setInterval(pollHistory, 10000)
setInterval(pollIncidents, 10000)

export const useStore = () => useSyncExternalStore(
  f => { subs.add(f); return () => { subs.delete(f) } }, () => s)

export const useNow = (ms = 1000) => {
  const [n, setN] = useState(Date.now())
  useEffect(() => { const i = setInterval(() => setN(Date.now()), ms); return () => clearInterval(i) }, [ms])
  return n
}

// Частичное обновление порогов: уходят только изменённые поля. Ключ добавляет прокси, не браузер
export async function saveConfig(patch: ConfigUpdate) {
  const body = ConfigUpdate.parse(patch)
  await req('/api/config', z.object({ status: z.string().optional() }).passthrough(), {
    method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body),
  })
  await pollStatus()
}
