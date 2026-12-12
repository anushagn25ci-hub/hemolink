import { useEffect, useRef, useState } from 'react'
import { api, readFile, usePoll, useLang, when } from '../lib'
import { AREAS, HOSPITALS } from '../i18n'
import { Btn, Drop, Err, Field, FilePick, Pulse } from '../ui'
import Auth, { useToken } from './Auth'

export default function Donor() {
  const [token, setToken] = useToken('hl_donor')
  return token ? <Dashboard token={token} out={() => setToken('')} /> : <Auth role="donor" onToken={setToken} />
}

let audio
function beep() {
  if (!audio) return
  ;[0, .35, .7].forEach(at => {
    const o = audio.createOscillator(), g = audio.createGain()
    o.frequency.value = 880; g.gain.value = .15
    o.connect(g).connect(audio.destination)
    o.start(audio.currentTime + at); o.stop(audio.currentTime + at + .2)
  })
}

function Dashboard({ token, out }) {
  const { t, i, code } = useLang()
  const [me, loadErr, reload] = usePoll('/donor/me', token, 4000, out)
  const [hours, setHours] = useState(72), [eta, setEta] = useState(30), [well, setWell] = useState(false)
  const [err, setErr] = useState(''), [note, setNote] = useState(''), [file, setFile] = useState(null), [sound, setSound] = useState(false)
  const seen = useRef(null)

  useEffect(() => {          // ring and notify when a new alert arrives
    if (!me) return
    const open = me.alerts.filter(a => a.response === 'pending' && a.open).map(a => a.nid)
    if (seen.current && open.some(n => !seen.current.includes(n)) && sound) {
      beep()
      if (window.Notification?.permission === 'granted') new Notification('HEMOLINK', { body: t('new_alert') })
    }
    seen.current = open
  }, [me])

  if (!me) return <p className="wrap">{t(loadErr || 'loading')}</p>
  const post = (path, body = {}) => api(path, { token, body }).then(() => { setErr(''); reload() }).catch(e => setErr(e.message))
  const open = me.alerts.filter(a => a.response === 'pending' && a.open)
  const rest = me.alerts.filter(a => !(a.response === 'pending' && a.open))
  const enableSound = () => { audio = new (window.AudioContext || window.webkitAudioContext)(); window.Notification?.requestPermission(); beep(); setSound(true) }
  const sendProof = async () => {
    if (!file) return setErr('err_file_needed')
    try { await post('/donor/document', { document: await readFile(file) }); setFile(null) } catch (x) { setErr(x.message) }
  }

  return (
    <div className="wrap">
      <div className="banner">
        <div className="row mid"><Drop group={me.blood_group} /><div><h1>{me.name}</h1><p>{me.phone} · {AREAS[me.area][i]} · {t('age')}: {me.age} · {t('weight')}: {me.weight}</p>
          <p className="tag">{t(me.doc_status === 'verified' ? 'verified' : me.doc_status)}</p></div></div>
        <div className="row"><Btn tone="line" onClick={enableSound} disabled={sound}>🔔 {t(sound ? 'sound_on' : 'sound')}</Btn><Btn tone="line" onClick={out}>{t('signout')}</Btn></div>
      </div>
      <Err code={err} />

      {me.doc_status === 'rejected' && <div className="card stack"><FilePick label={t('proof')} file={file} onPick={setFile} /><Btn onClick={sendProof}>{t('upload')}</Btn></div>}

      <h2>{t('alerts')}</h2>
      {open.length === 0 && <p className="card muted">{t('none_yet')}</p>}
      {open.length > 0 && <label className="check"><input type="checkbox" checked={well} onChange={e => setWell(e.target.checked)} />{t('healthy')}</label>}
      {open.map(a => (
        <div key={a.nid} className="card alert">
          <Drop group={a.group} size={44} />
          <div className="grow"><b>{t('units_at', a.units, HOSPITALS[a.hospital][i])}</b><p className="muted">{t(a.urgency)} · {t('km', a.distance)} · {when(a.sent_at, code)}</p>
            {a.direct && <p className="tag">{t('direct')}</p>}</div>
          <select aria-label={t('arrive_in', eta)} value={eta} onChange={e => setEta(+e.target.value)}>{[15, 30, 60, 120].map(m => <option key={m} value={m}>{t('arrive_in', m)}</option>)}</select>
          <Btn tone="teal" onClick={() => post('/donor/respond', { nid: a.nid, accept: true, eta, healthy: well })}>{t('accept')}</Btn>
          <Btn tone="line" onClick={() => post('/donor/respond', { nid: a.nid, accept: false })}>{t('decline')}</Btn>
          <button className="link" onClick={() => api(`/donor/report/${a.nid}`, { token, body: {} }).then(() => setNote('reported')).catch(e => setErr(e.message))}>{t('report')}</button>
        </div>
      ))}
      {note && <p className="note">{t(note)}</p>}

      {rest.map(a => a.code ? (
        <div key={a.nid} className="card good">
          <b>{t('units_at', a.units, HOSPITALS[a.hospital][i])}</b>
          <p>{t('your_code')}</p><p className="bigcode">{a.code}</p>
          <div className="row"><a className="btn teal" href={`tel:${a.contact_phone}`}>{t('call', a.contact_phone)}</a><span>{a.contact_name}</span>
            <a className="btn line" target="_blank" rel="noreferrer" href={`https://www.google.com/maps/dir/?api=1&destination=${a.lat},${a.lng}`}>{t('directions')}</a></div>
        </div>
      ) : (
        <p key={a.nid} className="muted past">{a.group} · {HOSPITALS[a.hospital][i]} · {a.arrived ? t('arrived') : a.response === 'declined' ? t('declined') : a.response === 'accepted' ? t('accepted_n') : t('s_closed')} · {when(a.sent_at, code)}</p>
      ))}

      <div className="grid3">
        <section className="card stack">
          <h3>{t('my_status')}</h3>
          <p className={`status ${me.effective === 'Available' ? 'responded' : ''}`}>{t(me.effective)}</p>
          <Pulse flat={me.freshness <= 0} />
          {me.cooling_days > 0 && <p className="note">{t('rest_days', me.cooling_days)}</p>}
          <select value={hours} aria-label={t('my_status')} onChange={e => setHours(+e.target.value)}>{[24, 72, 168].map(h => <option key={h} value={h}>{t('hours_n', h)}</option>)}</select>
          {['Available', 'Temporarily Unavailable', 'Unavailable'].map(s => <Btn key={s} tone={s === 'Available' ? 'teal' : 'line'} onClick={() => post('/donor/status', { status: s, hours })}>{t(s)}</Btn>)}
        </section>
        <section className="card stack center">
          <h3>{t('score')}</h3>
          <div className="gauge" style={{ '--v': me.score }}><b>{me.score}</b></div>
          <p>{t('answered', me.accepted, me.total)}</p><p>{t('lives', me.lives)}</p>
          <div className="badges">{me.badges.map(b => <span key={b}>★ {t(b)}</span>)}</div>
          <Btn tone="line" onClick={() => print()}>{t('certificate')}</Btn>
        </section>
        <section className="card stack">
          <h3>{t('camps')}</h3>
          {me.camps.map(k => (
            <div key={k.id} className="camp">
              <b>{t(k.title)}</b><p className="muted">{AREAS[k.area][i]} · {new Date(k.date).toLocaleDateString(code + '-IN', { day: 'numeric', month: 'long', year: 'numeric' })} · {t('places', k.slots - k.taken)}</p>
              <Btn tone={k.booked ? 'line' : 'dark'} disabled={k.booked} onClick={() => post(`/camps/${k.id}/book`)}>{t(k.booked ? 'booked' : 'reserve')}</Btn>
            </div>
          ))}
        </section>
      </div>

      <div className="certificate">
        <h1>HEMOLINK</h1><Drop group={me.blood_group} size={90} /><h2>{me.name}</h2><p>{t('cert_text')}</p><p>{new Date().toLocaleDateString(code + '-IN')}</p>
      </div>
    </div>
  )
}
