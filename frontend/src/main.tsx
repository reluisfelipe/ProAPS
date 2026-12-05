import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Link, Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import '@fontsource-variable/inter'
import './styles.css'
import { Empty, LegalBanner, Shell } from './components'
import { DashboardProvider, getSession, logoutUbs } from './data'
import type { Session, Unit } from './data'
import Agenda from './pages/Agenda'
import ChamadaMobile from './pages/ChamadaMobile'
import FichaPaciente from './pages/FichaPaciente'
import PainelACS from './pages/PainelACS'
import PainelFila from './pages/PainelFila'
import { LoginPage, UnitHome } from './pages/PortalUBS'
import WhatsAppMobile from './pages/WhatsAppMobile'
import SmsMobile from './pages/SmsMobile'
import VideoGuest from './pages/VideoGuest'
import { ThemeProvider } from './theme'
import './tokens.css'
import './desktop.css'

function ScrollToTop() {
  const { pathname } = useLocation()
  useEffect(() => { window.scrollTo(0, 0) }, [pathname])
  return null
}

function DashboardRoutes({ onLogout }: { onLogout?: () => Promise<void> }) {
  return <DashboardProvider>
    <Routes>
      <Route element={<Shell onLogout={onLogout} />}>
        <Route path="/inicio" element={<UnitHome />} />
        <Route path="/painel" element={<PainelFila />} />
        <Route path="/paciente/:id" element={<FichaPaciente />} />
        <Route path="/acs" element={<PainelACS />} />
        <Route path="/agenda" element={<Agenda />} />
        <Route path="*" element={<div className="surface"><Empty title="Página não encontrada" body="Confira o endereço ou abra a fila territorial."><Link className="button" to="/painel">Abrir fila territorial</Link></Empty></div>} />
      </Route>
      <Route path="/chamada-paciente" element={<ChamadaMobile />} />
      <Route path="/whatsapp-paciente" element={<WhatsAppMobile />} />
      <Route path="/sms-paciente" element={<SmsMobile />} />
    </Routes>
  </DashboardProvider>
}

function Portal() {
  const [session, setSession] = useState<Session | null | undefined>(undefined)
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)
  const navigate = useNavigate()
  const location = useLocation()
  useEffect(() => {
    const controller = new AbortController()
    getSession(controller.signal)
      .then(setSession)
      .catch(() => {
        if (!controller.signal.aborted) setError('Não foi possível verificar a sessão. Tente novamente.')
      })
    const expired = () => setSession(current => current?.publica ? current : null)
    window.addEventListener('proaps:session-expired', expired)
    return () => {
      controller.abort()
      window.removeEventListener('proaps:session-expired', expired)
    }
  }, [attempt])

  if (session === undefined) return <>
    <LegalBanner compact />
    <main className="portal-error">
      {error ? <><p role="alert">{error}</p><button onClick={() => { setError(''); setAttempt(value => value + 1) }}>Tentar novamente</button></>
        : <p role="status">Verificando acesso à unidade…</p>}
    </main>
  </>

  async function logout() {
    await logoutUbs()
    setSession(null)
    navigate('/login', { replace: true })
  }
  function login(authenticatedUnit: Unit) {
    setSession({ autenticada: true, ubs: authenticatedUnit })
    const returnTo = location.state?.returnTo
    navigate(typeof returnTo === 'string' && /^\/(agenda|chamada-paciente|whatsapp-paciente|sms-paciente)(\?|$)/.test(returnTo) ? returnTo : '/inicio', { replace: true })
  }

  const hasAccess = session?.ubs && (session.autenticada || session.publica)
  return <Routes>
    <Route path="/" element={<Navigate to={hasAccess ? '/inicio' : '/login'} replace />} />
    <Route path="/login" element={hasAccess ? <Navigate to="/inicio" replace /> : <LoginPage onLogin={login} />} />
    <Route path="*" element={hasAccess ? <DashboardRoutes onLogout={session.publica ? undefined : logout} /> : <Navigate to="/login" replace state={{ returnTo: location.pathname + location.search }} />} />
  </Routes>
}

createRoot(document.getElementById('root')!).render(
  <ThemeProvider>
    <BrowserRouter>
      <ScrollToTop />
      <Routes>
        <Route path="/teleconsulta/convidado" element={<VideoGuest />} />
        <Route path="*" element={<Portal />} />
      </Routes>
    </BrowserRouter>
  </ThemeProvider>,
)
