// Мок бэкенда по контракту из ответа Артаа (плоские поля, null вместо 0, severity, ISO-время, журнал, X-API-Key).
// Клавиши: b блэкаут, h перегрев, p отказ PWS, x обрыв радиосвязи, o шлюз молчит, d пересчёт (ничего), q выход
import { createServer } from 'node:http'

const KEY = process.env.SERVERGUARD_API_KEY ?? 'serverguard_secret_key_2026'
const cfg = { send_interval_s: 10, ping_target_ip: '192.168.1.50', max_room_temp: 28, min_humidity: 20, max_humidity: 80,
  max_temp_in: 27, max_temp_out: 45, max_delta_t: 15 }
const F = { power: true, heat: false, pws: true, rack: true, gw: true }
let logs = [], incidents = [], seen = Date.now(), tick = 0, id = 0, prevKeys = ''

function triage(d) {
  const inc = []; let sev = 'OK'
  const up = (s) => { if (s === 'CRITICAL' || sev === 'CRITICAL') sev = 'CRITICAL'; else if (sev === 'OK') sev = s }
  if (!d.power) { inc.push(['CRITICAL', '⚡ АВАРИЯ: Отключено питание 220В! Шлюз перешел на резервный Li-Po.']); up('CRITICAL') }
  if (!d.pws) { inc.push(['CRITICAL', '🛠 ОТКАЗ СЕРВЕРА: Сервер PWS перестал отвечать! Свет и роутер в норме.']); up('CRITICAL') }
  if (d.rack && d.out >= cfg.max_temp_out) { inc.push(['CRITICAL', `🔥 ПЕРЕГРЕВ ВЫДУВА: ${d.out.toFixed(1)}°C (порог ${cfg.max_temp_out}°C)!`]); up('CRITICAL') }
  if (d.rack && d.out - d.in >= cfg.max_delta_t) { inc.push(['CRITICAL', `🌪 ОТКАЗ ВЕНТИЛЯТОРА: ΔT = +${(d.out - d.in).toFixed(1)}°C`]); up('CRITICAL') }
  if (d.room >= cfg.max_room_temp) { inc.push(['WARNING', `❄️ СБОЙ ОХЛАЖДЕНИЯ: В комнате ${d.room.toFixed(1)}°C`]); up('WARNING') }
  if (!d.rack) { inc.push(['WARNING', '⚠️ ТЕЛЕМЕТРИЯ: Нет радиосвязи с датчиком стойки']); up('WARNING') }
  return { inc, sev }
}
let cur = null
setInterval(() => {
  if (!F.gw) return
  tick++; seen = Date.now()
  const base = 22 + Math.sin(tick / 15) * 0.6
  const d = { in: base, out: base + (F.heat ? 26 : 12.5) + Math.sin(tick / 6) * 0.4, room: 21 + Math.sin(tick / 30), hum: 42, rack: F.rack, power: F.power, pws: F.pws }
  const { inc, sev } = triage(d)
  const key = inc.map(x => x[1]).join('|')
  if (key !== prevKeys) { inc.forEach(([s, m]) => incidents.unshift({ id: ++id, timestamp: new Date().toISOString(), severity: s, type: 'EVENT', message: m })); prevKeys = key }
  incidents = incidents.slice(0, 200)
  cur = { d, inc, sev, t: new Date().toISOString() }
  logs.push({ t: cur.t, tin: F.rack ? base : null, tout: F.rack ? d.out : null, room: d.room, power: F.power })
  logs = logs.slice(-500)
}, 2000)

const json = (res, code, o) => { res.writeHead(code, { 'content-type': 'application/json', 'access-control-allow-origin': '*', 'access-control-allow-headers': '*', 'access-control-allow-methods': '*' }); res.end(JSON.stringify(o)) }
createServer((req, res) => {
  const u = new URL(req.url, 'http://x')
  if (req.method === 'OPTIONS') return json(res, 204, {})
  if (u.pathname === '/api/status') {
    const ago = cur ? Math.round((Date.now() - seen) / 1000) : null
    const online = !!cur && ago <= cfg.send_interval_s * 3
    const d = cur?.d; const r = (v) => (v == null ? null : +v.toFixed(1))
    return json(res, 200, {
      gateway_online: online, last_seen_sec_ago: ago, severity: online ? (cur ? cur.sev : 'OK') : 'CRITICAL',
      power_220v: cur ? F.power : null, battery_v: cur ? (F.power ? 4.12 : 3.9) : null,
      room_temp: d ? r(d.room) : null, room_humidity: d ? 42 : null,
      rack_node_mac: 'A0:B1:C2:D3:E4:F5', rack_online: cur ? F.rack : null,
      temp_in: d && F.rack ? r(d.in) : null, temp_out: d && F.rack ? r(d.out) : null,
      delta_t: d && F.rack ? r(d.out - d.in) : null,
      ping_router: cur ? true : null, ping_server: cur ? F.pws : null, ping_internet: cur ? true : null,
      active_incidents: cur ? cur.inc.map(x => x[1]) : [], config: cfg,
    })
  }
  if (u.pathname === '/api/history') {
    const n = +(u.searchParams.get('limit') ?? 60); const h = +(u.searchParams.get('hours') ?? 0)
    let rows = logs; if (h) rows = rows.filter(l => Date.now() - Date.parse(l.t) <= h * 3600e3)
    return json(res, 200, rows.slice(-n).map(l => ({ timestamp: l.t, temp_in: l.tin, temp_out: l.tout,
      delta_t: l.tin != null ? +(l.tout - l.tin).toFixed(1) : null, room_temp: l.room })))
  }
  if (u.pathname === '/api/incidents') {
    const n = +(u.searchParams.get('limit') ?? 50)
    return json(res, 200, incidents.slice(0, n))
  }
  if (u.pathname === '/api/config' && req.method === 'POST') {
    if (req.headers['x-api-key'] !== KEY) return json(res, 403, { detail: 'Доступ запрещен: неверный X-API-Key' })
    let b = ''; req.on('data', c => (b += c)); req.on('end', () => {
      try {
        const p = JSON.parse(b)
        for (const [k, v] of Object.entries(p)) if (!(k in cfg) || typeof v !== 'number' && k !== 'ping_target_ip') return json(res, 422, { detail: 'invalid ' + k })
        Object.assign(cfg, p); json(res, 200, { status: 'ok', message: 'Конфигурация успешно обновлена' })
      } catch { json(res, 422, { detail: 'bad json' }) }
    }); return
  }
  json(res, 404, { detail: 'Not Found' })
}).listen(+(process.env.PORT ?? 8000), () => console.log('Mock backend: http://localhost:' + (process.env.PORT ?? 8000)))

if (process.stdin.isTTY) {
  process.stdin.setRawMode(true); process.stdin.resume()
  process.stdin.on('data', d => {
    const k = d.toString(); const m = { b: 'power', h: 'heat', p: 'pws', x: 'rack', o: 'gw' }[k]
    if (m) { F[m] = !F[m]; if (m === 'gw' && F.gw) seen = Date.now(); console.log(m, F[m]) }
    if (k === 'q' || k === '\u0003') process.exit()
  })
}
