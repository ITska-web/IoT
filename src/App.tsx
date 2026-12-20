import { useEffect, useState } from 'react'
import { MISSING, type Config, type ConfigUpdate, type Incident, type BindStart } from './api'
import { cancelBind, removeSubscriber, saveConfig, startBind, useNow, useStore } from './store'

type Tab = 'home' | 'rules' | 'nodes' | 'alert' | 'notify'
const na = (v: number | null | undefined) => v == null || v <= MISSING
const deg = (v: number | null) => (na(v) ? 'нет данных' : (v as number).toFixed(1) + ' °C')
const yn = (v: boolean | null) => (v === null ? 'нет данных' : v ? 'норма' : 'нет')
const hhmm = (p: { timestamp?: string; time?: string }) =>
  p.timestamp ? new Date(p.timestamp).toLocaleTimeString('ru-RU', { hour: '2-digit', minute: '2-digit' }) : (p.time ?? '').slice(0, 5)
const SEV_RU: Record<string, string> = { OK: 'норма', WARNING: 'предупреждение', CRITICAL: 'критично' }

function Chart({ pts }: { pts: { in: number; out: number }[] }) {
  if (pts.length < 2) return <p className="muted">Накапливаются данные</p>
  const all = pts.flatMap(p => [p.in, p.out]); const lo = Math.min(...all) - 1, hi = Math.max(...all) + 1
  const line = (k: 'in' | 'out') => pts.map((p, i) => `${(i / (pts.length - 1)) * 250},${90 - ((p[k] - lo) / (hi - lo)) * 90}`).join(' ')
  return (
    <svg viewBox="0 0 250 90" width="100%" role="img" aria-label="График температур вдува и выдува">
      <polyline fill="none" stroke="var(--mut)" strokeWidth="1.5" points={line('in')} />
      <polyline fill="none" stroke="var(--tx)" strokeWidth="1.5" points={line('out')} />
    </svg>)
}

function Home() {
  const { status: s, hist } = useStore()
  if (!s) return <section><p className="muted">Загрузка</p></section>
  const stale = !s.gateway_online
  const pts = hist.filter(p => !na(p.temp_in) && !na(p.temp_out)).map(p => ({ in: p.temp_in as number, out: p.temp_out as number }))
  const c = s.config
  const hot = (v: number | null, lim: number) => (v ?? 0) >= lim
  return (<>
    {stale && <div className="notice"><b>Шлюз не отвечает уже {s.last_seen_sec_ago ?? '-'} с</b>Показаны последние известные данные. Возможны пропажа питания или зависание роутера.</div>}

    <section>
      <h2>Сеть и питание</h2>
      <div className="row"><span className="k">Питание 220 В</span><span className={'v' + (s.power_220v === false ? ' alert' : '')}>{yn(s.power_220v)}</span></div>
      <div className="row"><span className="k">Роутер</span><span className={'v' + (s.ping_router === false ? ' alert' : '')}>{yn(s.ping_router)}</span></div>
      <div className="row"><span className="k">Сервер {c.ping_target_ip}</span><span className={'v' + (s.ping_server === false ? ' alert' : '')}>{yn(s.ping_server)}</span></div>
      <div className="row"><span className="k">Интернет</span><span className={'v' + (s.ping_internet === false ? ' alert' : '')}>{yn(s.ping_internet)}</span></div>
    </section>

    <section>
      <h2>Помещение, DHT11</h2>
      <div className="big">{na(s.room_temp) ? 'нет данных' : Math.round(s.room_temp as number) + ' °C'}</div>
      <p className="muted">{na(s.room_humidity) ? 'влажность нет данных' : 'влажность ' + Math.round(s.room_humidity as number) + ' %'}</p>
    </section>

    <section>
      <h2>Стойка, PWS{s.rack_online === false ? ', нет радиосвязи' : ''}</h2>
      <div className="trio">
        <div><div className="k">Вдув</div><div className={'v' + (hot(s.temp_in, c.max_temp_in) ? ' alert' : '')}>{deg(s.temp_in)}</div></div>
        <div><div className="k">Выдув</div><div className={'v' + (hot(s.temp_out, c.max_temp_out) ? ' alert' : '')}>{deg(s.temp_out)}</div></div>
        <div><div className="k">ΔT</div><div className={'v' + (hot(s.delta_t, c.max_delta_t) ? ' alert' : '')}>{s.delta_t == null ? 'нет данных' : s.delta_t.toFixed(1) + ' °C'}</div></div>
      </div>
      <div style={{ marginTop: 16, opacity: stale ? 0.5 : 1 }}><Chart pts={pts} /></div>
      {hist.length > 1 && <div className="muted" style={{ display: 'flex', justifyContent: 'space-between' }}><span>{hhmm(hist[0])}</span><span>{hhmm(hist[hist.length - 1])}</span></div>}
    </section>

    {s.active_incidents.length > 0 && <section>
      <h2>Активные тревоги: {s.active_incidents.length}</h2>
      {s.active_incidents.map((t, i) => <p key={i} className="row" style={{ display: 'block', color: 'var(--alert)' }}>{t}</p>)}
    </section>}
  </>)
}

type NumKey = 'max_temp_out' | 'max_delta_t' | 'max_temp_in' | 'max_room_temp' | 'min_humidity' | 'max_humidity' | 'send_interval_s'
const FIELDS: { k: NumKey; title: string; sub: string; min: number; max: number; unit: string }[] = [
  { k: 'max_temp_out', title: 'Перегрев выдува', sub: 'выход стойки не ниже порога', min: 30, max: 80, unit: '°C' },
  { k: 'max_delta_t', title: 'Разница выдув минус вдув', sub: 'признак отказа вентилятора', min: 5, max: 40, unit: '°C' },
  { k: 'max_temp_in', title: 'Вдув стойки', sub: 'застой при холодном зале', min: 15, max: 45, unit: '°C' },
  { k: 'max_room_temp', title: 'Температура зала', sub: 'сбой охлаждения', min: 18, max: 45, unit: '°C' },
  { k: 'max_humidity', title: 'Влажность, максимум', sub: 'риск конденсата', min: 40, max: 95, unit: '%' },
  { k: 'min_humidity', title: 'Влажность, минимум', sub: 'риск статического разряда', min: 5, max: 50, unit: '%' },
  { k: 'send_interval_s', title: 'Интервал отправки', sub: 'как часто шлюз присылает замеры', min: 2, max: 300, unit: 'с' },
]
const FIXED: [string, string][] = [
  ['Пропало питание 220 В', 'критично, Telegram'],
  ['Роутер жив, сервер не отвечает', 'критично, Telegram'],
  ['Роутер не отвечает на пинг', 'предупреждение, Telegram'],
  ['Нет интернета при живой сети', 'предупреждение, Telegram'],
  ['Нет радиосвязи с узлом стойки', 'предупреждение, Telegram'],
  ['Шлюз молчит дольше трёх интервалов', 'критично, Telegram'],
]

function Rules() {
  const { status: s } = useStore()
  const [draft, setDraft] = useState<ConfigUpdate>({}); const [msg, setMsg] = useState<{ ok: boolean; t: string }>()
  if (!s) return <section><p className="muted">Загрузка</p></section>
  const cfg: Config = s.config; const dirty = Object.keys(draft).length > 0
  const val = <K extends keyof ConfigUpdate>(k: K) => (draft[k] ?? cfg[k] ?? 0) as NonNullable<ConfigUpdate[K]>
  return (<>
    <section>
      <h2>Пороги, хранятся на сервере</h2>
      {FIELDS.map(f => (
        <div key={f.k} className={'field' + (f.k in draft ? ' changed' : '')}>
          <div className="top">
            <span>{f.title}<small>{f.sub}</small></span>
            <b>{val(f.k)} {f.unit}</b>
          </div>
          <input type="range" min={f.min} max={f.max} value={val(f.k)} aria-label={f.title}
            onChange={e => setDraft({ ...draft, [f.k]: +e.target.value })} />
        </div>))}
      <div className="field">
        <div className="top"><span>IP проверяемого сервера<small>адрес для пинга со шлюза</small></span></div>
        <input value={val('ping_target_ip')} aria-label="IP для пинга" onChange={e => setDraft({ ...draft, ping_target_ip: e.target.value })} />
      </div>
    </section>

    <section>
      <button className="action" disabled={!dirty} onClick={async () => {
        try { await saveConfig(draft); setDraft({}); setMsg({ ok: true, t: 'Сохранено на сервере' }) }
        catch (e) {
          const zod = e instanceof Error && e.name === 'ZodError'
          const forbidden = e instanceof Error && e.message === 'HTTP 403'
          setMsg({ ok: false, t: zod ? 'Проверьте значения: IP или диапазон' : forbidden ? 'Сервер отказал в доступе: проверьте SERVERGUARD_API_KEY в настройках прокси' : 'Не удалось сохранить: ' + String(e) })
        }
      }}>Сохранить пороги</button>
      {msg && <p className={'status-line ' + (msg.ok ? '' : 'alert')} style={msg.ok ? undefined : { color: 'var(--alert)' }}>{msg.t}</p>}
    </section>

    <section>
      <h2>Фиксированные правила, в коде сервера</h2>
      {FIXED.map(([t, sub]) => <div key={t} className="row"><span>{t}<span className="sub">{sub}</span></span></div>)}
      <p className="note">Одинаковый алерт повторяется не чаще раза в две минуты. Отключение 220 В отправляется сразу.</p>
    </section>
  </>)
}

function Nodes() {
  const { status: s } = useStore()
  if (!s) return <section><p className="muted">Загрузка</p></section>
  return (<>
    <section>
      <h2>Устройства</h2>
      <div className="row"><span>Главный модуль, шлюз<span className="sub">{s.last_seen_sec_ago == null ? 'данных ещё не было' : `последний сигнал ${s.last_seen_sec_ago} с назад`}</span></span><span className={'v' + (s.gateway_online ? '' : ' alert')}>{s.gateway_online ? 'на связи' : 'молчит'}</span></div>
      <div className="row"><span>Узел стойки, ESP-NOW<span className="sub">{s.rack_node_mac ? `MAC ${s.rack_node_mac}, два датчика DS18B20` : 'два датчика DS18B20'}</span></span><span className={'v' + (s.rack_online === false ? ' alert' : '')}>{s.rack_online === null ? 'нет данных' : s.rack_online ? 'на связи' : 'нет связи'}</span></div>
      <div className="row"><span>Сервер, пинг со шлюза<span className="sub">{s.config.ping_target_ip}</span></span><span className={'v' + (s.ping_server === false ? ' alert' : '')}>{yn(s.ping_server)}</span></div>
    </section>
    <p className="note">Узел стойки сам находит шлюз по радиоканалу. Вручную подключать ничего не нужно.</p>
  </>)
}

function Alert() {
  const { status: s, incidents } = useStore()
  if (!s) return <section><p className="muted">Нет данных</p></section>
  return (<>
    {!s.gateway_online && <div className="notice"><b>Шлюз не отвечает</b>Нет сигнала {s.last_seen_sec_ago ?? '-'} с. Возможны блэкаут или зависание роутера.</div>}
    <section>
      <h2>Сейчас</h2>
      {s.active_incidents.length === 0 && s.gateway_online && <p className="row" style={{ display: 'block' }}>Всё в норме, активных тревог нет.</p>}
      {s.active_incidents.map((t, i) => <p key={i} className="row" style={{ display: 'block', color: 'var(--alert)' }}>{t}</p>)}
    </section>
    <section>
      <h2>Журнал событий</h2>
      {incidents.length === 0 && <p className="muted">Событий пока нет</p>}
      {incidents.map((e: Incident) => (
        <div key={e.id} className={'ev' + (e.severity === 'CRITICAL' ? ' crit' : '')}>
          <time>{new Date(e.timestamp).toLocaleString('ru-RU', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' })}<br />{SEV_RU[e.severity]}</time>
          <span>{e.message}</span>
        </div>))}
    </section>
    <p className="note">Уведомления отправляет сервер в Telegram.</p>
  </>)
}

function Notify() {
  const { tg } = useStore()
  const [bind, setBind] = useState<BindStart | null>(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const [left, setLeft] = useState(0)
  const active = !!tg?.bind.active

  useEffect(() => {
    if (!bind) return
    const tick = () => setLeft(Math.max(0, Math.round((Date.parse(bind.expires_at) - Date.now()) / 1000)))
    tick(); const i = setInterval(tick, 1000); return () => clearInterval(i)
  }, [bind])
  useEffect(() => { if (!active) setBind(null) }, [active])

  if (!tg) return <section><p className="muted">Загрузка</p></section>
  const mins = String(Math.floor(left / 60)).padStart(2, '0'), secs = String(left % 60).padStart(2, '0')
  return (<>
    {!tg.enabled && <div className="notice"><b>Бот не настроен</b>Укажите TELEGRAM_BOT_TOKEN в .env бэкенда и перезапустите программу.</div>}

    <section>
      <h2>Получатели тревог: {tg.subscribers.length}</h2>
      {tg.subscribers.length === 0 && <p className="muted">Никто не подключён. Тревоги пока только в журнале.</p>}
      {tg.subscribers.map(s => (
        <div key={s.id} className="row">
          <span>{s.title}<span className="sub">{s.since ? 'с ' + new Date(s.since).toLocaleString('ru-RU', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }) : ''}</span></span>
          <button className="link" onClick={async () => { try { await removeSubscriber(s.id) } catch (e) { setErr(String(e)) } }}>Отвязать</button>
        </div>))}
    </section>

    <section>
      <h2>Подключить чат</h2>
      {!bind && !active && <>
        <p className="note" style={{ padding: '0 0 12px' }}>Откройте ссылку или отсканируйте QR-код телефоном и нажмите Start. Для группы добавьте бота в группу и отправьте туда код из этого окна.</p>
        <button className="action" disabled={!tg.enabled || busy} onClick={async () => {
          setBusy(true); setErr('')
          try { setBind(await startBind()) } catch (e) { setErr(e instanceof Error && e.message === 'HTTP 409' ? 'Бот не настроен или недоступен' : 'Не удалось начать привязку: ' + String(e)) }
          finally { setBusy(false) }
        }}>Показать QR-код</button>
      </>}

      {(bind || active) && <>
        {bind && <img src={bind.qr_data_uri} alt="QR-код для привязки Telegram" width={220} height={220} style={{ display: 'block', margin: '8px 0', background: 'var(--tx)', padding: 8 }} />}
        <div className="row"><span className="k">Ссылка</span><span className="v" style={{ wordBreak: 'break-all', fontSize: 12 }}>{bind?.link ?? `t.me/${tg.bot_username ?? 'бот'}`}</span></div>
        <div className="row"><span className="k">Код</span><span className="v">{bind?.code ?? 'в ссылке'}</span></div>
        <div className="row"><span className="k">Осталось</span><span className="v">{active ? `${mins}:${secs}` : 'истекло'}</span></div>
        {tg.bind.error && <p className="status-line" style={{ color: 'var(--alert)' }}>{tg.bind.error}</p>}
        <button className="action" onClick={async () => { await cancelBind(); setBind(null) }}>Отменить</button>
      </>}

      {err && <p className="status-line" style={{ color: 'var(--alert)' }}>{err}</p>}
      {!active && tg.bind.last_result && <p className="status-line">{tg.bind.last_result}</p>}
    </section>
  </>)
}

export default function App() {
  const { status: s, okAt } = useStore(); const now = useNow(); const [tab, setTab] = useState<Tab>('home')
  const offline = now - okAt > 10_000
  const n = s?.active_incidents.length ?? 0
  const emergency = !!s && (!s.gateway_online || s.severity === 'CRITICAL')
  const tabs: [Tab, string][] = [['home', 'Главная'], ['rules', 'Пороги'], ['nodes', 'Устройства'], ['alert', 'Тревоги'], ['notify', 'Telegram']]
  const title = emergency ? 'Требуется реакция' : (s ? 'Всё в норме' : 'Подключение')
  return (
    <div className="app">
      <header>
        <h1>ClimatGuard</h1>
        <p className={emergency ? 'alert' : ''}>Серверная, {title.toLowerCase()}</p>
      </header>
      {offline && <div className="offline">{okAt ? 'Нет связи с сервером, данные не обновляются' : 'Подключение к серверу'}</div>}
      <main>{tab === 'home' ? <Home /> : tab === 'rules' ? <Rules /> : tab === 'nodes' ? <Nodes /> : tab === 'notify' ? <Notify /> : <Alert />}</main>
      <nav>{tabs.map(([k, l]) => <button key={k} aria-current={tab === k ? 'page' : undefined} onClick={() => setTab(k)}>
        {l}{k === 'alert' && n > 0 && <span className="count">{n}</span>}</button>)}</nav>
    </div>)
}
