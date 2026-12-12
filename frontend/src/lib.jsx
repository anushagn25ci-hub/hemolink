import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { CODES, DICT } from './i18n'

export const store = {
  get: k => { try { return localStorage.getItem(k) || '' } catch { return '' } },
  set: (k, v) => {
    try { v ? localStorage.setItem(k, v) : localStorage.removeItem(k) } catch { /* private mode */ }
    if (k === 'hl_admin') window.dispatchEvent(new Event('authchange'))
  },
}

export const LangContext = createContext(0)
export function useLang() {
  const i = useContext(LangContext)
  const t = useCallback((key, ...args) => (DICT[key]?.[i] ?? key).replace(/\{(\d)\}/g, (_, n) => args[n] ?? ''), [i])
  return { i, t, code: CODES[i] }
}

export async function api(path, { body, token, method } = {}) {
  let res
  try {
    res = await fetch('/api' + path, {
      method: method || (body ? 'POST' : 'GET'),
      headers: { 'Content-Type': 'application/json', ...(token ? { 'X-Token': token } : {}) },
      body: body ? JSON.stringify(body) : undefined,
    })
  } catch { throw Object.assign(new Error('err_server'), { status: 0 }) }
  const data = await res.json().catch(() => null)
  if (!res.ok || data === null) throw Object.assign(new Error(typeof data?.detail === 'string' ? data.detail : 'err_server'), { status: res.status })
  return data
}

/** Fetch now and then every few seconds, so screens stay live. */
export function usePoll(path, token, ms = 3000, onSignOut) {
  const [data, setData] = useState(null), [error, setError] = useState('')
  const load = useCallback(() => api(path, { token }).then(d => { setData(d); setError('') }).catch(e => {
    setError(e.message)
    if (e.status === 401) onSignOut?.()
  }), [path, token])
  useEffect(() => { setData(null); load(); const id = setInterval(load, ms); return () => clearInterval(id) }, [load, ms])
  return [data, error, load]
}

export const clock = s => `${String(Math.floor(Math.max(0, s) / 60)).padStart(2, '0')}:${String(Math.floor(Math.max(0, s) % 60)).padStart(2, '0')}`
export const when = (iso, code) => new Date(iso).toLocaleString(code + '-IN', { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit', hourCycle: 'h23' })

export const readFile = file => new Promise((ok, no) => {
  if (file.size > 3 * 1024 * 1024) return no(new Error('err_file_size'))
  const r = new FileReader()
  r.onload = () => ok(r.result)
  r.onerror = () => no(new Error('err_file'))
  r.readAsDataURL(file)
})
