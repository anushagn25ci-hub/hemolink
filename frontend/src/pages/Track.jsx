import { useEffect, useRef, useState } from 'react'
import { api, usePoll, useLang, clock, when } from '../lib'
import { AREAS, BANKS, HOSPITALS } from '../i18n'
import { Btn, Drop, Err, RadarMap } from '../ui'

const STEPS = ['submitted', 'verified', 'notified', 'responded', 'coordination', 'closed']

export default function Track({ id, token, admin, onBack }) {
  const { t, i, code: lang } = useLang()
  const [r, loadErr, reload] = usePoll(`/requests/${id}`, token)
  const [near, , reloadNear] = usePoll(admin ? '/meta' : `/requests/${id}/nearby`, token, 5000)
  const [now, setNow] = useState(Date.now()), [code, setCode] = useState(''), [err, setErr] = useState('')
  const got = useRef(Date.now())
  useEffect(() => { got.current = Date.now() }, [r])
  useEffect(() => { const x = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(x) }, [])
  if (!r) return <p className="wrap">{t(loadErr || 'loading')}</p>

  const post = (path, body = {}) => api(path, { token, body }).then(() => { setErr(''); setCode(''); reload(); reloadNear() }).catch(e => setErr(e.message))
  const live = !['closed', 'rejected'].includes(r.status)
  const end = live ? now : Date.parse(r.events[0]?.ts || r.created_at)
  const hospital = HOSPITALS[r.hospital][i]
  const share = `https://wa.me/?text=${encodeURIComponent(t('share_text', r.blood_group, hospital) + ' ' + location.origin)}`
  const reason = x => x.code === 'night' ? t(x.value ? 'r_night' : 'r_day') : t('r_' + x.code, x.value)

  return (
    <div className="wrap">
      <Btn tone="line" onClick={onBack}>← {t('back')}</Btn>
      <div className="split">
        <div>
          <RadarMap req={r} />
          <div className="legend">
            <span>{t('radius', r.ring_km)}</span>
            {r.next_widening_s != null && <span>{t('widens', clock(r.next_widening_s - (now - got.current) / 1000))}</span>}
            <span><i style={{ background: '#f2b134' }} />{t('waiting')}</span><span><i style={{ background: '#14a38b' }} />{t('accepted_n')}</span><span><i style={{ background: '#8b8496' }} />{t('declined')}</span>
          </div>
        </div>
        <div className="stack">
          <div className="row mid"><Drop group={r.blood_group} /><div><h2>{t('units_at', r.units, hospital)}</h2><p className="muted">{r.patient} · {t(r.urgency)} · #{r.id}</p></div></div>
          <p className={`status ${r.status}`}>{t('s_' + r.status)}</p>
          {r.status === 'submitted' && <p className="note">{t('wait_note')}</p>}
          {r.status !== 'rejected' && <ol className="progress">{STEPS.map((s, n) => <li key={s} className={n <= STEPS.indexOf(r.status) ? 'on' : ''} title={t('s_' + s)} />)}</ol>}
          <dl className="stats mini">
            {[['elapsed', clock((end - Date.parse(r.created_at)) / 1000)], ['first', r.first_response_s != null ? clock(r.first_response_s) : '—'], ['alerted', r.counts.alerted], ['accepted_n', r.counts.accepted]].map(([k, v]) =>
              <div key={k}><dd>{v}</dd><dt>{t(k)}</dt></div>)}
          </dl>

          {r.donors.filter(d => d.response === 'accepted').map(d => (
            <div key={d.nid} className="card good">
              <b>{d.name}</b> · {d.group} · {t('km', d.distance)}
              <p>{d.arrived ? t('arrived') : t('eta', d.eta)}</p>
              <a className="btn teal" href={`tel:${d.phone}`}>{t('call', d.phone)}</a>
            </div>
          ))}

          {['responded', 'coordination'].includes(r.status) && r.donors.some(d => d.response === 'accepted' && !d.arrived) && (
            <div className="row">
              <input className="code" inputMode="numeric" maxLength={4} value={code} aria-label={t('enter_code')} placeholder={t('enter_code')} onChange={e => setCode(e.target.value)} />
              <Btn tone="dark" onClick={() => post(`/requests/${id}/handover`, { code })}>{t('confirm')}</Btn>
            </div>
          )}
          <Err code={err} />
          {live && (
            <div className="row">
              {r.status === 'coordination' && <Btn tone="teal" onClick={() => post(`/requests/${id}/close`, { fulfilled: true })}>{t('got')}</Btn>}
              <Btn tone="line" onClick={() => confirm(t('sure')) && post(`/requests/${id}/close`, { fulfilled: false })}>{t('cancel')}</Btn>
              <a className="btn line" href={share} target="_blank" rel="noreferrer">{t('share')}</a>
            </div>
          )}

          {!admin && near?.length > 0 && (
            <div className="card">
              <h3>{t('nearby')}</h3>
              {near.map(d => (
                <div key={d.id} className="donor-row">
                  <span className="avatar">{d.initial}</span>
                  <span><b>{d.group}</b> · {t('km', d.distance)}<br /><small>{AREAS[d.area][i]} · {t('donations_n', d.donations)}</small></span>
                  <Btn onClick={() => post(`/requests/${id}/alert/${d.id}`)}>{t('alert_btn')}</Btn>
                </div>
              ))}
            </div>
          )}

          {r.banks.length > 0 && <div className="note"><b>{t('banks')}</b>{r.banks.map(b => <p key={b.i}>{BANKS[b.i][i]} · {t('km', b.km)}</p>)}</div>}

          {admin && (
            <div className="card">
              {['verified', 'notified'].includes(r.status) && <Btn tone="line" onClick={() => post(`/admin/requests/${id}/widen`)}>{t('widen')}</Btn>}
              <h3>{t('why')}</h3><p className="muted">{t('why_note')}</p>
              <div className="scroll">{r.donors.map(d => (
                <div key={d.nid} className="why">
                  <p><b>{d.name}</b> · {d.group} · {t('km', d.distance)} <strong>{d.score}%</strong></p>
                  {d.reasons.map(x => <span key={x.code} className={x.impact >= 0 ? 'plus' : 'minus'}>{x.impact >= 0 ? '+' : '−'} {reason(x)}</span>)}
                </div>
              ))}</div>
            </div>
          )}

          <details><summary>{t('activity')}</summary>
            <ul className="log">{r.events.map((e, n) => {
              const [a, b] = e.value.split('|')
              return <li key={n}>{e.code === 'ev_reported' ? t(e.code) : t(e.code, a, b)} <small>{when(e.ts, lang)}</small></li>
            })}</ul>
          </details>
        </div>
      </div>
    </div>
  )
}
