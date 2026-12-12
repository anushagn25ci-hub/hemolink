import { useEffect, useState } from 'react'
import { LANGS, CODES } from './i18n'
import { LangContext, store, useLang } from './lib'
import Landing from './pages/Landing'
import Requester from './pages/Requester'
import Donor from './pages/Donor'
import Admin from './pages/Admin'

const PAGES = { '': Landing, request: Requester, donor: Donor, admin: Admin }
const route = () => location.hash.replace(/^#\/?/, '')

export default function App() {
  const [lang, setLang] = useState(Math.max(0, CODES.indexOf(store.get('lang'))))
  const [page, setPage] = useState(route())
  const [adminSession, setAdminSession] = useState(() => Boolean(store.get('hl_admin')))
  useEffect(() => {
    const syncAuth = () => setAdminSession(Boolean(store.get('hl_admin')))
    const f = () => { setPage(route()); scrollTo(0, 0); syncAuth() }
    addEventListener('hashchange', f)
    addEventListener('storage', syncAuth)
    addEventListener('authchange', syncAuth)
    return () => {
      removeEventListener('hashchange', f)
      removeEventListener('storage', syncAuth)
      removeEventListener('authchange', syncAuth)
    }
  }, [])
  useEffect(() => { document.documentElement.lang = CODES[lang]; store.set('lang', CODES[lang]) }, [lang])
  useEffect(() => {
    if (adminSession && page !== 'admin') {
      history.replaceState(null, '', '#/admin')
      setPage('admin')
    }
  }, [adminSession, page])
  const activePage = adminSession ? 'admin' : page
  const Page = PAGES[activePage] || Landing
  return (
    <LangContext.Provider value={lang}>
      <Header page={activePage} lang={lang} setLang={setLang} adminSession={adminSession} />
      <main><Page key={activePage} /></main>
      <Footer />
    </LangContext.Provider>
  )
}

function Header({ page, lang, setLang, adminSession }) {
  const { t } = useLang()
  const links = adminSession ? [['admin', 'nav_admin']] : page === ''
    ? [['', 'home'], ['admin', 'nav_admin']]
    : page === 'request' ? [['', 'home'], ['request', 'nav_request']]
      : page === 'donor' ? [['', 'home'], ['donor', 'nav_donor']]
        : [['', 'home'], ['admin', 'nav_admin']]
  return (
    <header>
      <a href={adminSession ? '#/admin' : '#/'} className="brand">
        <svg width="26" height="32" viewBox="0 0 50 60" aria-hidden="true"><path d="M25 2C25 2 5 27 5 39a20 20 0 0040 0C45 27 25 2 25 2z" fill="#d7263d" /><path d="M11 40h8l4-9 6 18 4-9h7" fill="none" stroke="#fff" strokeWidth="3.5" /></svg>
        HEMOLINK
      </a>
      <nav>
        {links.map(([p, k]) =>
          <a key={k} href={'#/' + p} aria-current={page === p ? 'page' : undefined}>{t(k)}</a>)}
      </nav>
      <select className="lang" aria-label={t('language')} value={lang} onChange={e => setLang(+e.target.value)}>
        {LANGS.map((l, i) => <option key={l} value={i}>{l}</option>)}
      </select>
    </header>
  )
}

function Footer() {
  const { t } = useLang()
  return <footer><b>HEMOLINK</b><span>{t('tagline')}</span><small>{t('disclaimer')}</small></footer>
}
