import { useEffect, useRef } from 'react'
import L from 'leaflet'
import { useLang } from './lib'

export const Btn = ({ tone = 'red', className = '', ...p }) => <button type="button" {...p} className={`btn ${tone} ${className}`} />
export const Field = ({ label, children }) => <label className="field"><span>{label}</span>{children}</label>
export const Err = ({ code }) => { const { t } = useLang(); return code ? <p role="alert" className="err">{t(code)}</p> : null }

export function Drop({ group, size = 56 }) {
  const label = group.startsWith('Bombay') ? 'hh' : group === 'Rh-null' ? 'null' : group
  return (
    <svg width={size} height={size * 1.2} viewBox="0 0 50 60" role="img" aria-label={group} className="drop">
      <path d="M25 2C25 2 5 27 5 39a20 20 0 0040 0C45 27 25 2 25 2z" />
      <text x="25" y="44" textAnchor="middle">{label}</text>
    </svg>
  )
}

export function FilePick({ label, file, onPick }) {
  const { t } = useLang()
  return (
    <div className="field"><span>{label}</span>
      <label className="filebox">
        <input type="file" accept="image/png,image/jpeg,application/pdf" onChange={e => onPick(e.target.files[0] || null)} />
        <b>{t('choose')}</b><em>{file?.name}</em>
      </label>
    </div>
  )
}

/** Signature mark: a heartbeat that travels from the donor drop to the patient. */
export function Pulse({ flat }) {
  const d = flat ? 'M0 30H600' : 'M0 30H150l10-14 10 28 14-40 16 50 12-24H390l10-14 10 28 14-40 16 50 12-24H600'
  return <svg className={`pulse ${flat ? 'flat' : ''}`} viewBox="0 0 600 60" preserveAspectRatio="none" aria-hidden="true"><path d={d} pathLength="1" /></svg>
}

const BLIP = { pending: '#f2b134', accepted: '#14a38b', declined: '#8b8496' }

export function RadarMap({ req }) {
  const el = useRef(), map = useRef(), layer = useRef()
  useEffect(() => {
    map.current = L.map(el.current, { scrollWheelZoom: false }).setView([req.lat, req.lng], 12)
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 18, attribution: '© OpenStreetMap' }).addTo(map.current)
    layer.current = L.layerGroup().addTo(map.current)
    return () => map.current.remove()
  }, [])
  useEffect(() => {   // toBounds() takes a width in metres and needs no circle on the map
    map.current.fitBounds(L.latLng(req.lat, req.lng).toBounds(req.ring_km * 2300), { animate: false })
  }, [req.ring_km, req.lat, req.lng])
  useEffect(() => {
    const g = layer.current, c = [req.lat, req.lng]
    g.clearLayers()
    L.circle(c, { radius: req.ring_km * 1000, color: '#d7263d', weight: 2, fillOpacity: .07, interactive: false }).addTo(g)
    req.donors.forEach(d => L.circleMarker(d.pos, { radius: d.response === 'accepted' ? 10 : 7, color: '#fff', weight: 2, fillColor: BLIP[d.response], fillOpacity: 1 }).addTo(g))
    L.circleMarker(c, { radius: 11, color: '#fff', weight: 3, fillColor: '#d7263d', fillOpacity: 1 }).addTo(g)
  }, [req])
  return <div ref={el} className="map" />
}
