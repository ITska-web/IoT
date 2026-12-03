import { useState } from 'react'
import { MISSING, type Config, type ConfigUpdate, type Incident } from './api'
import { saveConfig, useNow, useStore } from './store'

type Tab = 'home' | 'rules' | 'nodes' | 'alert'
const na = (v: number | null | undefined) => v == null || v <= MISSING
const deg = (v: number | null) => (na(v) ? 'обрыв' : (v as number).toFixed(1) + '°C')
const hhmm = (p: { timestamp?: string; time?: string }) =>
  p.timestamp ? new Date(p.timestamp).toLocaleTimeString('ru-RU', { hour: '2-digit', minute: '2-digit' }) : (p.time ?? '').slice(0, 5)
const SEV: Record<string, string> = { OK: 'var(--ok)', WARNING: 'var(--trg)', CRITICAL: 'var(--bad)' }
const SEV_RU: Record<string, string> = { OK: 'норма', WARNING: 'предупреждение', CRITICAL: 'критично' }

function Spark({ pts }: { pts: { in: number; out: number }[] }) {
  if (pts.length < 2) return <small>Накопление данных…</small>
  const all = pts.flatMap(p => [p.in, p.out]); const lo = Math.min(...all) - 1, hi = Math.max(...all) + 1
  const line = (k: 'in' | 'out') => pts.map((p, i) => `${(i / (pts.length - 1)) * 250},${90 - ((p[k] - lo) / (hi - lo)) * 90}`).join(' ')
  return (
    <svg viewBox="0 0 250 90" width="100%">
      <polyline fill="none" stroke="var(--act)" strokeWidth="2.5" points={line('in')} />
      <polyline fill="none" stroke="var(--trg)" strokeWidth="2.5" points={line('out')} />
    </svg>)
}

const Chip = ({ icon, label, v }: { icon: string; label: string; v: boolean | null }) =>
  <div className="chip">{icon} {label}<b className={v === null ? '' : v ? 'ok' : 'bad'}>{v === null ? 'н/д' : v ? 'ОК' : 'НЕТ'}</b></div>

function Home() {
  const { status: s, hist } = useStore()
  if (!s) return <div className="card"><small>Загрузка…</small></div>
  const stale = !s.gateway_online
  const pts = hist.filter(p => !na(p.temp_in) && !na(p.temp_out)).map(p => ({ in: p.temp_in as number, out: p.temp_out as number }))
  const c = s.config
  return (<>
    {stale && <div className="alert"><b>Шлюз не отвечает {s.last_seen_sec_ago ?? '—'} с</b>Показаны последние известные данные. Возможен блэкаут или зависание роутера.</div>}
    <div className="chips">
      <Chip icon="⚡" label="220В" v={s.power_220v} /><Chip icon="📡" label="Роутер" v={s.ping_router} />
      <Chip icon="🖥" label="Сервер" v={s.ping_server} /><Chip icon="🌐" label="Инет" v={s.ping_internet} />
    </div>
    <div className={'card' + (stale ? ' stale' : '')}>
      <div className="lbl">Помещение (DHT11)</div>
      <div className="t"><span className="big">{na(s.room_temp) ? 'нет данных' : Math.round(s.room_temp as number) + '°C'}</span>
        <span className="lbl">{na(s.room_humidity) ? '' : 'Влажность ' + Math.round(s.room_humidity as number) + '%'}</span></div>
    </div>
    <div className={'card' + (stale ? ' stale' : '')}>
      <div className="t"><b>Стойка — PWS</b>{s.rack_online === false && <span className="bad lbl">нет радиосвязи</span>}</div>
      <div className="t" style={{ marginTop: 6, opacity: s.rack_online === false ? 0.45 : 1 }}>
        <span><span className="lbl">Вход</span><br /><b style={{ color: (s.temp_in ?? 0) >= c.max_temp_in ? 'var(--bad)' : 'var(--act)' }}>{deg(s.temp_in)}</b></span>
        <span><span className="lbl">Выход</span><br /><b style={{ color: (s.temp_out ?? 0) >= c.max_temp_out ? 'var(--bad)' : 'var(--trg)' }}>{deg(s.temp_out)}</b></span>
        <span><span className="lbl">ΔT</span><br /><b style={{ color: (s.delta_t ?? 0) >= c.max_delta_t ? 'var(--bad)' : undefined }}>{s.delta_t == null ? '—' : s.delta_t.toFixed(1) + '°C'}</b></span>
      </div>
      <Spark pts={pts} />
      {hist.length > 1 && <div className="t"><small>{hhmm(hist[0])}</small><small>{hhmm(hist[hist.length - 1])}</small></div>}
    </div>
    {s.active_incidents.length > 0 && <div className="card" style={{ borderLeft: `4px solid ${SEV[s.severity]}` }}>
      <b>Активных тревог: {s.active_incidents.length}</b><br /><small>{s.active_incidents[0]}</small></div>}
  </>)
}

type NumKey = 'max_temp_out' | 'max_delta_t' | 'max_temp_in' | 'max_room_temp' | 'min_humidity' | 'max_humidity' | 'send_interval_s'
const FIELDS: { k: NumKey; icon: string; title: string; sub: string; min: number; max: number; unit: string }[] = [
  { k: 'max_temp_out', icon: '🔥', title: 'Перегрев выдува', sub: 'Выход стойки ≥ порога', min: 30, max: 80, unit: '°C' },
  { k: 'max_delta_t', icon: 'Δ', title: 'Разница ΔT', sub: 'Выдув − вдув ≥ порога (отказ вентилятора)', min: 5, max: 40, unit: '°C' },
  { k: 'max_temp_in', icon: '🌡️', title: 'Вдув стойки', sub: 'Застой при холодном зале («духовка»)', min: 15, max: 45, unit: '°C' },
  { k: 'max_room_temp', icon: '🏠', title: 'Температура зала', sub: 'DHT11 ≥ порога (сбой охлаждения)', min: 18, max: 45, unit: '°C' },
  { k: 'max_humidity', icon: '💧', title: 'Влажность максимум', sub: 'Риск конденсата', min: 40, max: 95, unit: '%' },
  { k: 'min_humidity', icon: '⚡', title: 'Влажность минимум', sub: 'Риск статики', min: 5, max: 50, unit: '%' },
  { k: 'send_interval_s', icon: '⏱', title: 'Интервал отправки', sub: 'Как часто шлюз шлёт замеры', min: 2, max: 300, unit: 'с' },
]
const FIXED = [
  ['⚡', 'Пропало питание 220В', 'Критично · Telegram'], ['🛠', 'Роутер жив, сервер не отвечает', 'Критично · Telegram'],
  ['📡', 'Роутер не отвечает на пинг', 'Предупреждение · Telegram'], ['🌐', 'Нет интернета при живой сети', 'Предупреждение · Telegram'],
  ['📻', 'Нет радиосвязи с узлом стойки', 'Предупреждение · Telegram'], ['🚨', 'Шлюз молчит дольше 3 интервалов', 'Критично · Telegram'],
]

function Rules() {
  const { status: s } = useStore()
  const [draft, setDraft] = useState<ConfigUpdate>({}); const [msg, setMsg] = useState<{ ok: boolean; t: string }>()
  if (!s) return <div className="card"><small>Загрузка…</small></div>
  const cfg: Config = s.config; const dirty = Object.keys(draft).length > 0
  const val = <K extends keyof ConfigUpdate>(k: K) => (draft[k] ?? cfg[k] ?? 0) as NonNullable<ConfigUpdate[K]>
  return (<>
    <div className="sec" style={{ color: 'var(--trg)' }}>● ПОРОГИ — хранятся на сервере</div>
    {FIELDS.map(f => (
      <div key={f.k} className="card">
        <div className="t"><span><b>{f.icon} {f.title}</b><br /><small>{f.sub}</small></span>
          <b style={{ color: f.k in draft ? 'var(--trg)' : undefined }}>{val(f.k)} {f.unit}</b></div>
        <input type="range" min={f.min} max={f.max} value={val(f.k)} onChange={e => setDraft({ ...draft, [f.k]: +e.target.value })} />
      </div>))}
    <div className="card"><div className="lbl">IP проверяемого сервера (пинг)</div>
      <input value={val('ping_target_ip')} onChange={e => setDraft({ ...draft, ping_target_ip: e.target.value })} /></div>
    <button className="btn" disabled={!dirty} onClick={async () => {
      try { await saveConfig(draft); setDraft({}); setMsg({ ok: true, t: 'Сохранено на сервере' }) }
      catch (e) {
        const zod = e instanceof Error && e.name === 'ZodError'
        const forbidden = e instanceof Error && e.message === 'HTTP 403'
        setMsg({ ok: false, t: zod ? 'Проверь значения (IP или диапазон)' : forbidden ? 'Сервер отказал: неверный ключ X-API-Key' : 'Не удалось сохранить: ' + String(e) })
      }
    }}>СОХРАНИТЬ</button>
    {msg && <small className={msg.ok ? 'ok' : 'bad'}>{msg.t}</small>}
    <div className="sec" style={{ color: 'var(--act)' }}>● ФИКСИРОВАННЫЕ ПРАВИЛА (в коде сервера)</div>
    {FIXED.map(([i, t, sub]) => <div key={t} className="item lock"><div className="ic" style={{ background: 'var(--act)' }}>{i}</div><div><b style={{ fontSize: 13 }}>{t}</b><br /><small>{sub}</small></div></div>)}
    <small>Одинаковый алерт повторяется не чаще раза в 2 минуты; ЧП по 220В отправляется сразу.</small>
  </>)
}

function Nodes() {
  const { status: s } = useStore()
  if (!s) return <div className="card"><small>Загрузка…</small></div>
  const row = (icon: string, title: string, sub: string, ok: boolean | null) =>
    <div className="item"><div className="ic" style={{ background: ok === false ? 'var(--bad)' : 'var(--con)' }}>{icon}</div>
      <div><b style={{ fontSize: 13 }}>{title}</b><br /><small>{sub}</small></div>
      <b className={ok === false ? 'bad' : ok ? 'ok' : ''} style={{ marginLeft: 'auto' }}>{ok === null ? 'н/д' : ok ? 'online' : 'offline'}</b></div>
  return (<>
    {row('🛰', 'Главный модуль (шлюз)', s.last_seen_sec_ago == null ? 'Данных ещё не было' : `Последний сигнал: ${s.last_seen_sec_ago} с назад`, s.gateway_online)}
    {row('🌡️', 'Узел стойки', s.rack_node_mac ? `MAC ${s.rack_node_mac} · ESP-NOW · 2× DS18B20` : 'ESP-NOW · 2× DS18B20', s.rack_online)}
    {row('🖥', `Сервер ${s.config.ping_target_ip}`, 'Пинг со шлюза', s.ping_server)}
    <small>Узел стойки сам находит шлюз по радиоканалу и привязывается к нему — ручное подключение не нужно.</small>
  </>)
}

function Alert() {
  const { status: s, incidents } = useStore()
  if (!s) return <div className="card"><small>Нет данных</small></div>
  return (<>
    {!s.gateway_online && <div className="alert"><b>ШЛЮЗ НЕ ОТВЕЧАЕТ</b>Нет сигнала {s.last_seen_sec_ago ?? '—'} с. Возможен блэкаут или зависание роутера.</div>}
    {s.active_incidents.map((i, k) => <div key={k} className="card" style={{ borderLeft: `4px solid ${SEV[s.severity]}` }}><p style={{ fontSize: 13 }}>{i}</p></div>)}
    {s.gateway_online && s.active_incidents.length === 0 && <div className="card ok">Всё штатно. Активных тревог нет.</div>}
    <div className="sec" style={{ color: 'var(--act)' }}>● ЖУРНАЛ СОБЫТИЙ</div>
    {incidents.length === 0 && <small>Событий пока нет</small>}
    {incidents.map((e: Incident) => (
      <div key={e.id} className="item" style={{ alignItems: 'flex-start' }}>
        <span className="sev" style={{ background: SEV[e.severity] }}>{SEV_RU[e.severity]}</span>
        <div><small>{new Date(e.timestamp).toLocaleString('ru-RU')}</small><br /><span style={{ fontSize: 12 }}>{e.message}</span></div>
      </div>))}
    <small>Уведомления отправляет сервер в Telegram.</small>
  </>)
}

export default function App() {
  const { status: s, okAt } = useStore(); const now = useNow(); const [tab, setTab] = useState<Tab>('home')
  const offline = now - okAt > 10_000
  const n = s?.active_incidents.length ?? 0
  const emergency = !!s && (!s.gateway_online || s.severity === 'CRITICAL')
  const tabs: [Tab, string, string][] = [['home', '🏠', 'Главная'], ['rules', '⚙️', 'Правила'], ['nodes', '📡', 'Узлы'], ['alert', '🚨', 'ЧП']]
  return (
    <div className="app">
      <div className={'bar' + (emergency ? ' bad' : '')}>🛡️<div>ClimatGuard<small>{emergency ? 'Требуется реакция' : 'Серверная'}</small></div></div>
      {offline && <div className="banner">{okAt ? 'Нет связи с сервером — данные не обновляются' : 'Подключение к серверу…'}</div>}
      <main>{tab === 'home' ? <Home /> : tab === 'rules' ? <Rules /> : tab === 'nodes' ? <Nodes /> : <Alert />}</main>
      <nav>{tabs.map(([k, i, l]) => <button key={k} className={tab === k ? 'on' : ''} onClick={() => setTab(k)}>
        <span>{i}</span>{l}{k === 'alert' && n > 0 && <span className="badge" style={{ display: 'inline' }}>{n}</span>}</button>)}</nav>
    </div>)
}
