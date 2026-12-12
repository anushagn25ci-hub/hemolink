import { useState } from 'react'
import { api, readFile, usePoll, useLang, when } from '../lib'
import { AREAS, HOSPITALS } from '../i18n'
import { Btn, Drop, Err, Field, FilePick } from '../ui'
import Auth, { useToken } from './Auth'
import Track from './Track'

export default function Requester() {
  const [token, setToken] = useToken('hl_requester')
  return token ? <Dashboard token={token} out={() => setToken('')} /> : <Auth role="requester" onToken={setToken} />
}

function Dashboard({ token, out }) {
  const { t, i, code } = useLang()
  const [me, loadErr, reload] = usePoll('/requester/me', token, 4000, out)
  const [sel, setSel] = useState(null), [err, setErr] = useState(''), [busy, setBusy] = useState(false), [file, setFile] = useState(null)
  const [f, setF] = useState({ patient: '', blood_group: 'O+', units: 1, hospital: 0, urgency: 'Urgent' })
  const set = (k, v) => setF(s => ({ ...s, [k]: v }))
  if (sel) return <Track id={sel} token={token} onBack={() => { setSel(null); reload() }} />
  if (!me) return <p className="wrap">{t(loadErr || 'loading')}</p>

  const submit = async e => {
    e.preventDefault()
    if (f.patient.trim().length < 2) return setErr('err_input')
    setBusy(true); setErr('')
    try {
      const r = await api('/requests', { token, body: { ...f, units: +f.units, document: file ? await readFile(file) : null } })
      setSel(r.id)
    } catch (x) { setErr(x.message) } finally { setBusy(false) }
  }

  return (
    <div className="wrap">
      <div className="banner">
        <div><h1>{me.name}</h1><p>{me.phone} · {AREAS[me.area][i]}</p>{me.trusted && <p className="tag">✓ {t('trusted')}</p>}</div>
        <Btn tone="line" onClick={out}>{t('signout')}</Btn>
      </div>
      <div className="split">
        <form className="card stack" onSubmit={submit} noValidate>
          <h2>{t('new_request')}</h2>
          <Field label={t('patient')}><input value={f.patient} onChange={e => set('patient', e.target.value)} /></Field>
          <div className="field"><span>{t('group')}</span>
            <div className="chips">{['A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-', 'Bombay (hh)', 'Rh-null'].map(g =>
              <button type="button" key={g} aria-pressed={f.blood_group === g} onClick={() => set('blood_group', g)}>{g}</button>)}</div>
          </div>
          <div className="two">
            <Field label={t('units')}><select value={f.units} onChange={e => set('units', e.target.value)}>{[1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map(n => <option key={n}>{n}</option>)}</select></Field>
            <Field label={t('hospital')}><select value={f.hospital} onChange={e => set('hospital', +e.target.value)}>{HOSPITALS.map((h, n) => <option key={n} value={n}>{h[i]}</option>)}</select></Field>
          </div>
          <div className="field"><span>{t('urgency')}</span>
            <div className="chips">{['Critical', 'Urgent', 'Planned'].map(u => <button type="button" key={u} aria-pressed={f.urgency === u} onClick={() => set('urgency', u)}>{t(u)}</button>)}</div>
          </div>
          <FilePick label={t('slip')} file={file} onPick={setFile} />
          <Err code={err} />
          <Btn type="submit" className="big" disabled={busy}>{t('send')}</Btn>
        </form>
        <div className="stack">
          <h2>{t('my_requests')}</h2>
          {me.requests.length === 0 && <p className="card muted">{t('none_yet')}</p>}
          {me.requests.map(r => (
            <button key={r.id} className="card tile" onClick={() => setSel(r.id)}>
              <Drop group={r.blood_group} size={40} />
              <div><b>{t('units_at', r.units, HOSPITALS[r.hospital][i])}</b><p className="muted">{t('s_' + r.status)} · {when(r.created_at, code)}</p></div>
            </button>
          ))}
        </div>
      </div>
    </div>
  )
}
