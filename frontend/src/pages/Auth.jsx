import { useEffect, useState } from 'react'
import { api, readFile, store, useLang } from '../lib'
import { AREAS } from '../i18n'
import { Btn, Err, Field, FilePick, Pulse } from '../ui'

const GROUPS = ['A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-', 'Bombay (hh)', 'Rh-null']

/** Sign in and create profile, shared by requesters and donors. */
export default function Auth({ role, onToken }) {
  const { t, i } = useLang()
  const [isNew, setNew] = useState(false), [err, setErr] = useState(''), [busy, setBusy] = useState(false), [file, setFile] = useState(null)
  const [f, setF] = useState({ name: '', phone: '', password: '', area: 0, age: 25, weight: 60, blood_group: 'O+', last: '' })
  const set = k => e => setF(s => ({ ...s, [k]: e.target.value }))
  useEffect(() => setErr(''), [isNew])

  const submit = async e => {
    e.preventDefault()
    if (!/^\d{10}$/.test(f.phone)) return setErr('err_phone')
    if (f.password.length < 8) return setErr('err_password')
    if (isNew && f.name.trim().length < 2) return setErr('err_input')
    if (isNew && role === 'donor' && !file) return setErr('err_file_needed')
    setBusy(true); setErr('')
    try {
      let body = { role, phone: f.phone, password: f.password }
      if (isNew) {
        body = { ...body, name: f.name, area: +f.area }
        if (role === 'donor') body = { ...body, age: +f.age, weight: +f.weight, blood_group: f.blood_group,
          last_donation_days: f.last === '' ? null : +f.last, document: await readFile(file) }
      }
      const r = await api(isNew ? '/auth/register' : '/auth/login', { body })
      onToken(r.token)
    } catch (x) { setErr(x.message) } finally { setBusy(false) }
  }

  return (
    <form onSubmit={submit} noValidate className="card auth">
      <h1>{t(role === 'donor' ? 'don_login' : 'req_login')}</h1>
      <Pulse />
      <div className="tabs">
        <button type="button" aria-pressed={!isNew} onClick={() => setNew(false)}>{t('signin')}</button>
        <button type="button" aria-pressed={isNew} onClick={() => setNew(true)}>{t('create')}</button>
      </div>
      {isNew && <Field label={t('name')}><input value={f.name} onChange={set('name')} /></Field>}
      <Field label={t('phone')}><input inputMode="numeric" maxLength={10} value={f.phone} onChange={set('phone')} /></Field>
      <Field label={t('password')}><input type="password" value={f.password} onChange={set('password')} /></Field>
      {isNew && <Field label={t('area')}><select value={f.area} onChange={set('area')}>{AREAS.map((a, n) => <option key={n} value={n}>{a[i]}</option>)}</select></Field>}
      {isNew && role === 'donor' && (
        <>
          <div className="two">
            <Field label={t('group')}><select value={f.blood_group} onChange={set('blood_group')}>{GROUPS.map(g => <option key={g}>{g}</option>)}</select></Field>
            <Field label={t('age')}><input type="number" value={f.age} onChange={set('age')} /></Field>
            <Field label={t('weight')}><input type="number" value={f.weight} onChange={set('weight')} /></Field>
          </div>
          <Field label={t('lastdays')}><input type="number" min="0" value={f.last} onChange={set('last')} /></Field>
          <FilePick label={t('proof')} file={file} onPick={setFile} />
        </>
      )}
      <Err code={err} />
      <Btn type="submit" disabled={busy}>{t(isNew ? 'create' : 'signin')}</Btn>
      {!isNew && <Btn tone="line" onClick={() => setF(s => ({ ...s, phone: role === 'donor' ? '9800000001' : '9000000001', password: 'demo@1234' }))}>{t('demo')}</Btn>}
    </form>
  )
}

export function useToken(key) {
  const [token, setToken] = useState(store.get(key))
  return [token, v => { store.set(key, v); setToken(v) }]
}
