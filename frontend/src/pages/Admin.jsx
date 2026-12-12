import { useState } from 'react'
import { api, usePoll, useLang, when } from '../lib'
import { AREAS, HOSPITALS } from '../i18n'
import { Btn, Drop, Err, Field } from '../ui'
import { useToken } from './Auth'
import Track from './Track'

export default function Admin() {
  const [token, setToken] = useToken('hl_admin')
  return token ? <Room token={token} out={() => setToken('')} /> : <Login onToken={setToken} />
}

function Login({ onToken }) {
  const { t } = useLang()
  const [password, setPassword] = useState(''), [err, setErr] = useState('')
  const go = e => { e.preventDefault(); api('/auth/admin', { body: { password } }).then(r => onToken(r.token)).catch(x => setErr(x.message)) }
  return (
    <form onSubmit={go} noValidate className="card auth">
      <h1>{t('nav_admin')}</h1>
      <Field label={t('admin_pw')}><input type="password" value={password} onChange={e => setPassword(e.target.value)} /></Field>
      <Err code={err} />
      <Btn type="submit">{t('signin')}</Btn>
      <Btn tone="line" onClick={() => setPassword('hemolink@123')}>{t('demo')}</Btn>
    </form>
  )
}

function Room({ token, out }) {
  const { t, i, code } = useLang()
  const [o, loadErr, reload] = usePoll('/admin/overview', token, 3000, out)
  const [tab, setTab] = useState('t_requests'), [sel, setSel] = useState(null), [err, setErr] = useState('')
  if (!o) return <p className="wrap">{t(loadErr || 'loading')}</p>
  const post = (path, body = {}) => api(path, { token, body }).then(() => { setErr(''); reload() }).catch(e => setErr(e.message))
  const openDoc = async id => {
    const w = window.open('', '_blank')
    try {
      const res = await fetch(`/api/admin/docs/${id}`, { headers: { 'X-Token': token } })
      if (!res.ok) throw new Error()
      w.location = URL.createObjectURL(await res.blob())
    } catch { w?.close(); setErr('err_notfound') }
  }
  const count = { t_requests: o.pending.length, t_donors: o.donors.length, t_live: o.live.length }

  return (
    <div className="wrap">
      <div className="banner"><h1>{t('nav_admin')}</h1><Btn tone="line" onClick={out}>{t('signout')}</Btn></div>
      <div className="tabs wide">
        {['t_requests', 't_donors', 't_live', 't_supply', 't_camps', 't_node', 't_log'].map(k =>
          <button key={k} aria-pressed={tab === k} onClick={() => { setTab(k); setSel(null) }}>{t(k)}{count[k] > 0 && <i>{count[k]}</i>}</button>)}
      </div>
      <Err code={err} />

      {tab === 't_requests' && (o.pending.length === 0 ? <p className="card muted">{t('none_yet')}</p> : o.pending.map(r => (
        <div key={r.id} className="card alert">
          <Drop group={r.blood_group} size={44} />
          <div className="grow"><b>{t('units_at', r.units, HOSPITALS[r.hospital][i])}</b>
            <p className="muted">{r.patient} · {t(r.urgency)} · {r.requester} · <a href={`tel:${r.phone}`}>{r.phone}</a> · {when(r.created_at, code)}</p>
            {r.duplicate && <p className="tag">{t('duplicate')}</p>}</div>
          {r.doc_id && <Btn tone="line" onClick={() => openDoc(r.doc_id)}>{t('view_doc')}</Btn>}
          <Btn tone="teal" onClick={() => post(`/admin/requests/${r.id}`, { approve: true })}>{t('approve')}</Btn>
          <Btn tone="line" onClick={() => post(`/admin/requests/${r.id}`, { approve: false })}>{t('reject')}</Btn>
          {!r.trusted && <button className="link" onClick={() => post(`/admin/trust/${r.user_id}`)}>{t('trust')}</button>}
        </div>
      )))}

      {tab === 't_donors' && (o.donors.length === 0 ? <p className="card muted">{t('none_yet')}</p> : o.donors.map(d => (
        <div key={d.id} className="card alert">
          <Drop group={d.blood_group} size={44} />
          <div className="grow"><b>{d.name}</b><p className="muted"><a href={`tel:${d.phone}`}>{d.phone}</a> · {AREAS[d.area][i]} · {t('age')}: {d.age} · {t('weight')}: {d.weight}</p></div>
          <Btn tone="line" onClick={() => openDoc(d.doc_id)}>{t('view_doc')}</Btn>
          <Btn tone="teal" onClick={() => post(`/admin/donors/${d.id}`, { approve: true })}>{t('approve')}</Btn>
          <Btn tone="line" onClick={() => post(`/admin/donors/${d.id}`, { approve: false })}>{t('reject')}</Btn>
        </div>
      )))}

      {tab === 't_live' && (sel ? <Track id={sel} token={token} admin onBack={() => setSel(null)} /> :
        o.live.length === 0 ? <p className="card muted">{t('none_yet')}</p> : o.live.map(r => (
          <button key={r.id} className="card tile" onClick={() => setSel(r.id)}>
            <Drop group={r.blood_group} size={44} />
            <div><b>{t('units_at', r.units, HOSPITALS[r.hospital][i])}</b><p className="muted">{t('s_' + r.status)} · {t('radius', r.ring_km)} · {t('accepted_n')}: {r.counts.accepted}/{r.counts.alerted}{r.flags > 0 && ' · ' + t('flags', r.flags)}</p></div>
          </button>
        )))}

      {tab === 't_supply' && <div className="card">{Object.keys(o.supply).map(g => (
        <div key={g} className="bar"><b>{g}</b><div><span className={o.demand[g] > o.supply[g] ? 'short' : ''} style={{ width: `${Math.min(100, o.supply[g] * 4)}%` }} /></div><small>{t('ready_open', o.supply[g], o.demand[g])}</small></div>
      ))}</div>}

      {tab === 't_camps' && <CampForm post={post} />}
      {tab === 't_node' && <Node />}
      {tab === 't_log' && <ul className="card log">{o.events.map(e => {
        const [a, b] = e.value.split('|')
        return <li key={e.id}>{e.request_id ? `#${e.request_id} · ` : ''}{e.code === 'ev_reported' ? t(e.code) : t(e.code, a, b)} <small>{when(e.ts, code)}</small></li>
      })}</ul>}
    </div>
  )
}

function CampForm({ post }) {
  const { t, i, code } = useLang()
  const [f, setF] = useState({ title: '', area: 0, date: '', slots: 30 }), [ok, setOk] = useState(false)
  const set = k => e => { setOk(false); setF(s => ({ ...s, [k]: e.target.value })) }
  return (
    <form className="card stack auth" noValidate onSubmit={e => { e.preventDefault(); post('/admin/camps', { ...f, area: +f.area, slots: +f.slots }).then(() => setOk(true)) }}>
      <Field label={t('title')}><input value={f.title} onChange={set('title')} /></Field>
      <Field label={t('area')}><select value={f.area} onChange={set('area')}>{AREAS.map((a, n) => <option key={n} value={n}>{a[i]}</option>)}</select></Field>
      <Field label={t('date')}><input type="date" lang={code} value={f.date} onChange={set('date')} /></Field>
      <Field label={t('slots')}><input type="number" min="1" value={f.slots} onChange={set('slots')} /></Field>
      <Btn type="submit">{t('save')}</Btn>{ok && <p className="note">{t('done')}</p>}
    </form>
  )
}

/** Software twin of the ESP32 device: SOS button and RFID check-in. */
function Node() {
  const { t } = useLang()
  const [group, setGroup] = useState('O+'), [rfid, setCard] = useState('RFID-0001'), [screen, setScreen] = useState(null)
  const run = (path, body, show) => api(path, { body: { key: 'demo-node-key', ...body } }).then(r => setScreen(show(r))).catch(e => setScreen([e.message]))
  return (
    <div className="card stack auth">
      <p>{t('node_d')}</p>
      <Field label={t('group')}><select value={group} onChange={e => setGroup(e.target.value)}>{['O+', 'O-', 'A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'Bombay (hh)', 'Rh-null'].map(g => <option key={g}>{g}</option>)}</select></Field>
      <Btn onClick={() => run('/node/sos', { blood_group: group }, r => ['node_sent', r.alerted])}>{t('press')}</Btn>
      <Field label="RFID"><select value={rfid} onChange={e => setCard(e.target.value)}>{[1, 2, 3].map(n => <option key={n}>RFID-000{n}</option>)}</select></Field>
      <Btn tone="dark" onClick={() => run('/node/checkin', { rfid }, r => [r.ok ? 'tap_ok' : 'tap_no'])}>{t('tap')}</Btn>
      <p className="lcd" aria-live="polite">{screen ? t(screen[0], screen[1]) : 'HEMOLINK'}</p>
    </div>
  )
}
