import { useEffect, useState } from 'react'
import { z } from 'zod'
import { AuthState, req } from './api'
import App from './App'

const Ok = z.object({ status: z.string() }).passthrough()

function Form({ title, note, button, onSubmit, children }: {
  title: string; note?: string; button: string; onSubmit: (fd: FormData) => Promise<void>; children: React.ReactNode
}) {
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  return (
    <div className="app" style={{ padding: 16 }}>
      <header style={{ padding: '18px 0 12px' }}><h1>ClimatGuard</h1><p>{title}</p></header>
      {note && <p className="note">{note}</p>}
      <form onSubmit={async e => {
        e.preventDefault(); setErr(''); setBusy(true)
        try { await onSubmit(new FormData(e.currentTarget)) }
        catch (x) { setErr(x instanceof Error ? x.message : String(x)) }
        finally { setBusy(false) }
      }}>
        {children}
        <button className="action" style={{ marginTop: 16 }} disabled={busy}>{button}</button>
        {err && <p className="status-line" style={{ color: 'var(--alert)' }}>{err}</p>}
      </form>
    </div>)
}

const field = (name: string, label: string, type = 'text', extra: Record<string, unknown> = {}) => (
  <label className="field" style={{ display: 'block' }}>
    <span className="lbl">{label}</span>
    <input name={name} type={type} {...extra} style={{ marginTop: 4 }} />
  </label>)

export default function Gate() {
  const [st, setSt] = useState<AuthState | null>(null)
  const [fail, setFail] = useState(false)
  const load = async () => {
    try { setSt(await req('/api/auth/state', AuthState)); setFail(false) }
    catch { setFail(true) }
  }
  useEffect(() => { load() }, [])

  if (fail) return <div className="app" style={{ padding: 16 }}><p className="status-line" style={{ color: 'var(--alert)' }}>Нет связи с программой. Проверьте, что она запущена.</p></div>
  if (!st) return <div className="app" style={{ padding: 16 }}><p className="muted">Загрузка</p></div>

  if (!st.password_set) return (
    <Form title="Первый запуск: задайте пароль администратора"
      note="Пароль нужен для изменения порогов и подключения Telegram. Запомните его."
      button="Создать и войти" onSubmit={async fd => {
        if (String(fd.get('password')) !== String(fd.get('repeat'))) throw new Error('Пароли не совпадают')
        await req('/api/auth/setup', Ok, { method: 'POST', headers: { 'content-type': 'application/json' },
          body: JSON.stringify({ password: fd.get('password'), telegram_token: fd.get('token') ?? '' }) })
        await load()
      }}>
      {field('password', 'Пароль, не короче 8 символов', 'password', { required: true, minLength: 8 })}
      {field('repeat', 'Повторите пароль', 'password', { required: true, minLength: 8 })}
      {field('token', 'Токен Telegram-бота (необязательно)', 'text', { autoComplete: 'off' })}
    </Form>)

  if (!st.logged_in) return (
    <Form title="Вход" button="Войти" onSubmit={async fd => {
      await req('/api/auth/login', Ok, { method: 'POST', headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ password: fd.get('password') }) })
      await load()
    }}>
      {field('password', 'Пароль администратора', 'password', { required: true })}
    </Form>)

  return <App />
}
