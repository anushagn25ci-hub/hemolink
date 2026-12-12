import { useEffect, useState } from 'react'
import { api, usePoll, useLang, when } from '../lib'
import { HOSPITALS } from '../i18n'
import { Drop, Pulse } from '../ui'

const ICONS = {
  ask: 'M8 4h16v24H8zM12 10h8M12 16h8M12 22h5',
  alert: 'M16 4a8 8 0 018 8v6l3 5H5l3-5v-6a8 8 0 018-8zM13 27a3 3 0 006 0',
  arrive: 'M16 29s10-9 10-16a10 10 0 00-20 0c0 7 10 16 10 16zM12 13l3 3 6-6',
}

export default function Landing() {
  const { t, i, code } = useLang()
  const [stats] = usePoll('/stats', '', 8000)
  const [board] = usePoll('/board', '', 6000)
  const [meta, setMeta] = useState(null), [pick, setPick] = useState('A+')
  useEffect(() => { api('/meta').then(setMeta).catch(() => {}) }, [])
  return (
    <>
      <section className="hero">
        <div>
          <p className="kicker">{t('tagline')}</p>
          <h1>{t('hero1')}<br /><em>{t('hero2')}</em></h1>
          <p className="lead">{t('hero_sub')}</p>
          <div className="row">
            <a className="btn red big" href="#/request">{t('cta_need')}</a>
            <a className="btn line big" href="#/donor">{t('cta_give')}</a>
          </div>
          <p className="muted">{t('free')}</p>
        </div>
        <svg className="orbit" viewBox="0 0 320 320" aria-hidden="true">
          {[60, 100, 140].map(r => <circle key={r} cx="160" cy="160" r={r} className="ring" />)}
          {[[160, 60, 'O+'], [260, 160, 'A+'], [90, 231, 'B+'], [61, 61, 'O−'], [259, 259, 'AB+']].map(([x, y, g], n) => (
            <g key={g} className="node" style={{ animationDelay: `${n * .5}s` }}>
              <line x1="160" y1="160" x2={x} y2={y} /><circle cx={x} cy={y} r="22" /><text x={x} y={y + 5}>{g}</text>
            </g>
          ))}
          <path className="core" d="M160 108c0 0-36 45-36 66a36 36 0 0072 0c0-21-36-66-36-66z" />
          <path className="beat" d="M136 176h14l6-14 9 28 7-14h13" />
        </svg>
      </section>
      <Pulse />

      {stats && (
        <dl className="stats">
          {[['st_ready', stats.ready], ['st_active', stats.active], ['st_saved', stats.saved], ['st_avg', stats.avg_min ?? '—']].map(([k, v]) =>
            <div key={k}><dd>{v}</dd><dt>{t(k)}</dt></div>)}
        </dl>
      )}

      <section className="wrap">
        <h2>{t('how')}</h2>
        <ol className="steps">
          {[['ask', 'how1'], ['alert', 'how2'], ['arrive', 'how3']].map(([icon, k]) => (
            <li key={k}><svg viewBox="0 0 32 32" aria-hidden="true"><path d={ICONS[icon]} /></svg><h3>{t(k)}</h3><p>{t(k + 'd')}</p></li>
          ))}
        </ol>
      </section>

      {meta && (
        <section className="wrap card">
          <h2>{t('explore')}</h2><p className="muted">{t('explore_d')}</p>
          <div className="chips">{meta.groups.map(g => <button key={g} aria-pressed={pick === g} onClick={() => setPick(g)}>{g}</button>)}</div>
          <div className="row mid"><b>{pick} · {t('can_receive')}:</b>{meta.compat[pick].map(g => <Drop key={g} group={g} size={46} />)}</div>
        </section>
      )}

      <section className="wrap">
        <h2>{t('board')}</h2>
        {board?.length === 0 && <p className="card muted">{t('board_none')}</p>}
        <div className="grid3">
          {board?.map(r => (
            <a key={r.id} href="#/donor" className="card tile">
              <Drop group={r.blood_group} size={44} />
              <div><b>{t('units_at', r.units, HOSPITALS[r.hospital][i])}</b><p className="muted">{t(r.urgency)} · {t('s_' + r.status)} · {when(r.created_at, code)}</p></div>
            </a>
          ))}
        </div>
      </section>
    </>
  )
}
