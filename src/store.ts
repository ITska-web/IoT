import { useEffect, useState, useSyncExternalStore } from 'react'
import { z } from 'zod'
import { API_KEY, ConfigUpdate, HistoryPt, Incident, Status, req } from './api'

type State = { status?: Status; hist: HistoryPt[]; incidents: Incident[]; okAt: number }
let s: State = { hist: [], incidents: [], okAt: 0 }
const subs = new Set<() => void>()
const set = (p: Partial<State>) => { s = { ...s, ...p }; subs.forEach(f => f()) }

export async function pollStatus() {
  try { set({ status: await req('/api/status', Status), okAt: Date.now() }) } catch { /* okAt не обновляется → баннер */ }
}
async function pollHistory() {
  try { set({ hist: await req('/api/history?limit=60', z.array(HistoryPt)) }) } catch { /* ignore */ }
}
async function pollIncidents() {
  try { set({ incidents: await req('/api/incidents?limit=50', z.array(Incident)) }) } catch { /* ignore */ }
}
pollStatus(); pollHistory(); pollIncidents()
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

// Частичное обновление порогов: уходят только изменённые поля, с ключом X-API-Key
export async function saveConfig(patch: ConfigUpdate) {
  const body = ConfigUpdate.parse(patch)
  const headers: Record<string, string> = { 'content-type': 'application/json' }
  if (API_KEY) headers['X-API-Key'] = API_KEY
  await req('/api/config', z.object({ status: z.string().optional() }).passthrough(), {
    method: 'POST', headers, body: JSON.stringify(body),
  })
  await pollStatus()
}
